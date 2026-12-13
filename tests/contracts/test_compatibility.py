import asyncio
import json
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from backend.main import create_app
from backend.providers.adapters.openai_compatible import OpenAICompatibleProvider
from backend.providers.config import ModelConfig
from backend.tools.registry import Registry
from contracts.enums import ModelMode, OutcomeStatus, RequestStatus
from contracts.schemas import (
    AgentResponse, ExecutionPlan, ModelRequest, ModelResponse, SecurityDecision, ToolCall, ToolResult,
    TraceEvent, VehicleState, WebSocketEvent,
)
from scripts.contracts.generate_schemas import OUTPUT, artifacts


def test_committed_schemas_match_runtime():
    for path, expected in artifacts().items():
        assert path.read_text(encoding="utf-8") == expected, path


def test_openapi_keeps_stable_routes_and_websocket_model():
    document = json.loads((OUTPUT / "openapi.json").read_text(encoding="utf-8"))
    assert set(document["paths"]) == {
        "/api/v1/health", "/api/v1/vehicle/state", "/api/v1/chat", "/api/v1/tools", "/api/v1/traces",
    }
    assert document["paths"]["/api/v1/chat"]["post"]["requestBody"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/AgentRequest",
    }
    assert document["x-websocket"] == {
        "path": "/ws/events", "serverMessage": {"$ref": "#/components/schemas/WebSocketEvent"},
    }
    assert {"Confirmation", "ExecutionPlan", "ModelResponse", "WebSocketEvent"} <= set(document["components"]["schemas"])


def test_generated_contracts_document_step_one_shapes():
    document = json.loads((OUTPUT / "openapi.json").read_text(encoding="utf-8"))
    schemas = document["components"]["schemas"]
    assert document["info"]["version"] == "0.2.0"
    assert schemas["ExecutionPlan"]["properties"]["calls"]["maxItems"] == 6
    assert schemas["OutcomeStatus"]["enum"] == ["succeeded", "failed", "skipped"]
    assert schemas["RequestStatus"]["enum"] == ["success", "partial", "failed", "clarify"]
    assert schemas["ContextSnapshot"]["properties"]["vehicle_state"]["anyOf"][0]["$ref"] == "#/components/schemas/VehicleState"
    assert schemas["ToolOutcome"]["properties"]["result"]["anyOf"][0]["$ref"] == "#/components/schemas/ToolResult"
    assert schemas["FanLevelArguments"]["additionalProperties"] is False
    assert schemas["FanLevelArguments"]["properties"]["level"]["maximum"] == 5
    assert {"driver_temperature_c", "passenger_temperature_c", "fan_level", "ambient_light_on"} <= set(schemas["VehicleState"]["required"])


@pytest.mark.parametrize(("name", "model"), [
    ("agent_response", AgentResponse),
    ("agent_response_denied", AgentResponse),
    ("agent_response_partial", AgentResponse),
    ("execution_plan", ExecutionPlan),
    ("model_request", ModelRequest),
    ("model_response", ModelResponse),
    ("security_decision", SecurityDecision),
    ("tool_call", ToolCall),
    ("tool_result", ToolResult),
    ("trace_event", TraceEvent),
    ("vehicle_state", VehicleState),
    ("websocket_event", WebSocketEvent),
])
def test_fixture_round_trips_through_its_public_model(name, model):
    data = (OUTPUT.parent / "fixtures" / f"{name}.json").read_text(encoding="utf-8")
    assert model.model_validate_json(data).model_dump(mode="json") == json.loads(data)


def test_partial_fixture_keeps_attempted_result_and_skips_suffix():
    fixture = OUTPUT.parent / "fixtures" / "agent_response_partial.json"
    data = json.loads(fixture.read_text(encoding="utf-8"))
    response = AgentResponse.model_validate(data)
    assert response.status == RequestStatus.PARTIAL and not response.success
    success, failure, skipped = response.outcomes
    assert success.status == OutcomeStatus.SUCCEEDED and success.result.state.version == 1
    assert failure.status == OutcomeStatus.FAILED and failure.result.decision.decision == "DENY"
    assert response.tool_result == failure.result and response.error == failure.error
    assert skipped.status == OutcomeStatus.SKIPPED and skipped.result is None
    data["outcomes"] = [data["outcomes"][1], data["outcomes"][0], data["outcomes"][2]]
    with pytest.raises(ValidationError, match="Only skipped steps"):
        AgentResponse.model_validate(data)


def test_unknown_tool_is_redacted_in_its_outcome_while_legacy_result_is_compatible():
    fixture = OUTPUT.parent / "fixtures" / "agent_response_denied.json"
    response = AgentResponse.model_validate_json(fixture.read_text(encoding="utf-8"))
    assert not response.success and response.status == RequestStatus.FAILED
    assert response.outcomes[0].tool_name is None
    assert response.tool_result.name == "unregistered_example"
    assert response.error.code == "unknown_tool"


def test_compatible_adapter_preserves_plan_order_and_service_owned_call_ids():
    def multiple_calls(_request):
        return httpx.Response(200, json={"choices": [{"message": {
            "role": "assistant",
            "tool_calls": [
                {"id": "call_first", "type": "function", "expected_state_version": 7,
                 "function": {"name": "get_vehicle_state", "arguments": "{}"}},
                {"id": "call_second", "type": "function",
                 "function": {"name": "set_media_playback", "arguments": '{"playing":true}'}},
            ],
        }}]})

    async def probe():
        config = ModelConfig(ModelMode.OPENAI_COMPATIBLE, "test-model", "https://model.example/v1", "test-only")
        async with httpx.AsyncClient(transport=httpx.MockTransport(multiple_calls)) as client:
            provider = OpenAICompatibleProvider(config, client)
            result = await provider.generate(ModelRequest(
                request_id=uuid4(), session_id=uuid4(), message="Query and play media", tools=Registry().list(),
            ))
            first, second = result.plan.calls
            assert [first.name, second.name] == ["get_vehicle_state", "set_media_playback"]
            assert first.arguments == {} and second.arguments == {"playing": True}
            assert first.call_id != second.call_id
            assert first.expected_state_version is None and second.expected_state_version is None

    asyncio.run(probe())


def test_bootstrap_routes_serve_additive_fields_without_changing_tool_execution():
    with TestClient(create_app(ModelConfig()), base_url="http://127.0.0.1") as client:
        with client.websocket_connect("ws://127.0.0.1/ws/events") as stream:
            initial = stream.receive_json()
            assert initial["state"]["passenger_temperature_c"] == 22
            assert initial["state"]["fan_level"] == 2
            response = client.post("/api/v1/chat", json={
                "session_id": str(uuid4()), "message": "将主驾驶空调调到26度",
            })
            data = response.json()
            assert response.status_code == 200 and data["success"]
            assert data["status"] == "success"
            outcome, = data["outcomes"]
            assert outcome["status"] == "succeeded" and outcome["tool_name"] == "set_driver_temperature"
            assert outcome["result"] == data["tool_result"]
            assert outcome["call_id"] == data["tool_result"]["call_id"]
            updated = stream.receive_json()["state"]
            assert updated == data["tool_result"]["state"]
            assert updated["driver_temperature_c"] == 26 and updated["passenger_temperature_c"] == 22
            assert updated["version"] == initial["state"]["version"] + 1
        assert client.get("/api/v1/vehicle/state").json() == updated
