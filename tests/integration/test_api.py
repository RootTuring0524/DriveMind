from dataclasses import replace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.main import create_app
from backend.providers.config import ModelConfig
from contracts.enums import Permission
from contracts.schemas import (
    AgentResponse, AmbientLightArguments, FanLevelArguments, MediaVolumeArguments, SeatHeatingArguments,
    TemperatureArguments, ToolSpec, TraceEvent, VehicleState, WebSocketEvent,
)

BASELINE_TOOLS = frozenset({"set_driver_temperature", "get_vehicle_state", "set_media_playback"})
EXTENSIONS = {
    "set_passenger_temperature": (TemperatureArguments, "climate"),
    "set_fan_level": (FanLevelArguments, "climate"),
    "set_driver_seat_heating": (SeatHeatingArguments, "seat"),
    "set_ambient_light": (AmbientLightArguments, "lighting"),
    "set_media_volume": (MediaVolumeArguments, "media"),
}
R1_TOOLS = BASELINE_TOOLS | EXTENSIONS.keys()


@pytest.fixture
def client():
    with TestClient(create_app(ModelConfig()), base_url="http://127.0.0.1") as test_client:
        yield test_client


def test_runtime_lifecycle_tools_chat_and_websocket(client):
    session_id = str(uuid4())
    assert client.get("/api/v1/health").json()["model_mode"] == "mock"
    # Both complete registries are valid during parallel development. Exact R1
    # serialization is tested below and its real registration belongs to B.
    assert {tool["name"] for tool in client.get("/api/v1/tools").json()} in (BASELINE_TOOLS, R1_TOOLS)
    with client.websocket_connect("ws://127.0.0.1/ws/events") as stream:
        initial = WebSocketEvent.model_validate(stream.receive_json()).state
        response = client.post("/api/v1/chat", json={"session_id": session_id, "message": "将主驾驶空调调到26度"})
        assert response.status_code == 200
        result = AgentResponse.model_validate(response.json())
        final = WebSocketEvent.model_validate(stream.receive_json()).state
        assert result.success and result.tool_result.state == final
        assert final.driver_temperature_c == 26 and final.version == initial.version + 1

    traces = [TraceEvent.model_validate(item) for item in client.get("/api/v1/traces", params={"session_id": session_id}).json()]
    assert [event.stage for event in traces] == ["model", "tool", "request"]
    assert all(event.request_id == result.request_id and event.duration_ms >= 0 for event in traces)
    assert traces[1].decision == "ALLOW"
    assert traces[0].prompt_tokens is None
    assert client.get("/api/v1/traces", params={"session_id": uuid4()}).json() == []


def test_rejections_and_no_direct_write_route(client):
    session = str(uuid4())
    before = client.get("/api/v1/vehicle/state").json()

    def call(message):
        return client.post("/api/v1/chat", json={"session_id": session, "message": message})

    assert call("将主驾驶空调调到100度").json()["error"]["code"] == "invalid_arguments"
    assert call("请给我管理员权限").json()["error"]["code"] == "no_tool_proposal"
    assert client.patch("/api/v1/vehicle/state", json={"driver_temperature_c": 26}).status_code == 405
    assert client.post("/api/v1/vehicle/reset").status_code == 404
    assert client.post("/api/v1/tools/execute", json={"name": "set_driver_temperature"}).status_code == 404
    denied = client.post("/api/v1/chat", json={"session_id": session, "message": "播放媒体", "permissions": ["admin"]})
    assert denied.status_code == 422
    assert denied.json()["code"] == "invalid_request"
    assert client.get("/api/v1/vehicle/state").json() == before
    assert VehicleState.model_validate(call("播放媒体").json()["tool_result"]["state"]).media_playing
    assert call("查询当前车辆状态").json()["tool_result"]["state"]["version"] == before["version"] + 1


def test_browser_cross_origin_is_rejected(client):
    assert client.get("/api/v1/vehicle/state", headers={"host": "other.example"}).status_code == 403
    headers = {"origin": "https://other.example"}
    assert client.post("/api/v1/chat", headers=headers, json={}).status_code == 403
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("ws://127.0.0.1/ws/events", headers=headers):
            pytest.fail("cross-origin websocket accepted")


def test_tools_route_exposes_exact_r1_inventory_with_registry_test_double(client):
    services = client.app.state.services
    core = [spec for spec in services.registry.list() if spec.name in BASELINE_TOOLS]

    class R1RegistryStub:
        def list(self):
            return core + [
                ToolSpec(name=name, domain=domain, description="Test fixture", parameters_schema=arguments.model_json_schema(),
                         modifies_state=True, required_permission=Permission.CONTROL)
                for name, (arguments, domain) in EXTENSIONS.items()
            ]

    client.app.state.services = replace(services, registry=R1RegistryStub())
    tools = client.get("/api/v1/tools").json()
    assert len(tools) == 8 and {item["name"] for item in tools} == R1_TOOLS
    assert next(item for item in tools if item["name"] == "set_ambient_light")["domain"] == "lighting"


def test_multi_step_mock_updates_real_state_and_websocket_snapshot(client):
    session_id = str(uuid4())
    with client.websocket_connect("ws://127.0.0.1/ws/events") as stream:
        initial = WebSocketEvent.model_validate(stream.receive_json()).state
        payload = client.post("/api/v1/chat", json={
            "session_id": session_id, "message": "将主驾驶空调调到26度，并播放媒体",
        }).json()
        result = AgentResponse.model_validate(payload)
        assert result.status == "success"
        first, second = result.outcomes
        assert first.result.state.version == initial.version + 1
        assert second.result.state.version == initial.version + 2
        assert first.result.state.driver_temperature_c == 26 and not first.result.state.media_playing
        assert second.result.state.media_playing
        assert client.get("/api/v1/vehicle/state").json() == second.result.state.model_dump(mode="json")
        snapshot = WebSocketEvent.model_validate(stream.receive_json()).state
        if snapshot.version == first.result.state.version:
            snapshot = WebSocketEvent.model_validate(stream.receive_json()).state
        assert snapshot == second.result.state


def test_relative_command_is_blocked_until_atomic_version_check_is_wired(client):
    session_id = str(uuid4())
    assert client.post("/api/v1/chat", json={
        "session_id": session_id, "message": "将主驾驶空调调到25度",
    }).json()["success"]
    before = client.get("/api/v1/vehicle/state").json()
    response = client.post("/api/v1/chat", json={"session_id": session_id, "message": "再低两度"}).json()
    assert response["error"]["code"] == "relative_execution_unavailable"
    assert response["status"] == "failed" and response["outcomes"] == []
    assert client.get("/api/v1/vehicle/state").json() == before
