from collections.abc import Awaitable, Callable

from pydantic import ValidationError

from backend.security.policy_engine import evaluate
from backend.simulator.state_store import Transition
from backend.tools.executor import proposed_state
from backend.tools.registry import Registry
from backend.tools.verifier import verify_result
from contracts.enums import Decision, Permission
from contracts.errors import ErrorDetail
from contracts.schemas import SecurityDecision, ToolCall, ToolResult, VehicleState

ERROR_MESSAGES = {
    "unknown_tool": "工具未注册。",
    "invalid_arguments": "参数不符合工具要求。",
    "permission_denied": "当前会话没有执行权限。",
    "confirmation_unavailable": "需要确认，此版本暂不支持确认执行。",
    "vehicle_moving": "仅可在模拟车辆静止时修改状态。",
    "stale_state_version": "车辆状态已变化，请根据当前状态重新发出指令。",
    "execution_failed": "工具执行或结果验证失败，车辆状态未变更。",
}


class DriveGuard:
    def __init__(self, registry: Registry, transaction: Callable[[Transition], Awaitable[None]]) -> None:
        self._registry = registry
        self._transaction = transaction

    async def execute(self, call: ToolCall, permissions: frozenset[Permission]) -> ToolResult:
        result: ToolResult | None = None

        def reject(state: VehicleState, code: str, decision: Decision = Decision.DENY) -> ToolResult:
            return ToolResult(
                call_id=call.call_id, name=call.name, success=False,
                decision=SecurityDecision(decision=decision, code=code, state_version=state.version),
                error=ErrorDetail(code=code, message=ERROR_MESSAGES[code]),
            )

        def transition(state: VehicleState) -> VehicleState | None:
            nonlocal result
            tool = self._registry._definition(call.name)
            if tool is None:
                result = reject(state, "unknown_tool")
                return None
            try:
                parameters = tool.metadata.arguments.model_validate(call.arguments, strict=True)
            except ValidationError:
                result = reject(state, "invalid_arguments")
                return None

            spec = tool.metadata.spec
            decision, code = evaluate(spec, permissions, state)
            if decision != Decision.ALLOW:
                result = reject(state, code, decision)
                return None
            if call.expected_state_version is not None and call.expected_state_version != state.version:
                result = reject(state, "stale_state_version")
                return None

            try:
                candidate = proposed_state(tool, state, parameters)
                if not verify_result(tool, state, candidate, parameters):
                    result = reject(state, "execution_failed")
                    return None
            except Exception:
                result = reject(state, "execution_failed")
                return None

            result = ToolResult(
                call_id=call.call_id, name=call.name, success=True, state=candidate,
                decision=SecurityDecision(decision=decision, code=code, state_version=state.version),
            )
            return candidate if spec.modifies_state else None

        await self._transaction(transition)
        assert result is not None
        return result
