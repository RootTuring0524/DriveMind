from collections.abc import Callable
from time import perf_counter

from contracts.enums import Decision, OutcomeStatus, Permission
from contracts.errors import ErrorDetail
from contracts.interfaces import SecureExecutor
from contracts.schemas import ExecutionPlan, ToolCall, ToolOutcome, ToolResult

NOT_ATTEMPTED = ErrorDetail(code="prior_step_failed", message="前一步执行未成功，此步骤未执行。")
UNKNOWN_EXECUTION = "无法确认此步骤的执行状态，已停止后续操作。"
VEHICLE_STATE_TOOLS = frozenset({
    "get_vehicle_state",
    "set_driver_temperature",
    "set_media_playback",
    "set_passenger_temperature",
    "set_fan_level",
    "set_driver_seat_heating",
    "set_ambient_light",
    "set_media_volume",
})
ToolObserver = Callable[[int, ToolOutcome, float], None]


def checked_result(call: ToolCall, result: ToolResult) -> ToolResult:
    if not isinstance(result, ToolResult):
        raise ValueError("Tool executor did not return a result")
    result = ToolResult.model_validate(result.model_dump(warnings="error"))
    if result.call_id != call.call_id or result.name != call.name:
        raise ValueError("Mismatched tool result identity")
    if result.success:
        if result.decision.decision != Decision.ALLOW or result.error is not None:
            raise ValueError("Successful tool result conflicts with the security decision or error")
        if call.name in VEHICLE_STATE_TOOLS and result.state is None:
            raise ValueError("Successful vehicle tool result is missing vehicle state")
        if call.expected_state_version is not None and result.decision.state_version != call.expected_state_version:
            raise ValueError("Successful tool result did not use the expected state version")
    elif result.error is None:
        raise ValueError("Failed tool result is missing an error")
    return result


async def execute_plan(
    plan: ExecutionPlan, executor: SecureExecutor, permissions: frozenset[Permission],
    registered: frozenset[str], observe: ToolObserver,
) -> list[ToolOutcome]:
    outcomes: list[ToolOutcome] = []
    stopped = False
    for index, call in enumerate(plan.calls):
        name = call.name if call.name in registered else None
        if stopped:
            outcomes.append(ToolOutcome(call_id=call.call_id, tool_name=name, status=OutcomeStatus.SKIPPED,
                                        error=NOT_ATTEMPTED))
            continue

        start = perf_counter()
        result = None
        try:
            submitted = await executor.execute(call, permissions)
        except Exception:
            error = ErrorDetail(code="tool_execution_uncertain", message=UNKNOWN_EXECUTION)
        else:
            try:
                verified = checked_result(call, submitted)
                if name is None and verified.success:
                    raise ValueError("An unregistered tool cannot succeed")
            except Exception:
                error = ErrorDetail(code="tool_result_invalid", message=UNKNOWN_EXECUTION)
            else:
                result = verified
                error = result.error
        status = OutcomeStatus.SUCCEEDED if result is not None and result.success else OutcomeStatus.FAILED
        step = ToolOutcome(call_id=call.call_id, tool_name=name, status=status, result=result, error=error)
        outcomes.append(step)
        observe(index, step, start)
        stopped = status == OutcomeStatus.FAILED
    return outcomes
