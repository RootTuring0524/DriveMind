from time import perf_counter

from backend.observability.trace import TraceBuffer
from backend.providers.errors import ModelError
from contracts.enums import Decision, Permission, TraceStage
from contracts.errors import ErrorDetail
from contracts.interfaces import ContextManager, ModelProvider, SecureExecutor, ToolRegistry
from contracts.schemas import AgentRequest, AgentResponse, ModelRequest, TraceEvent


class AgentRuntime:
    def __init__(
        self, context: ContextManager, model: ModelProvider, registry: ToolRegistry,
        executor: SecureExecutor, traces: TraceBuffer,
    ) -> None:
        self._context = context
        self._model = model
        self._registry = registry
        self._executor = executor
        self._traces = traces

    async def handle(self, request: AgentRequest, permissions: frozenset[Permission]) -> AgentResponse:
        start = perf_counter()
        tools = self._registry.list()
        common = {"request_id": request.request_id, "session_id": request.session_id}

        def trace(stage: TraceStage, started: float, success: bool, **details: object) -> None:
            self._traces.record(TraceEvent(
                **common, stage=stage, mode=self._model.mode, model_name=self._model.name,
                duration_ms=(perf_counter() - started) * 1000, success=success, **details,
            ))

        def failure(code: str, message: str) -> AgentResponse:
            trace(TraceStage.REQUEST, start, False, error_code=code)
            return AgentResponse(
                **common, success=False, model=self._model.mode, message=message,
                error=ErrorDetail(code=code, message=message),
            )

        model_start = perf_counter()
        try:
            proposal = await self._model.generate(ModelRequest(
                **common, message=request.message, ui_context=self._context.resolve(request), tools=tools,
            ))
        except ModelError as exc:
            trace(TraceStage.MODEL, model_start, False, error_code=exc.code)
            return failure(exc.code, "模型调用失败，未执行任何工具。")
        trace(
            TraceStage.MODEL, model_start, True,
            prompt_tokens=proposal.prompt_tokens, completion_tokens=proposal.completion_tokens,
        )
        if not proposal.plan.calls:
            trace(TraceStage.TOOL, start, False, decision=Decision.CLARIFY, error_code="no_tool_proposal")
            return failure("no_tool_proposal", "请明确指令，例如将主驾驶空调调到26度。")

        call = proposal.plan.calls[0]
        tool_start = perf_counter()
        result = await self._executor.execute(call, permissions)
        trace(
            TraceStage.TOOL, tool_start, result.success, decision=result.decision.decision,
            tool_name=call.name if any(tool.name == call.name for tool in tools) else None,
            error_code=result.error.code if result.error else None,
        )
        trace(TraceStage.REQUEST, start, result.success, error_code=result.error.code if result.error else None)
        return AgentResponse(
            **common, success=result.success, model=self._model.mode,
            message=result.error.message if result.error else "操作成功，已返回模拟车辆状态。",
            tool_result=result, error=result.error,
        )
