from time import perf_counter

from backend.agent.plan_validator import validate_proposal
from backend.agent.response import make_response
from backend.agent.scheduler import execute_plan
from backend.context.manager import relative_call, snapshot_context
from backend.context.reference import RELATIVE_MARKER, TEMPERATURE_TOOLS, relative_delta
from backend.context.session_memory import Session, SessionMemory, SessionsBusy
from backend.observability.trace import TraceBuffer
from backend.providers.errors import ModelError
from contracts.enums import Decision, OutcomeStatus, Permission, RequestStatus, TraceStage
from contracts.errors import ErrorDetail
from contracts.interfaces import ContextManager, ModelProvider, SecureExecutor, ToolRegistry, VehicleStateStore
from contracts.schemas import AgentRequest, AgentResponse, ExecutionPlan, ModelRequest, ToolOutcome, TraceEvent

TRACE_ERROR_CODES = frozenset({
    "model_http_error", "model_protocol_error", "model_transport_error", "model_timeout", "model_error",
    "invalid_plan", "no_tool_proposal", "temperature_reference_required", "unsupported_relative_command",
    "relative_execution_unavailable", "vehicle_state_unavailable", "sessions_busy", "prior_step_failed",
    "unknown_tool", "invalid_arguments", "permission_denied", "confirmation_unavailable", "vehicle_moving",
    "execution_failed", "stale_state_version", "tool_execution_uncertain", "tool_result_invalid",
})


class AgentRuntime:
    def __init__(
        self, context: ContextManager, model: ModelProvider, registry: ToolRegistry,
        executor: SecureExecutor, traces: TraceBuffer, *,
        sessions: SessionMemory | None = None, vehicle: VehicleStateStore | None = None,
        relative_execution_enabled: bool = False,
    ) -> None:
        self._context = context
        self._model = model
        self._registry = registry
        self._executor = executor
        self._traces = traces
        self._sessions = sessions if sessions is not None else SessionMemory()
        self._vehicle = vehicle
        self._relative_execution_enabled = relative_execution_enabled

    async def handle(self, request: AgentRequest, permissions: frozenset[Permission]) -> AgentResponse:
        start = perf_counter()
        delta = relative_delta(request.message)
        relative = delta is not None or RELATIVE_MARKER.search(request.message) is not None
        model_name = "drivemind-relative" if relative else self._model.name

        def trace(stage: TraceStage, started: float, success: bool, **details: object) -> None:
            code = details.get("error_code")
            if code is not None and code not in TRACE_ERROR_CODES:
                details["error_code"] = "tool_failed" if stage != TraceStage.MODEL else "model_error"
            self._traces.record(TraceEvent(
                request_id=request.request_id, session_id=request.session_id, stage=stage, mode=self._model.mode,
                model_name=model_name, duration_ms=(perf_counter() - started) * 1000, success=success, **details,
            ))

        def failure(code: str, message: str, *, clarify: bool = False) -> AgentResponse:
            trace(TraceStage.REQUEST, start, False, error_code=code, decision=Decision.CLARIFY if clarify else None)
            status = RequestStatus.CLARIFY if clarify else RequestStatus.FAILED
            return make_response(request, self._model.mode, preflight_status=status,
                                 error=ErrorDetail(code=code, message=message))

        def observe(index: int, step: ToolOutcome, started: float) -> None:
            trace(TraceStage.TOOL, started, step.status == OutcomeStatus.SUCCEEDED, call_id=step.call_id,
                  step_index=index, tool_name=step.tool_name, decision=step.result.decision.decision if step.result else None,
                  error_code=step.error.code if step.error else None)

        async def run(session: Session) -> AgentResponse:
            tools = self._registry.list()
            registered = frozenset(tool.name for tool in tools)
            ui = self._context.resolve(request)
            snapshot = snapshot_context(ui, session.targets)
            if relative:
                if delta is None:
                    return failure("unsupported_relative_command", "请单独给出一个相对温度指令。", clarify=True)
                if snapshot.temperature_reference is None:
                    return failure("temperature_reference_required", "请明确要调整主驾驶还是副驾驶温度。", clarify=True)
                if not self._relative_execution_enabled or self._vehicle is None:
                    return failure("relative_execution_unavailable", "相对温度操作需要安全状态版本复检，当前不可执行。")
                try:
                    call = await relative_call(self._vehicle, snapshot.temperature_reference, delta)
                except Exception:
                    return failure("vehicle_state_unavailable", "暂无法读取车辆状态，未执行操作。")
                plan = ExecutionPlan(calls=[call])
            else:
                model_start = perf_counter()
                try:
                    proposal = await self._model.generate(ModelRequest(
                        request_id=request.request_id, session_id=request.session_id, message=request.message,
                        ui_context=ui, tools=tools, context=snapshot,
                    ))
                except ModelError as exc:
                    code = exc.code if exc.code in TRACE_ERROR_CODES else "model_error"
                    trace(TraceStage.MODEL, model_start, False, error_code=code)
                    return failure(code, "模型调用失败，未执行任何工具。")
                except Exception:
                    trace(TraceStage.MODEL, model_start, False, error_code="model_error")
                    return failure("model_error", "模型调用失败，未执行任何工具。")
                try:
                    proposal = validate_proposal(proposal)
                    if proposal.mode != self._model.mode or proposal.model_name != self._model.name:
                        raise ValueError("Model response does not match the configured provider")
                    plan = proposal.plan
                except Exception:
                    trace(TraceStage.MODEL, model_start, False, error_code="invalid_plan")
                    return failure("invalid_plan", "模型工具计划无效，未执行任何工具。")
                trace(TraceStage.MODEL, model_start, True, prompt_tokens=proposal.prompt_tokens,
                      completion_tokens=proposal.completion_tokens)
                if not plan.calls:
                    return failure("no_tool_proposal", "请明确指令，例如将主驾驶空调调到26度。", clarify=True)

            outcomes = await execute_plan(plan, self._executor, permissions, registered, observe)
            targets = frozenset(TEMPERATURE_TOOLS[step.tool_name] for step in outcomes
                                if step.status == OutcomeStatus.SUCCEEDED and step.tool_name in TEMPERATURE_TOOLS)
            self._sessions.remember(session, targets)
            response = make_response(request, self._model.mode, outcomes=outcomes)
            trace(TraceStage.REQUEST, start, response.success, error_code=response.error.code if response.error else None)
            return response

        try:
            async with self._sessions.access(request.session_id) as session:
                return await run(session)
        except SessionsBusy:
            return failure("sessions_busy", "当前会话容量已满，请稍后重试。")
