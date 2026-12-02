import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from time import perf_counter
from uuid import UUID, uuid4

from backend.agent.planning_v2 import model_messages, model_tools, proposal, tool_feedback
from backend.agent.scheduling_v2 import ExecutionBindings, schedule
from backend.context.reference import relative_delta
from backend.context.v2 import BusySessions, ContextV2, SessionWindow, result_entities
from backend.observability.v2 import MemoryUsageLedger
from backend.providers.v2 import CompletionGateway, ProviderFailure, TurnEvidence
from contracts.v2.context import ActorRole, ContextSnapshot, ServerResultSet, VisibleEntity
from contracts.v2.core import DomainProfile, ErrorCode, ErrorDetail, ExecutionProfile
from contracts.v2.interfaces import ToolRegistry
from contracts.v2.events import SpokenReply
from contracts.v2.music import MusicControlRequest, MusicDispatch
from contracts.v2.places import LocationContext, PlaceResolution
from contracts.v2.results import ResultList, RouteOptions, VehicleResult, Weather
from contracts.v2.schemas import ChatRequest, ChatResponse, Fault, ModelErrorFault, ModelTimeoutFault, ToolFailureFault
from contracts.v2.tools import (
    CATALOG, Availability, ExecutionBudget, ExecutionPlan, ExecutionReport, Permission, SideEffect,
    ToolDenied, ToolFailed, ToolSpec, ToolSucceeded,
)


@dataclass(frozen=True, slots=True)
class RuntimePorts:
    registry: ToolRegistry
    bind: Callable[[UUID, LocationContext | None], ExecutionBindings]


@dataclass(frozen=True, slots=True)
class Principal:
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

    async def query(self, request: ChatRequest) -> ChatResponse:
        return (await self.run(request, Principal())).response

    async def dispatch_music(self, control: MusicControlRequest) -> ChatResponse:
        plan = ExecutionPlan.model_validate({"steps": [{
            "call": {"name": "control_music", "call_id": uuid4(), "arguments": control.command.model_dump()},
        }]})
        request = ChatRequest(request_id=control.request_id, session_id=control.session_id, query="音乐控制", input_source="text")
        return (await self.run(request, Principal(), submitted_plan=plan)).response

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
                    snapshot = window.capture(now, self.context.budget)
                    response, operations = await self._decide(
                        request, principal, snapshot, selected, deadline, evidence, fault, failed, submitted_plan,
                    )
                    if request.input_source == "edited_transcript" and response.status in {"success", "partial", "clarify"}:
                        response = response.model_copy(update={"speech": SpokenReply(
                            playback_id=uuid4(), spoken_text=response.reply[:400],
                        )})
                    window.observe(request, response, principal.role, operations, datetime.now(timezone.utc))
                    self._publish_view(window, request, response)
            finally:
                await access.__aexit__(None, None, None)
                self.ledger.record(evidence.usage())
        evidence.add_trace("request", started, error_code=response.error.code if response.error else None)
        self.ledger.record(evidence.usage())
        return CompletedTurn(response, evidence, round((perf_counter() - started) * 1000))

    async def _decide(self, request, principal, snapshot, selected, deadline, evidence, fault, failed, submitted_plan):
        loop = asyncio.get_running_loop()
        try:
            registered = self.tools()
            specs = model_tools(registered)
            bindings = self.ports.bind(request.session_id, request.location) if registered else None
        except (AttributeError, RuntimeError, TypeError, ValueError):
            return failed(ErrorCode.TOOL_UNAVAILABLE, "运行工具未正确装配。"), ()
        available = frozenset(spec.tool_id for spec in registered)
        messages = model_messages(request, snapshot, selected, principal.role)
        steps, outcomes, operations = (), (), ()
        model_fault = ErrorCode.MODEL_TIMEOUT if isinstance(fault, ModelTimeoutFault) else (
            ErrorCode.MODEL_ERROR if isinstance(fault, ModelErrorFault) else None
        )
        fault_tool = fault.tool_id if isinstance(fault, ToolFailureFault) else None
        try:
            direct = submitted_plan
            if direct is None and model_fault is None:
                direct = self._relative(request, snapshot, principal.role)
        except ValueError:
            return failed(ErrorCode.CLARIFICATION_REQUIRED, "请明确一个有效的主驾或副驾相对温度调整。", "clarify"), ()
        interruption = None
        interruption_code = ErrorCode.BUDGET_EXCEEDED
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
                        return failed(exc.code, "模型调用没有成功。"), ()
                    interruption = "已完成的结果如下，后续模型处理未完成。"
                    break
                except (ValueError, TypeError, RecursionError):
                    if not outcomes:
                        return failed(ErrorCode.INVALID_PLAN, "工具计划不符合约束，未执行。"), ()
                    interruption = "已保留下列结果，后续工具计划未通过校验。"
                    break
            if not plan.steps:
                if message is not None:
                    final_text = message.content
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
                    return failed(ErrorCode.INVALID_PLAN, "工具计划不符合约束，未执行。"), ()
                interruption = "已保留下列结果，后续工具计划未通过校验。"
                break
            scheduled = await schedule(
                plan, bindings, self.profile, permissions=principal.permissions, deadline=deadline,
                session_id=request.session_id, evidence=evidence, fault_tool=fault_tool,
            )
            steps += scheduled.steps
            outcomes += scheduled.outcomes
            operations += scheduled.operations
            if scheduled.interruption is not None:
                interruption_code = scheduled.interruption
                interruption = (
                    "执行时限已到，未开始的操作未执行。" if interruption_code == ErrorCode.BUDGET_EXCEEDED else
                    "无法读取权威车辆状态，后续操作未执行。"
                )
                break
            if message is None:
                break
            stopped = any(isinstance(outcome, (ToolDenied, ToolFailed)) for outcome in scheduled.outcomes)
            unresolved = any(isinstance(outcome, ToolSucceeded) and isinstance(outcome.result, PlaceResolution)
                             and outcome.result.status != "resolved" for outcome in scheduled.outcomes)
            messages += (message, *tool_feedback(identities, scheduled.outcomes))
            if stopped or unresolved:
                # Provide the actual results for a final feedback round without any executable tools.
                try:
                    await self.model.complete(messages, (), evidence, deadline - loop.time())
                except ProviderFailure:
                    pass
                break
        if not outcomes:
            if interruption is not None:
                return failed(interruption_code, interruption), ()
            return ChatResponse(
                request_id=request.request_id, session_id=request.session_id,
                status="success", reply=((final_text or "").strip() or "请告诉我需要哪项协助。")[:2000],
            ), ()
        report = ExecutionReport(plan=ExecutionPlan(steps=steps), outcomes=outcomes)
        return self._response(request, report, interruption), operations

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
    def _response(request: ChatRequest, report: ExecutionReport, interruption: str | None) -> ChatResponse:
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
        lines = [interruption] if interruption else []
        for item in succeeded:
            result = item.result
            if isinstance(result, MusicDispatch):
                lines.append("音乐指令已发送，等待播放器确认。")
            elif isinstance(result, Weather):
                lines.append(f"天气观测为 {result.condition.value}，温度 {result.temperature_c}°C。")
            elif isinstance(result, VehicleResult):
                lines.append(f"已获得车辆状态，版本 {result.state.version}。")
            elif isinstance(result, RouteOptions):
                lines.append(f"已获得 {len(result.routes)} 条路线。")
            elif isinstance(result, ResultList):
                lines.append(f"已获得 {len(result.items)} 条结果。")
        if unresolved:
            lines.append("地点尚未确定，请选择候选地点或提供更准确的地址。")
        if any(item.status == "condition_false" for item in report.outcomes):
            lines.append("部分操作的条件未满足，未执行。")
        if failed:
            lines.append("一个步骤未成功，剩余步骤未执行。")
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
