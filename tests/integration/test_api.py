from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.main import create_app
from backend.providers.config import ModelConfig
from contracts.schemas import AgentResponse, TraceEvent, VehicleState, WebSocketEvent


@pytest.fixture
def client():
    with TestClient(create_app(ModelConfig()), base_url="http://127.0.0.1") as test_client:
        yield test_client


def test_runtime_lifecycle_tools_chat_and_websocket(client):
    session_id = str(uuid4())
    assert client.get("/api/v1/health").json()["model_mode"] == "mock"
    assert {tool["name"] for tool in client.get("/api/v1/tools").json()} == {
        "set_driver_temperature", "get_vehicle_state", "set_media_playback",
    }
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
