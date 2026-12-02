from uuid import uuid4

import pytest
from pydantic import ValidationError

from contracts.enums import OutcomeStatus, RequestStatus, ToolDomain
from contracts.errors import ErrorDetail
from contracts.schemas import (
    AgentRequest, AgentResponse, AmbientLightArguments, ContextSnapshot, ExecutionPlan, FanLevelArguments,
    MediaPlaybackArguments, MediaVolumeArguments, ModelRequest, SeatHeatingArguments, TemperatureArguments,
    ToolCall, ToolOutcome, ToolSpec, TraceEvent, VehicleState, VehicleStateArguments,
)


def test_agent_request_identity_and_untrusted_fields():
    session_id = uuid4()
    request = AgentRequest(session_id=session_id, message=" 查询车辆状态 ")
    assert request.message == "查询车辆状态"
    assert request.request_id != session_id
    assert AgentRequest.model_validate_json(request.model_dump_json()) == request
    with pytest.raises(ValidationError):
        AgentRequest(session_id=session_id, message="查询车辆状态", permissions=["vehicle:control"])


@pytest.mark.parametrize("temperature", ["26", True, 15, 31])
def test_vehicle_temperature_invariant(temperature):
    with pytest.raises(ValidationError):
        VehicleState(driver_temperature_c=temperature)


def test_tool_name_contract():
    with pytest.raises(ValidationError):
        ToolCall(name="path/to/executor")


def test_bootstrap_payloads_receive_additive_defaults():
    state = VehicleState(driver_temperature_c=24, media_playing=True)
    assert state.driver_temperature_c == 24 and state.media_playing
    assert (
        state.passenger_temperature_c, state.fan_level, state.driver_seat_heating_level,
        state.ambient_light_on, state.media_volume,
    ) == (22, 2, 0, False, 30)
    call = ToolCall(name="set_driver_temperature", arguments={"temperature_c": 24})
    assert call.expected_state_version is None
    spec = ToolSpec(name=call.name, description="Set temperature", parameters_schema={},
                    modifies_state=True, required_permission="vehicle:control")
    assert spec.domain == ToolDomain.VEHICLE

    ids = {"request_id": uuid4(), "session_id": uuid4()}
    assert ModelRequest(**ids, message="Set temperature", tools=[spec]).context is None
    response = AgentResponse(**ids, model="mock", success=True, message="Done")
    trace = TraceEvent(**ids, stage="tool", model_name="mock", mode="mock", duration_ms=0, success=True)
    assert response.status is None and response.outcomes == []
    assert trace.call_id is None and trace.step_index is None


@pytest.mark.parametrize(("field", "values"), [
    ("passenger_temperature_c", ("26", True, 15, 31, 26.0)),
    ("fan_level", ("2", True, -1, 6, 2.0)),
    ("driver_seat_heating_level", ("1", True, -1, 4, 1.0)),
    ("ambient_light_on", ("true", 0, 1, None)),
    ("media_volume", ("30", True, -1, 101, 30.0)),
])
def test_extension_fields_reject_coercion_and_out_of_range_values(field, values):
    for value in values:
        with pytest.raises(ValidationError):
            VehicleState.model_validate({field: value})


@pytest.mark.parametrize(("model", "key", "valid", "invalid"), [
    (TemperatureArguments, "temperature_c", (16, 30), (15, 31, "26", False)),
    (MediaPlaybackArguments, "playing", (True, False), ("true", 1, 0)),
    (FanLevelArguments, "level", (0, 5), (-1, 6, "2", True)),
    (SeatHeatingArguments, "level", (0, 3), (-1, 4, "2", True)),
    (AmbientLightArguments, "enabled", (True, False), ("true", 1, 0)),
    (MediaVolumeArguments, "volume", (0, 100), (-1, 101, "30", True)),
])
def test_fixed_tool_argument_contracts_are_strict_and_closed(model, key, valid, invalid):
    for value in valid:
        data = {key: value}
        assert model.model_validate(data).model_dump() == data
    for value in invalid:
        with pytest.raises(ValidationError):
            model.model_validate({key: value})
    with pytest.raises(ValidationError):
        model.model_validate({key: valid[0], "unknown": True})


def test_read_arguments_and_raw_tool_proposals_have_separate_validation():
    assert VehicleStateArguments.model_validate({}).model_dump() == {}
    with pytest.raises(ValidationError):
        VehicleStateArguments.model_validate({"version": 0})
    # Raw proposals retain rejected values and unknown names for the security boundary.
    assert ToolCall(name="set_driver_temperature", arguments={"temperature_c": 100}).arguments == {"temperature_c": 100}
    assert ToolCall(name="unregistered_example").name == "unregistered_example"


def test_plan_keeps_order_and_rejects_the_seventh_call():
    calls = [ToolCall(name="get_vehicle_state") for _ in range(7)]
    assert ExecutionPlan().calls == []
    assert ExecutionPlan(calls=calls[:6]).calls == calls[:6]
    with pytest.raises(ValidationError, match="at most 6"):
        ExecutionPlan(calls=calls)


def test_plan_rejects_duplicate_ids_even_when_names_differ():
    identifier = uuid4()
    first = ToolCall(call_id=identifier, name="get_vehicle_state")
    second = ToolCall(call_id=identifier, name="set_media_playback", arguments={"playing": True})
    with pytest.raises(ValidationError, match="call_id values must be unique"):
        ExecutionPlan(calls=[first, second])


@pytest.mark.parametrize("version", [-1, "1", True, 1.0])
def test_expected_version_must_be_a_strict_nonnegative_integer(version):
    with pytest.raises(ValidationError):
        ToolCall(name="get_vehicle_state", expected_state_version=version)


def test_server_context_cannot_be_submitted_in_chat():
    session_id = uuid4()
    with pytest.raises(ValidationError):
        AgentRequest(session_id=session_id, message="Set temperature", context={"temperature_reference": "driver"})
    with pytest.raises(ValidationError):
        ContextSnapshot(temperature_reference="rear")
    assert ContextSnapshot(temperature_reference="passenger").temperature_reference == "passenger"


def test_skipped_outcome_requires_the_specific_reason():
    with pytest.raises(ValidationError, match="prior_step_failed"):
        ToolOutcome(call_id=uuid4(), status=OutcomeStatus.SKIPPED, error=ErrorDetail(code="unknown_tool", message="No"))


def test_request_status_preserves_legacy_success_semantics():
    ids = {"request_id": uuid4(), "session_id": uuid4()}
    reason = ErrorDetail(code="unresolved", message="Clarify your request")
    assert AgentResponse(**ids, status=RequestStatus.CLARIFY, success=False, model="mock",
                         message=reason.message, error=reason).outcomes == []
    with pytest.raises(ValidationError, match="success must agree"):
        AgentResponse(**ids, status=RequestStatus.PARTIAL, success=True, model="mock", message="Incorrect success")
