import asyncio
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from time import perf_counter
from uuid import UUID, uuid4

from backend.agent.planning_v2 import model_messages, model_tools, proposal, tool_feedback
from backend.agent.scheduling_v2 import ExecutionBindings, schedule
from backend.agent.route_dialogue import plan_route, prepare_route, route_result
from backend.context.reference import relative_delta
from backend.context.v2 import BusySessions, ContextV2, RESTORABLE_SETTINGS, SessionWindow, result_entities
from backend.observability.v2 import MemoryUsageLedger
from backend.providers.v2 import CompletionGateway, ProviderFailure, TurnEvidence
from contracts.v2.context import ActorRole, ContextSnapshot, ServerResultSet, VehicleTransition, VisibleEntity
from contracts.v2.core import DomainProfile, ErrorCode, ErrorDetail, ExecutionProfile
from contracts.v2.interfaces import ToolRegistry
from contracts.v2.events import SpokenReply
from contracts.v2.music import MusicControlRequest, MusicDispatch
from contracts.v2.places import LocationContext, LocationSelector, PlaceResolution
from contracts.v2.results import ResultList, RouteOptions, VehicleResult, Weather
from contracts.v2.schemas import ChatRequest, ChatResponse, Fault, ModelErrorFault, ModelTimeoutFault, ToolFailureFault
from contracts.v2.tools import (
    CATALOG, Availability, ExecutionBudget, ExecutionPlan, ExecutionReport, Permission, SideEffect,
    ToolDenied, ToolFailed, ToolSpec, ToolSucceeded,
)
from contracts.v2.vehicle import VehicleOperation

RESTORE = re.compile(
    r"(?:请)?(?:把|将)?(?:(?P<zone>主驾(?:驶)?|副驾(?:驶)?)(?:的)?(?:温度)?)?\s*"
    r"(?:恢复(?:到|为)?|改回|调回)(?:刚才|之前|上一次|上次)(?:的)?(?P<setting>温度|设置)?"
)
TEMPERATURE_TOOLS = {"set_driver_temperature", "set_passenger_temperature"}

@dataclass(frozen=True, slots=True)
class RuntimePorts:
    registry: ToolRegistry
    bind: Callable[[UUID, LocationContext | None], ExecutionBindings]


@dataclass(frozen=True, slots=True)
class Principal:
    """Trusted server grant. Defaults are for the loopback simulator and fixtures only."""

    role: ActorRole = ActorRole.DRIVER
    permissions: frozenset[Permission] = frozenset({
        Permission.VEHICLE_READ, Permission.VEHICLE_CONTROL, Permission.INFORMATION_READ, Permission.NAVIGATION_READ,
        Permission.ENERGY_READ, Permission.MUSIC_READ, Permission.MUSIC_CONTROL,
    })

    def __post_init__(self) -> None:
        if self.role not in {ActorRole.DRIVER, ActorRole.PASSENGER}:
            raise ValueError("Only a server-authorized occupant can submit a turn.")


@dataclass(frozen=True, slots=True)
class CompletedTurn:
    response: ChatResponse
    evidence: TurnEvidence
    latency_ms: int


@dataclass(frozen=True, slots=True)
class DecisionResult:
    response: ChatResponse
    operations: tuple[VehicleOperation, ...] = ()
    interruption: ErrorDetail | None = None


def _interrupted(code: ErrorCode) -> ErrorDetail:
    message = {
        ErrorCode.BUDGET_EXCEEDED: "任务中断：执行预算已用尽，未开始的操作未执行。",
        ErrorCode.INVALID_PLAN: "任务中断：后续工具计划未通过校验，未执行该计划。",
    }.get(code, "任务中断：后续模型处理未完成，未执行新的操作。")
    return ErrorDetail(code=code, message=message)


class RuntimeV2:
    def __init__(
        self, profile: ExecutionProfile, model: CompletionGateway, *, ports: RuntimePorts | None = None,
        context: ContextV2 | None = None, ledger: MemoryUsageLedger | None = None,
        budget: ExecutionBudget | None = None, publish: Callable[[ServerResultSet], None] | None = None,
    ) -> None:
        if (profile.model_backend == "mock") != (model.settings.provider == "mock"):
            raise ValueError("The configured model does not match the runtime mode.")
        if profile.domain_profile == DomainProfile.EXPANDED10:
            raise ValueError("Step 2 authorizes base3 and step2_extension only.")
        self.profile = profile
        self.model = model
        self.ports = ports
        self.context = context if context is not None else ContextV2()
        self.ledger = ledger if ledger is not None else MemoryUsageLedger()
        self.budget = budget if budget is not None else ExecutionBudget(max_steps=10, max_tool_calls=10, deadline_ms=15_000)
        self.publish = publish

    def tools(self) -> tuple[ToolSpec, ...]:
        if self.ports is None:
            return ()
        registered = tuple(ToolSpec.model_validate(spec.model_dump()) for spec in self.ports.registry.list(self.profile))
        if len({spec.tool_id for spec in registered}) != len(registered):
            raise ValueError("Duplicate runtime tool IDs.")
        return tuple(spec for spec in registered if (
            spec.domain_id in self.profile.domain_profile.domains
            and spec.availability in {Availability.EXISTING_SIMULATOR, Availability.STEP2_PROPOSED}
        ))

    def principal(self, principal: Principal | None) -> Principal:
        if principal is not None:
            return principal
        if self.profile.mode == "live":
            raise ValueError("Live mode requires a server-authorized principal.")
        return Principal()

    async def query(self, request: ChatRequest, *, principal: Principal | None = None) -> ChatResponse:
        return (await self.run(request, self.principal(principal))).response

    async def dispatch_music(self, control: MusicControlRequest, *, principal: Principal | None = None) -> ChatResponse:
        plan = ExecutionPlan.model_validate({"steps": [{
            "call": {"name": "control_music", "call_id": uuid4(), "arguments": control.command.model_dump()},
        }]})
        request = ChatRequest(request_id=control.request_id, session_id=control.session_id, query="音乐控制", input_source="text")
        return (await self.run(request, self.principal(principal), submitted_plan=plan)).response

    async def run(
        self, request: ChatRequest, principal: Principal, *, fault: Fault | None = None,
        submitted_plan: ExecutionPlan | None = None,
    ) -> CompletedTurn:
        if fault is not None and self.profile.mode == "live":
            raise ValueError("Live mode does not support fault injection.")
        started = perf_counter()
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self.budget.deadline_ms / 1000
        evidence = TurnEvidence(request.request_id)
        interruption = None

        def failed(code: ErrorCode, reply: str, status="failed") -> ChatResponse:
            return ChatResponse(request_id=request.request_id, session_id=request.session_id,
                                status=status, reply=reply, error=ErrorDetail(code=code, message=reply))

        try:
            async with asyncio.timeout_at(deadline):
                access = self.context.access(request.session_id)
                window = await access.__aenter__()
        except (BusySessions, TimeoutError):
            response = failed(ErrorCode.BUDGET_EXCEEDED, "会话繁忙或已超过时限。")
        else:
            try:
                now = datetime.now(timezone.utc)
                selected = None
                if request.ui is not None:
                    try:
                        selected = window.resolve(request.ui, now)
                    except ValueError:
                        response = failed(ErrorCode.UI_CONTEXT_INVALID, "页面结果已经失效，请重新选择。", "clarify")
                if request.ui is None or selected is not None:
                    snapshot = window.capture(now, self.context.budget, role=principal.role)
                    navigation = None
                    if self.profile.domain_profile == DomainProfile.STEP2_EXTENSION and submitted_plan is None and fault is None:
                        navigation = prepare_route(request, snapshot, selected, window.pending_destination, now)
                    if navigation is not None and navigation.clarification:
                        decision = DecisionResult(failed(ErrorCode.CLARIFICATION_REQUIRED, navigation.clarification, "clarify"))
                    elif navigation is not None and navigation.details:
                        decision = DecisionResult(ChatResponse(
                            request_id=request.request_id, session_id=request.session_id,
                            status="success", reply=navigation.details,
                        ))
                    else:
                        decision = await self._decide(
                            request, principal, snapshot, selected, deadline, evidence, fault, failed,
                            navigation.plan if navigation is not None else submitted_plan,
                            route_origin=navigation.origin if navigation is not None else None,
                        )
                    response, interruption = decision.response, decision.interruption
                    if navigation is not None:
                        response, window.pending_destination = route_result(
                            navigation, response, window.pending_destination, now, snapshot,
                        )
                    if ((request.input_source == "edited_transcript" or navigation is not None)
                            and response.status in {"success", "partial", "clarify"}):
                        response = response.model_copy(update={"speech": SpokenReply(
                            playback_id=uuid4(), spoken_text=response.reply[:400],
                        )})
                    window.observe(
                        request, response, principal.role, decision.operations, datetime.now(timezone.utc),
                        interrupted=interruption is not None,
                    )
                    self._publish_view(window, request, response)
            finally:
                await access.__aexit__(None, None, None)
                self.ledger.record(evidence.usage())
        request_error = interruption or response.error
        evidence.add_trace("request", started, error_code=request_error.code if request_error else None)
        self.ledger.record(evidence.usage())
        return CompletedTurn(response, evidence, round((perf_counter() - started) * 1000))

    async def _decide(
        self, request, principal, snapshot, selected, deadline, evidence, fault, failed, submitted_plan,
        *, route_origin: LocationSelector | None = None,
    ):
        loop = asyncio.get_running_loop()
        try:
            registered = self.tools()
            specs = model_tools(registered)
            bindings = self.ports.bind(request.session_id, request.location) if registered else None
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return DecisionResult(failed(ErrorCode.TOOL_UNAVAILABLE, "运行工具未正确装配。"))
        available = frozenset(spec.tool_id for spec in registered)
        messages = model_messages(request, snapshot, selected, principal.role)
        steps, outcomes, operations = (), (), ()
        model_fault = ErrorCode.MODEL_TIMEOUT if isinstance(fault, ModelTimeoutFault) else (
            ErrorCode.MODEL_ERROR if isinstance(fault, ModelErrorFault) else None
        )
        fault_tool = fault.tool_id if isinstance(fault, ToolFailureFault) else None
        restore = None
        try:
            direct = submitted_plan
            if direct is None and model_fault is None:
                restore = self._find_restore(request, snapshot)
                direct = self._restore_plan(restore) if restore else self._relative(request, snapshot, principal.role)
        except ValueError:
            return DecisionResult(failed(ErrorCode.CLARIFICATION_REQUIRED, "缺少唯一的历史设置或温度目标，请明确要调整的位置和数值。", "clarify"))
        interruption = None
        final_text = None
        provider_ids = set()
        exposed = {spec.tool_id for spec in specs}
        while True:
            if direct is not None:
                plan, identities, message = direct, (), None
                direct = None
            else:
                try:
                    completion = await self.model.complete(messages, specs, evidence, deadline - loop.time(), fault=model_fault)
                    message = completion.message
                    plan, identities = proposal(message)
                    if provider_ids.intersection(identities):
                        raise ValueError("Provider repeated a call ID already processed this turn.")
                    provider_ids.update(identities)
                except ProviderFailure as exc:
                    if not outcomes:
                        return DecisionResult(failed(exc.code, "模型调用没有成功。"))
                    interruption = _interrupted(exc.code)
                    break
                except (ValueError, TypeError, RecursionError):
                    if not outcomes:
                        return DecisionResult(failed(ErrorCode.INVALID_PLAN, "工具计划不符合约束，未执行。"))
                    interruption = _interrupted(ErrorCode.INVALID_PLAN)
                    break
            if not plan.steps:
                if message is not None:
                    final_text = message.content
                break
            if steps and len(steps) + len(plan.steps) > min(self.budget.max_steps, self.budget.max_tool_calls):
                interruption = _interrupted(ErrorCode.BUDGET_EXCEEDED)
                break
            try:
                combined = ExecutionPlan(steps=(*steps, *plan.steps))
                combined.validate_for(self.profile.domain_profile, self.budget)
                if bindings is None or any(step.call.name not in available for step in plan.steps):
                    raise ValueError("Plan requests a tool not registered for the server profile.")
                if message is not None and any(invocation.tool_id not in exposed for invocation in message.tool_calls):
                    raise ValueError("Only exposed functions may be invoked.")
            except ValueError:
                if not outcomes:
                    return DecisionResult(failed(ErrorCode.INVALID_PLAN, "工具计划不符合约束，未执行。"))
                interruption = _interrupted(ErrorCode.INVALID_PLAN)
                break
            scheduled = await schedule(
                plan, bindings, self.profile, permissions=principal.permissions, deadline=deadline,
                session_id=request.session_id, evidence=evidence, fault_tool=fault_tool, restore_from=restore,
            )
            steps += scheduled.steps
            outcomes += scheduled.outcomes
            operations += scheduled.operations
            if scheduled.interruption is not None:
                interruption = _interrupted(scheduled.interruption)
                break
            if message is None:
                if route_origin is not None:
                    route_match = next((o.result for o in scheduled.outcomes if isinstance(o, ToolSucceeded)
                                        and isinstance(o.result, PlaceResolution) and o.result.status == "resolved"), None)
                    if route_match is not None:
                        direct = plan_route(route_origin, route_match.candidates[0].entity_id)
                        route_origin = None
                        continue
                break
            stopped = any(isinstance(outcome, (ToolDenied, ToolFailed)) for outcome in scheduled.outcomes)
            unresolved = any(isinstance(outcome, ToolSucceeded) and isinstance(outcome.result, PlaceResolution)
                             and outcome.result.status != "resolved" for outcome in scheduled.outcomes)
            messages += (message, *tool_feedback(identities, scheduled.outcomes))
            if stopped or unresolved:
                # Provide the actual results for a final feedback round without any executable tools.
                try:
                    feedback = await self.model.complete(messages, (), evidence, deadline - loop.time())
                    if feedback.message.tool_calls:
                        interruption = _interrupted(ErrorCode.INVALID_PLAN)
                except ProviderFailure as exc:
                    interruption = _interrupted(exc.code)
                break
        if not outcomes:
            if interruption is not None:
                return DecisionResult(failed(interruption.code, interruption.message), interruption=interruption)
            return DecisionResult(ChatResponse(
                request_id=request.request_id, session_id=request.session_id,
                status="success", reply=((final_text or "").strip() or "请告诉我需要哪项协助。")[:2000],
            ))
        report = ExecutionReport(plan=ExecutionPlan(steps=steps), outcomes=outcomes)
        return DecisionResult(self._response(request, report, interruption, restore), operations, interruption)

    @staticmethod
    def _find_restore(request: ChatRequest, snapshot: ContextSnapshot) -> VehicleTransition | None:
        match = RESTORE.fullmatch(request.query.rstrip("。！!？?").strip())
        if match is None:
            return None
        zone = match["zone"]
        tools = TEMPERATURE_TOOLS if match["setting"] == "温度" else None
        if zone:
            tools = {"set_driver_temperature" if zone.startswith("主") else "set_passenger_temperature"}
        eligible = [item for item in snapshot.transitions if tools is None or item.tool_id in tools]
        if not eligible:
            raise ValueError("There is no verified history here.")
        latest = eligible[-1]
        if latest.tool_id not in RESTORABLE_SETTINGS or sum(item.recorded_at == latest.recorded_at for item in eligible) != 1:
            raise ValueError("The historical setting is unsupported or ambiguous.")
        return latest

    @staticmethod
    def _restore_plan(operation: VehicleTransition) -> ExecutionPlan:
        field, parameter = RESTORABLE_SETTINGS[operation.tool_id]
        return ExecutionPlan.model_validate({"steps": [{
            "call": {"name": operation.tool_id, "call_id": uuid4(),
                     "arguments": {parameter: getattr(operation.before, field)}},
        }]})

    @staticmethod
    def _relative(request: ChatRequest, snapshot: ContextSnapshot, role: ActorRole) -> ExecutionPlan | None:
        delta = relative_delta(request.query)
        if delta is None:
            return None
        target = next((item.value for item in reversed(snapshot.facts) if item.key == f"temperature_reference_{role.value}"), None)
        if target not in {"driver", "passenger"}:
            raise ValueError("No unambiguous last successful temperature target.")
        return ExecutionPlan.model_validate({"steps": [{
            "call": {"name": f"set_{target}_temperature", "call_id": uuid4(), "arguments": {"delta_c": delta}},
        }]})

    @staticmethod
    def _response(
        request: ChatRequest, report: ExecutionReport, interruption: ErrorDetail | None, restore: VehicleTransition | None,
    ) -> ChatResponse:
        succeeded = [item for item in report.outcomes if isinstance(item, ToolSucceeded)]
        failed = next((item for item in report.outcomes if isinstance(item, (ToolFailed, ToolDenied))), None)
        unresolved = any(isinstance(item.result, PlaceResolution) and item.result.status != "resolved" for item in succeeded)
        all_read_only = all(
            CATALOG[step.call.name].side_effect == SideEffect.NONE
            for step, outcome in zip(report.plan.steps, report.outcomes, strict=True) if outcome.attempted
        )
        status = ("partial" if succeeded else "failed") if failed else (
            "clarify" if unresolved and all_read_only else "success"
        )
        lines = [interruption.message] if interruption else []
        for step, item in zip(report.plan.steps, report.outcomes, strict=True):
            if not isinstance(item, ToolSucceeded):
                continue
            result = item.result
            if isinstance(result, MusicDispatch):
                lines.append("音乐指令已发送，等待播放器确认。")
            elif isinstance(result, Weather):
                lines.append(f"{result.name}天气观测为 {result.condition.value}，温度 {result.temperature_c}°C。")
            elif isinstance(result, VehicleResult):
                if restore is not None:
                    lines.append(f"已恢复已确认的历史设置，车辆版本 {result.state.version}。")
                elif step.call.name in TEMPERATURE_TOOLS:
                    driver = step.call.name == "set_driver_temperature"
                    value = result.state.driver_temperature_c if driver else result.state.passenger_temperature_c
                    lines.append(f"{'主驾驶' if driver else '副驾驶'}温度已调至 {value}°C。")
                else:
                    lines.append(f"已获得车辆状态，版本 {result.state.version}。")
            elif isinstance(result, RouteOptions):
                first = result.routes[0]
                lines.append(
                    f"已获得 {len(result.routes)} 条路线。推荐路线约 {first.distance_m / 1000:.2f} 公里，"
                    f"预计 {(first.duration_s + 59) // 60} 分钟。"
                )
            elif isinstance(result, ResultList):
                lines.append(f"已获得 {len(result.items)} 条结果。")
        if unresolved:
            lines.append("地点尚未确定，请选择候选地点或提供更准确的地址。")
        if any(item.status == "condition_false" for item in report.outcomes):
            lines.append("部分操作的条件未满足，未执行。")
        if failed:
            if failed.error.code == ErrorCode.LOCATION_UNAVAILABLE:
                lines.append("没有可用的当前位置，请授权定位或指定查询城市、地址。")
            elif failed.error.code == ErrorCode.CLARIFICATION_REQUIRED:
                lines.append("有多个匹配地点，请补充城市、区域或更准确的地址。")
            lines.append("一个步骤未成功，剩余步骤未执行。" if any(
                item.status == "dependency_failed" for item in report.outcomes
            ) else "一个步骤未成功。")
        error = failed.error if failed else ErrorDetail(
            code=ErrorCode.CLARIFICATION_REQUIRED, message="请确认地点。",
        ) if status == "clarify" else None
        return ChatResponse(request_id=request.request_id, session_id=request.session_id, status=status,
                            reply=("".join(lines) or "请查看实际工具结果。")[:2000], execution=report, error=error)

    def _publish_view(self, window: SessionWindow, request: ChatRequest, response: ChatResponse) -> None:
        if self.publish is None or response.execution is None:
            return
        visible = {}
        for outcome in response.execution.outcomes:
            if isinstance(outcome, ToolSucceeded):
                for entity in result_entities(outcome.result):
                    fields = entity.__class__.model_fields
                    property_names = {"distance_m": "distance", "straight_line_m": "distance", "duration_s": "eta",
                                      "eta_s": "eta", "price_minor": "price", "artist": "artist", "category": "category",
                                      "formatted_address": "address"}
                    properties = {"name"} | {name for field, name in property_names.items()
                                             if field in fields and getattr(entity, field) is not None}
                    visible[entity.entity_id] = VisibleEntity(entity_id=entity.entity_id, label=entity.name,
                                                              properties=properties)
        if visible:
            now = datetime.now(timezone.utc)
            view_id = request.ui.view_id if request.ui else uuid4()
            previous = window.views.get(view_id)
            result_set = ServerResultSet(
                session_id=request.session_id, result_set_id=uuid4(), view_id=view_id,
                revision=previous.revision + 1 if previous else 1, created_at=now,
                expires_at=now + timedelta(seconds=300), visible=tuple(visible.values())[:30],
            )
            window.register_view(result_set)
            self.publish(result_set)
