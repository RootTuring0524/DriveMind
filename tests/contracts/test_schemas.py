from uuid import uuid4

import pytest
from pydantic import ValidationError

from contracts.schemas import AgentRequest, ToolCall, VehicleState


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
