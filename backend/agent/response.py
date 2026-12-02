from contracts.enums import ModelMode, OutcomeStatus, RequestStatus
from contracts.errors import ErrorDetail
from contracts.schemas import AgentRequest, AgentResponse, ToolOutcome


def make_response(
    request: AgentRequest, mode: ModelMode, *, outcomes: list[ToolOutcome] | None = None,
    preflight_status: RequestStatus = RequestStatus.FAILED, error: ErrorDetail | None = None,
) -> AgentResponse:
    last_attempt = None
    status = preflight_status
    if outcomes:
        last_attempt = next(step for step in reversed(outcomes) if step.status != OutcomeStatus.SKIPPED)
        error = last_attempt.error
        if last_attempt.status == OutcomeStatus.SUCCEEDED:
            status = RequestStatus.SUCCESS
        elif outcomes[0].status == OutcomeStatus.SUCCEEDED:
            status = RequestStatus.PARTIAL
        else:
            status = RequestStatus.FAILED
    message = error.message if error else "操作成功，已返回模拟车辆状态。"
    if status == RequestStatus.PARTIAL:
        message = f"部分操作成功。{message}"
    return AgentResponse(
        request_id=request.request_id, session_id=request.session_id, model=mode,
        success=status == RequestStatus.SUCCESS, message=message, error=error, status=status,
        outcomes=outcomes or [], tool_result=last_attempt.result if last_attempt else None,
    )
