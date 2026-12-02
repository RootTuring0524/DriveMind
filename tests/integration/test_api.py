import asyncio
from uuid import uuid4

import pytest
from anyio import CancelScope, create_task_group, fail_after, wait_all_tasks_blocked
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from backend.main import create_app
from backend.providers.config import ModelConfig
from contracts.schemas import AgentResponse, ToolSpec, TraceEvent, VehicleState, WebSocketEvent

R1_TOOLS = {
    "get_vehicle_state": ("vehicle", None),
    "set_driver_temperature": ("climate", "temperature_c"),
    "set_passenger_temperature": ("climate", "temperature_c"),
    "set_fan_level": ("climate", "level"),
    "set_driver_seat_heating": ("seat", "level"),
    "set_ambient_light": ("lighting", "enabled"),
    "set_media_playback": ("media", "playing"),
    "set_media_volume": ("media", "volume"),
}


@pytest.fixture
def client():
    with TestClient(create_app(ModelConfig()), base_url="http://127.0.0.1") as test_client:
        yield test_client


def test_runtime_lifecycle_tools_chat_and_websocket(client):
    session_id = str(uuid4())
    assert client.get("/api/v1/health").json()["model_mode"] == "mock"
    tools = client.get("/api/v1/tools").json()
    assert len(tools) == 8 and {tool["name"] for tool in tools} == R1_TOOLS.keys()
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


def test_tools_route_exposes_exact_r1_inventory_and_permissions(client):
    response = client.get("/api/v1/tools")
    assert response.status_code == 200
    tools = [ToolSpec.model_validate(item) for item in response.json()]
    assert len(tools) == 8 and {item.name for item in tools} == R1_TOOLS.keys()
    for item in tools:
        domain, argument = R1_TOOLS[item.name]
        assert item.domain == domain
        assert item.modifies_state is (argument is not None)
        assert item.required_permission == ("vehicle:control" if argument else "vehicle:read")
        assert item.parameters_schema["additionalProperties"] is False
        assert set(item.parameters_schema.get("properties", {})) == ({argument} if argument else set())
        assert item.parameters_schema.get("required", []) == ([argument] if argument else [])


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


@pytest.mark.parametrize(("command", "relative", "field", "start", "finish", "tool"), [
    ("将主驾驶空调调到25度", "再低两度", "driver_temperature_c", 25, 23, "set_driver_temperature"),
    ("将副驾驶空调调到23度", "再高两度", "passenger_temperature_c", 23, 25, "set_passenger_temperature"),
])
def test_relative_command_updates_real_simulator_and_websocket(client, command, relative, field, start, finish, tool):
    session_id = str(uuid4())
    with client.websocket_connect("ws://127.0.0.1/ws/events") as stream:
        initial = WebSocketEvent.model_validate(stream.receive_json()).state
        assert client.post("/api/v1/chat", json={"session_id": session_id, "message": command}).json()["success"]
        before = WebSocketEvent.model_validate(stream.receive_json()).state
        assert getattr(before, field) == start and before.version == initial.version + 1
        other = "passenger_temperature_c" if field == "driver_temperature_c" else "driver_temperature_c"
        assert getattr(before, other) == getattr(initial, other)
        response = client.post("/api/v1/chat", json={"session_id": session_id, "message": relative})
        assert response.status_code == 200
        result = AgentResponse.model_validate(response.json())
        after = WebSocketEvent.model_validate(stream.receive_json()).state
        assert result.success and result.status == "success"
        outcome, = result.outcomes
        assert outcome.tool_name == tool and outcome.result == result.tool_result
        assert outcome.result.state == after and outcome.result.decision.state_version == before.version
        assert outcome.result.decision.decision == "ALLOW"
        assert getattr(after, field) == finish and after.version == before.version + 1
        assert getattr(after, other) == getattr(before, other) and after.timestamp >= before.timestamp
        assert VehicleState.model_validate(client.get("/api/v1/vehicle/state").json()) == after

    traces = client.get("/api/v1/traces", params={"session_id": session_id}).json()
    relative_events = [event for event in traces if event["request_id"] == str(result.request_id)]
    assert [event["stage"] for event in relative_events] == ["tool", "request"]
    assert relative_events[0]["call_id"] == str(outcome.call_id)
    assert relative_events[0]["step_index"] == 0 and relative_events[0]["decision"] == "ALLOW"


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
@pytest.mark.parametrize("disconnect_first", [True, False], ids=["disconnect", "host-shutdown"])
async def test_websocket_teardown_releases_subscription_despite_host_cancellation(disconnect_first):
    app = create_app(ModelConfig())
    incoming = asyncio.Queue()
    outgoing = asyncio.Queue()
    cleanup_waiting = asyncio.Event()
    finished = asyncio.Event()
    scope = {
        "type": "websocket",
        "scheme": "ws",
        "path": "/ws/events",
        "root_path": "",
        "query_string": b"",
        "headers": [(b"host", b"127.0.0.1")],
    }

    async def serve(*, task_status):
        with CancelScope() as host:
            task_status.started(host)
            await app(scope, incoming.get, outgoing.put)
        finished.set()

    async with app.router.lifespan_context(app):
        simulator = app.state.services.simulator
        lock = simulator._lock

        class ObservedLock:
            async def __aenter__(self):
                if lock.locked():
                    cleanup_waiting.set()
                return await lock.__aenter__()

            async def __aexit__(self, *exc):
                return await lock.__aexit__(*exc)

        simulator._lock = ObservedLock()
        with fail_after(5):
            async with create_task_group() as server:
                incoming.put_nowait({"type": "websocket.connect"})
                host = await server.start(serve)
                assert (await outgoing.get())["type"] == "websocket.accept"
                assert (await outgoing.get())["type"] == "websocket.send"
                assert len(simulator._subscribers) == 1

                async with lock:
                    if disconnect_first:
                        incoming.put_nowait({"type": "websocket.disconnect", "code": 1000})
                        await cleanup_waiting.wait()
                    host.cancel()
                    await cleanup_waiting.wait()
                    await wait_all_tasks_blocked()
                    assert not finished.is_set(), "The subscription must be removed before the connection exits"

                await finished.wait()
                assert not simulator._subscribers
