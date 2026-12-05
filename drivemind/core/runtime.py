"""The shared conversation and execution entry point."""

from dataclasses import asdict, replace
from time import perf_counter
from uuid import UUID, uuid4

from drivemind.config import Settings
from drivemind.contracts import Fault, Mode, Plan, ResultView, TurnRequest, TurnResult
from drivemind.services.model import (
    Attempt, DeepSeekPlanner, MockPlanner, ModelFailure, Planner, model_messages, run_planner, usage,
)
from .executor import Executor
from .language import fast_plan, local_plan
from .ledger import Ledger, Redactor
from .registry import Registry
from .state import Session
from .ui import INSPECT, REFERENCE, planning_view, resolve_reference, visible_entries

MESSAGES = {
    "model_not_configured": "云端模型尚未配置",
    "model_timeout": "模型响应超时",
    "model_error": "模型请求失败",
    "invalid_model_plan": "模型没有返回有效计划",
    "condition_false": "条件未满足",
    "condition_unknown": "天气条件无法核实",
    "dependency_failed": "前置步骤未完成",
    "tool_unavailable": "该工具未启用",
    "invalid_arguments": "参数不在支持范围内",
    "temperature_out_of_bounds": "温度必须在16至30度之间",
    "weather_unavailable": "该城市暂无可用天气",
    "tool_failure": "工具故障",
    "tool_timeout": "工具响应超时",
    "tool_error": "工具未能完成",
}


class Runtime:
    def __init__(self, settings: Settings, registry: Registry, *, planner: Planner | None = None):
        self.settings = settings
        self.redactor = Redactor(settings.redactions())
        self.ledger = Ledger(settings.ledger_path, self.redactor)
        self.registry = registry
        self.executor = Executor(self.registry, settings.timeout_s)
        self.planner = planner if planner is not None else (
            MockPlanner() if settings.mode == Mode.DEV else DeepSeekPlanner(settings)
        )
        self.sessions: dict[UUID, Session] = {}

    async def turn(self, request: TurnRequest, *, fault: Fault | None = None) -> TurnResult:
        session_id = request.session_id or uuid4()
        session = self.sessions.setdefault(session_id, Session())
        async with session.lock:
            draft = replace(session, operations=session.operations.copy(), recent=session.recent.copy())
            result = await self._turn(session_id, draft, request, fault)
            session.vehicle = draft.vehicle
            session.operations = draft.operations
            session.recent = draft.recent
            session.view = draft.view
            session.revision = draft.revision
            return result

    async def _turn(self, session_id: UUID, session: Session, request: TurnRequest,
                    fault: Fault | None) -> TurnResult:
        started = perf_counter()
        turn_id = uuid4()
        query = self.redactor.text(request.query)
        session.revision += 1
        attempts: list[Attempt] = []
        error = None
        path = "fast"
        plan = Plan()
        ui = None
        target = None
        fast = fast_plan(query)
        if fast and not (fault and fault.kind.startswith("model_")):
            plan = fast
        else:
            if not fast and REFERENCE.search(query):
                path = "ui"
                ref = request.ui
                entries = visible_entries(ref, session.view) if ref else None
                if entries is None:
                    error = "ui_context_invalid"
                else:
                    target = resolve_reference(query, entries, ref.selected_id)
                    if target is None:
                        error = "ui_reference_ambiguous"
                    elif not INSPECT.fullmatch(query.strip()):
                        ui = self.redactor.data(planning_view(target))
            if path != "ui" or ui is not None:
                path = "slow"
                messages = model_messages(query, request.speaker, list(session.recent), self.registry.schemas(), ui)
                attempt = Attempt(self.planner.provider, self.planner.model, messages)
                attempts.append(attempt)
                try:
                    plan = await run_planner(self.planner, attempt, fault, self.settings.timeout_s)
                except ModelFailure as exc:
                    error = str(exc)
                    supported = local_plan(query) if ui is None else Plan()
                    if self.settings.mode == Mode.LIVE and len(supported.steps) == 1:
                        path = "fallback"
                        plan = supported

        outcomes = await self.executor.execute(plan, session, turn_id, request.speaker, fault, ui_target=target)
        status, reply, speech = describe(outcomes, error)
        if path == "ui" and target is not None:
            status, reply, speech = "success", f"已定位到{target.label}。", f"已定位到{target.label}。"
        cards = {item.step_id: item.result for item in outcomes if item.result is not None}
        if cards:
            session.view = ResultView(view_id=turn_id, revision=session.revision, cards=cards)
        operations = tuple(item for item in session.operations if item.turn_id == turn_id)
        result = TurnResult(
            turn_id=turn_id, session_id=session_id, mode=self.settings.mode, path=path, status=status,
            reply=reply, speech=speech, vehicle=session.vehicle, outcomes=outcomes,
            actual_calls=tuple(item for item in outcomes if item.invoked), operations=operations,
            view=session.view, ui_target=target, error=error, usage=usage(attempts),
            latency_ms=round((perf_counter() - started) * 1000, 3),
        )
        # Only keep bounded, already redacted content in the context sent to later model calls.
        session.recent.append({"speaker": request.speaker, "query": query[:220], "reply": self.redactor.text(reply)[:220]})
        self.ledger.append({
            "query": query, "speaker": request.speaker, "input_source": request.input_source,
            "ui": request.ui.model_dump(mode="json") if request.ui else None,
            "fault": fault.model_dump(mode="json") if fault else None,
            "plan": plan.model_dump(mode="json"), "model_attempts": [asdict(item) for item in attempts],
            **result.model_dump(mode="json"),
        })
        return result


def describe(outcomes, error: str | None) -> tuple[str, str, str]:
    successes = [item for item in outcomes if item.status == "succeeded"]
    issues = [item for item in outcomes if item.status == "failed" or (
        item.status == "skipped" and item.code != "condition_false"
    )]
    if error == "ui_context_invalid":
        message = "页面结果已失效，请重新选择。"
        return "clarify", message, message
    if error == "ui_reference_ambiguous":
        message = "无法确定指的是哪个条目，请重新选择。"
        return "clarify", message, message
    if successes:
        status = "partial" if issues or error else "success"
    elif error or issues:
        status = "failed"
    else:
        status = "clarify"
    details = []
    spoken = []
    if error:
        message = MESSAGES.get(error, "规划失败")
        details.append(message + ("，已使用本地指令。" if successes else "。"))
        spoken.append(details[-1])
    for item in outcomes:
        value = item.result
        if value is not None:
            label = "（高德不可用，以下为模拟数据）" if value.degraded else ("（模拟）" if value.source == "mock" else "")
            details.append(f"{value.title}{label}：{value.text}。")
            spoken.append(f"{value.title}，{value.text.replace('°C', '度').replace('%', '百分比')}。")
        elif item.code:
            details.append(MESSAGES.get(item.code, "步骤未完成") + "。")
    if not details:
        return status, "请明确要操作的功能、城市或参数。", "请再说清楚一点。"
    if issues:
        spoken.append("有些操作未完成。" if successes else "操作未完成。")
    if any(item.result and item.result.degraded for item in outcomes):
        spoken.insert(0, "天气服务不可用，以下是模拟天气。")
    return status, "".join(details), "".join(spoken[:3]) or "操作未完成。"
