import asyncio
from uuid import uuid4

import pytest

from backend.agent.runtime import AgentRuntime
from backend.agent.scheduler import checked_result
from backend.context.manager import RequestContext
from backend.observability.trace import TraceBuffer
from backend.providers.errors import ModelError
from backend.tools.registry import Registry
from contracts.enums import Decision, ModelMode, OutcomeStatus, Permission, RequestStatus
from contracts.errors import ErrorDetail
from contracts.schemas import AgentRequest, ExecutionPlan, ModelResponse, SecurityDecision, ToolCall, ToolResult, VehicleState

PERMISSIONS = frozenset({Permission.READ, Permission.CONTROL})


class StubModel:
    name = "test-model"
    mode = ModelMode.MOCK

    def __init__(self, plan):
        self.plan = plan

    async def generate(self, request):
        if isinstance(self.plan, Exception):
            raise self.plan
        return ModelResponse.model_construct(model_name=self.name, mode=self.mode, plan=self.plan,
                                             prompt_tokens=None, completion_tokens=None)


class RecordingExecutor:
    """A1 test double for the SecureExecutor protocol."""

    def __init__(self, failure=None):
        self.recorded = []
        self.failure = failure

    async def execute(self, call, permissions):
        self.recorded.append((call, permissions))
        failure = self.failure if len(self.recorded) == 2 else None
        if failure == "exception":
            raise RuntimeError("private-exception-detail")
        deny = failure == "deny"
        state = None if deny or failure == "missing-state" else VehicleState()
        result = ToolResult(
            call_id=uuid4() if failure == "id" else call.call_id,
            name="set_media_playback" if failure == "name" else call.name,
            success=not deny,
            decision=SecurityDecision(decision=Decision.DENY if deny or failure == "security" else Decision.ALLOW,
                                      code="invalid_arguments" if deny else "allowed", state_version=0),
            state=state,
            error=ErrorDetail(code="invalid_arguments", message="参数无效") if deny else None,
        )
        if failure == "invalid-state":
            invalid_state = VehicleState.model_construct(driver_temperature_c=100)
            return result.model_copy(update={"state": invalid_state})
        return result


def invoke(plan, executor):
    request = AgentRequest(session_id=uuid4(), message="明确测试指令")
    traces = TraceBuffer()
    runtime = AgentRuntime(RequestContext(), StubModel(plan), Registry(), executor, traces)
    result = asyncio.run(runtime.handle(request, PERMISSIONS))
    return result, traces.for_session(request.session_id)


@pytest.mark.parametrize(("failure", "code"), [
    ("deny", "invalid_arguments"),
    ("exception", "tool_execution_uncertain"),
    ("id", "tool_result_invalid"),
    ("name", "tool_result_invalid"),
    ("security", "tool_result_invalid"),
    ("missing-state", "tool_result_invalid"),
    ("invalid-state", "tool_result_invalid"),
])
def test_runtime_stops_at_failure_and_keeps_actual_order(failure, code):
    calls = [ToolCall(name="get_vehicle_state") for _ in range(3)]
    executor = RecordingExecutor(failure)
    result, traces = invoke(ExecutionPlan(calls=calls), executor)
    assert [call for call, _ in executor.recorded] == calls[:2]
    assert all(permissions == PERMISSIONS for _, permissions in executor.recorded)
    assert result.status == RequestStatus.PARTIAL and not result.success
    assert result.error.code == code
    assert [step.status for step in result.outcomes] == [OutcomeStatus.SUCCEEDED, OutcomeStatus.FAILED, OutcomeStatus.SKIPPED]
    assert [step.call_id for step in result.outcomes] == [call.call_id for call in calls]
    assert result.outcomes[0].result.state is not None
    assert result.tool_result == result.outcomes[1].result
    assert result.outcomes[2].result is None and result.outcomes[2].error.code == "prior_step_failed"
    attempted = [event for event in traces if event.stage == "tool"]
    assert [(event.call_id, event.step_index) for event in attempted] == [
        (calls[0].call_id, 0), (calls[1].call_id, 1),
    ]
    assert attempted[0].decision == Decision.ALLOW
    assert attempted[0].success and not attempted[1].success
    if failure == "deny":
        assert attempted[1].decision == Decision.DENY and result.tool_result.call_id == calls[1].call_id
    else:
        assert attempted[1].decision is None and result.tool_result is None
        assert "无法确认" in result.message
    assert "private-exception-detail" not in result.model_dump_json()
    assert all("private-exception-detail" not in event.model_dump_json() for event in traces)


@pytest.mark.parametrize("tool_name", [
    "get_vehicle_state",
    "set_driver_temperature",
    "set_media_playback",
    "set_passenger_temperature",
    "set_fan_level",
    "set_driver_seat_heating",
    "set_ambient_light",
    "set_media_volume",
])
def test_step_one_vehicle_tools_require_valid_state_on_success(tool_name):
    call = ToolCall(name=tool_name)
    decision = SecurityDecision(decision=Decision.ALLOW, code="allowed", state_version=0)
    result = ToolResult(call_id=call.call_id, name=call.name, success=True, decision=decision)
    with pytest.raises(ValueError, match="vehicle state"):
        checked_result(call, result)

    state = VehicleState(version=0 if tool_name == "get_vehicle_state" else 1)
    with_state = result.model_copy(update={"state": state})
    assert checked_result(call, with_state).state == state


def test_extension_without_a_vehicle_state_return_requirement_can_succeed():
    call = ToolCall(name="read_example_metadata")
    decision = SecurityDecision(decision=Decision.ALLOW, code="allowed", state_version=0)
    result = ToolResult(call_id=call.call_id, name=call.name, success=True, decision=decision)
    checked = checked_result(call, result)
    assert checked.success and checked.state is None


@pytest.mark.parametrize("kind", ["duplicate", "too_many", "version", "model_error", "empty"])
def test_malformed_or_empty_plans_have_zero_side_effects(kind):
    call = ToolCall(name="get_vehicle_state")
    if kind == "duplicate":
        plan = ExecutionPlan.model_construct(calls=[call, call])
    elif kind == "too_many":
        plan = ExecutionPlan.model_construct(calls=[ToolCall(name=call.name) for _ in range(7)])
    elif kind == "version":
        plan = ExecutionPlan(calls=[call.model_copy(update={"expected_state_version": 0})])
    elif kind == "model_error":
        plan = ModelError("model_http_error")
    else:
        plan = ExecutionPlan()
    executor = RecordingExecutor()
    result, traces = invoke(plan, executor)
    assert not executor.recorded
    assert not result.success and result.outcomes == []
    assert not any(event.stage == "tool" for event in traces)
    assert result.status == (RequestStatus.CLARIFY if kind == "empty" else RequestStatus.FAILED)
    assert result.error.code == {"empty": "no_tool_proposal", "model_error": "model_http_error"}.get(kind, "invalid_plan")


def test_success_returns_legacy_last_result_and_actual_step_results():
    calls = [ToolCall(name="get_vehicle_state") for _ in range(2)]
    result, traces = invoke(ExecutionPlan(calls=calls), RecordingExecutor())
    assert result.status == RequestStatus.SUCCESS and result.success
    assert result.tool_result == result.outcomes[-1].result
    assert [step.result.call_id for step in result.outcomes] == [call.call_id for call in calls]
    assert [event.step_index for event in traces if event.stage == "tool"] == [0, 1]
