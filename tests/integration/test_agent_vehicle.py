import asyncio
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.agent import runtime as runtime_module
from backend.dependencies import local_simulator_permissions
from backend.main import create_app
from backend.providers.config import ModelConfig
from backend.security.secure_executor import DriveGuard
from contracts.enums import Decision, Permission, RequestStatus
from contracts.schemas import AgentResponse, VehicleState, WebSocketEvent

BASE_URL = "http://127.0.0.1"
CHAT = "/api/v1/chat"
STATE = "/api/v1/vehicle/state"


@pytest.fixture
def client():
    with TestClient(create_app(ModelConfig()), base_url=BASE_URL) as connection:
        yield connection


def chat_payload(session_id, command, **fields):
    return {"session_id": str(session_id), "message": command, **fields}


def chat(client, session_id, command, **fields):
    response = client.post(CHAT, json=chat_payload(session_id, command, **fields))
    assert response.status_code == 200
    return AgentResponse.model_validate(response.json())


def tool_traces(client, result):
    response = client.get("/api/v1/traces", params={"session_id": str(result.session_id)})
    assert response.status_code == 200
    return [event for event in response.json() if event["request_id"] == str(result.request_id) and event["stage"] == "tool"]


@pytest.mark.parametrize(("command", "tool", "changed", "value"), [
    ("查询当前车辆状态", "get_vehicle_state", None, None),
    ("将主驾驶空调调到26度", "set_driver_temperature", "driver_temperature_c", 26),
    ("将副驾驶空调调到23度", "set_passenger_temperature", "passenger_temperature_c", 23),
    ("将风量调到5档", "set_fan_level", "fan_level", 5),
    ("将主驾驶座椅加热调到3档", "set_driver_seat_heating", "driver_seat_heating_level", 3),
    ("打开氛围灯", "set_ambient_light", "ambient_light_on", True),
    ("播放媒体", "set_media_playback", "media_playing", True),
    ("将媒体音量调到42", "set_media_volume", "media_volume", 42),
])
def test_actual_r1_tools_through_chat(client, command, tool, changed, value):
    before = VehicleState.model_validate(client.get(STATE).json())
    result = chat(client, uuid4(), command)
    after = VehicleState.model_validate(client.get(STATE).json())
    assert result.status == RequestStatus.SUCCESS
    outcome, = result.outcomes
    assert outcome.tool_name == tool and outcome.result == result.tool_result
    assert outcome.result.state == after
    assert outcome.result.decision.decision == Decision.ALLOW
    assert outcome.result.decision.state_version == before.version
    assert after.version == before.version + int(changed is not None)
    if changed is None:
        assert after == before
    else:
        expected = before.model_dump(exclude={"version", "timestamp"}) | {changed: value}
        assert after.model_dump(exclude={"version", "timestamp"}) == expected
        assert after.timestamp >= before.timestamp
    trace, = tool_traces(client, result)
    assert (trace["call_id"], trace["decision"], trace["step_index"]) == (str(outcome.call_id), "ALLOW", 0)


def test_relative_memory_is_isolated_and_uses_current_vehicle_state(client):
    driver_session, other_session = uuid4(), uuid4()
    assert chat(client, driver_session, "将主驾驶空调调到25度").success
    assert chat(client, other_session, "将主驾驶空调调到28度").success
    before = VehicleState.model_validate(client.get(STATE).json())

    fresh_session = uuid4()
    clarification = chat(client, fresh_session, "再低两度")
    assert clarification.status == RequestStatus.CLARIFY
    assert clarification.error.code == "temperature_reference_required" and not clarification.outcomes
    assert tool_traces(client, clarification) == []
    assert VehicleState.model_validate(client.get(STATE).json()) == before

    result = chat(client, driver_session, "再低两度")
    assert result.status == RequestStatus.SUCCESS and result.tool_result.state.driver_temperature_c == 26
    assert result.tool_result.state.passenger_temperature_c == before.passenger_temperature_c
    assert result.tool_result.decision.state_version == before.version
    assert result.tool_result.state.version == before.version + 1
    other_traces = client.get("/api/v1/traces", params={"session_id": str(other_session)}).json()
    assert other_traces and all(event["request_id"] != str(result.request_id) for event in other_traces)


def test_relative_out_of_range_does_not_update_state_or_memory(client):
    session = uuid4()
    assert chat(client, session, "将副驾驶空调调到17度").success
    before = VehicleState.model_validate(client.get(STATE).json())
    denied = chat(client, session, "再低两度")
    assert denied.status == RequestStatus.FAILED and not denied.success
    assert denied.error.code == "invalid_arguments"
    assert denied.tool_result.decision.decision == Decision.DENY and denied.tool_result.state is None
    assert denied.tool_result.decision.state_version == before.version
    assert VehicleState.model_validate(client.get(STATE).json()) == before
    assert tool_traces(client, denied)[0]["decision"] == "DENY"
    recovered = chat(client, session, "再高两度")
    assert recovered.tool_result.state.passenger_temperature_c == 19
    assert recovered.tool_result.state.version == before.version + 1


def test_relative_is_denied_with_server_side_read_only_permissions(client):
    # Exercise the real DriveGuard with a restricted principal supplied by the API dependency.
    client.app.dependency_overrides[local_simulator_permissions] = lambda: frozenset({Permission.READ})
    before = VehicleState.model_validate(client.get(STATE).json())
    response = chat(client, uuid4(), "再高两度", ui_context={
        "screen": "cockpit", "selected_entity": "passenger_temperature",
    })
    assert response.status == RequestStatus.FAILED
    assert response.error.code == "permission_denied"
    assert response.tool_result.decision.decision == Decision.DENY
    assert VehicleState.model_validate(client.get(STATE).json()) == before


def test_chat_cannot_supply_a_state_version_or_server_context(client):
    session = uuid4()
    assert chat(client, session, "将主驾驶空调调到25度").success
    before = VehicleState.model_validate(client.get(STATE).json())
    for fields in ({"expected_state_version": before.version}, {
        "context": {"temperature_reference": "passenger"},
    }):
        denial = client.post(CHAT, json=chat_payload(session, "再低两度", **fields))
        assert denial.status_code == 422 and denial.json()["code"] == "invalid_request"
        assert VehicleState.model_validate(client.get(STATE).json()) == before


def test_passenger_rejection_keeps_first_update_and_skips_media_with_real_websocket(client):
    with client.websocket_connect("ws://127.0.0.1/ws/events") as stream:
        before = WebSocketEvent.model_validate(stream.receive_json()).state
        result = chat(client, uuid4(), "将主驾驶空调调到26度，并将副驾驶空调调到100度，并播放媒体")
        assert result.status == RequestStatus.PARTIAL and not result.success
        first, denied, skipped = result.outcomes
        assert [step.status for step in result.outcomes] == ["succeeded", "failed", "skipped"]
        assert [step.tool_name for step in result.outcomes] == [
            "set_driver_temperature", "set_passenger_temperature", "set_media_playback",
        ]
        assert denied.result.decision.decision == Decision.DENY and result.error.code == "invalid_arguments"
        assert result.tool_result == denied.result
        assert skipped.error.code == "prior_step_failed" and skipped.result is None
        after = VehicleState.model_validate(client.get(STATE).json())
        assert after == first.result.state == WebSocketEvent.model_validate(stream.receive_json()).state
        assert after.version == before.version + 1 and after.driver_temperature_c == 26
        assert after.passenger_temperature_c == before.passenger_temperature_c
        assert after.media_playing is before.media_playing
        assert [(trace["call_id"], trace["step_index"], trace["decision"]) for trace in tool_traces(client, result)] == [
            (str(first.call_id), 0, "ALLOW"), (str(denied.call_id), 1, "DENY"),
        ]


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_relative_version_competition_calls_real_guard_once_per_request(monkeypatch):
    app = create_app(ModelConfig())
    actual_prepare = runtime_module.relative_call
    actual_execute = DriveGuard.execute
    prepared = []
    attempted = []
    both_prepared = asyncio.Event()
    published = []

    async def prepare_together(vehicle, target, delta):
        # Allow the real read and version binding, then align both snapshots before executing.
        call = await actual_prepare(vehicle, target, delta)
        prepared.append(call)
        if len(prepared) == 2:
            both_prepared.set()
        await both_prepared.wait()
        return call

    async def observe_guard(guard, call, permissions):
        if call.expected_state_version is not None:
            attempted.append(call)
        return await actual_execute(guard, call, permissions)

    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=BASE_URL,
    ) as api:
        first_session, second_session = uuid4(), uuid4()
        for session, command in (
            (first_session, "将主驾驶空调调到25度"), (second_session, "将副驾驶空调调到23度"),
        ):
            seeded = await api.post(CHAT, json=chat_payload(session, command))
            assert seeded.status_code == 200 and seeded.json()["success"]
        simulator = app.state.services.simulator
        before = await simulator.read()
        assert (before.driver_temperature_c, before.passenger_temperature_c, before.version) == (25, 23, 2)
        actual_publish = simulator._publish

        def observe_publish(state):
            published.append(state)
            actual_publish(state)

        monkeypatch.setattr(runtime_module, "relative_call", prepare_together)
        monkeypatch.setattr(DriveGuard, "execute", observe_guard)
        monkeypatch.setattr(simulator, "_publish", observe_publish)

        async with simulator.subscribe() as events:
            assert events.get_nowait().state == before
            async with asyncio.timeout(10):
                responses = await asyncio.gather(
                    api.post(CHAT, json=chat_payload(first_session, "再低两度")),
                    api.post(CHAT, json=chat_payload(second_session, "再高两度")),
                )
            assert all(response.status_code == 200 for response in responses)
            results = [AgentResponse.model_validate(response.json()) for response in responses]
            winner, = [result for result in results if result.success]
            stale, = [result for result in results if not result.success]
            assert stale.status == RequestStatus.FAILED and stale.error.code == "stale_state_version"
            assert stale.tool_result.decision.decision == Decision.DENY and stale.tool_result.state is None
            assert stale.tool_result.decision.state_version == before.version + 1
            assert winner.tool_result.decision.state_version == before.version
            assert {call.call_id for call in attempted} == {call.call_id for call in prepared}
            assert [call.expected_state_version for call in attempted] == [before.version, before.version]
            assert len(prepared) == 2
            committed = VehicleState.model_validate((await api.get(STATE)).json())
            assert committed.version == before.version + 1
            assert committed == winner.tool_result.state == events.get_nowait().state
            assert published == [committed] and events.empty()
            temperatures = (committed.driver_temperature_c, committed.passenger_temperature_c)
            assert temperatures == ((23, 23) if winner.session_id == first_session else (25, 25))

        for result in results:
            trace_response = await api.get("/api/v1/traces", params={"session_id": str(result.session_id)})
            trace = [event for event in trace_response.json() if event["request_id"] == str(result.request_id)]
            assert [event["stage"] for event in trace] == ["tool", "request"]
            assert trace[0]["call_id"] == str(result.tool_result.call_id)
            assert trace[0]["decision"] == result.tool_result.decision.decision


def test_relative_write_is_denied_when_simulator_is_moving():
    # Explicit test scenario. The public API still cannot reset or write simulator state directly.
    with TestClient(create_app(ModelConfig(), testing=True), base_url=BASE_URL) as connection:
        simulator = connection.app.state.services.simulator
        connection.portal.call(simulator.reset_for_test, VehicleState(speed_kph=15))
        before = VehicleState.model_validate(connection.get(STATE).json())
        denied = chat(connection, uuid4(), "再低两度", ui_context={
            "screen": "cockpit", "selected_entity": "driver_temperature",
        })
        assert denied.status == RequestStatus.FAILED and denied.error.code == "vehicle_moving"
        assert denied.tool_result.decision.decision == Decision.DENY
        assert denied.tool_result.decision.state_version == before.version
        assert VehicleState.model_validate(connection.get(STATE).json()) == before


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_intervening_absolute_write_prevents_stale_relative_event(monkeypatch):
    app = create_app(ModelConfig())
    actual_prepare = runtime_module.relative_call
    snapshot_read = asyncio.Event()
    intervening_write_done = asyncio.Event()
    prepared = []

    async def pause_after_read(vehicle, target, delta):
        call = await actual_prepare(vehicle, target, delta)
        prepared.append(call)
        snapshot_read.set()
        await intervening_write_done.wait()
        return call

    monkeypatch.setattr(runtime_module, "relative_call", pause_after_read)
    async with app.router.lifespan_context(app), httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url=BASE_URL,
    ) as api:
        session = uuid4()
        seed = await api.post(CHAT, json=chat_payload(session, "将主驾驶空调调到25度"))
        assert seed.status_code == 200 and seed.json()["success"]
        simulator = app.state.services.simulator
        async with simulator.subscribe() as events:
            before = events.get_nowait().state
            pending = asyncio.create_task(api.post(CHAT, json=chat_payload(session, "再低两度")))
            try:
                async with asyncio.timeout(10):
                    await snapshot_read.wait()
                    update = await api.post(CHAT, json=chat_payload(uuid4(), "将主驾驶空调调到28度"))
                    assert update.status_code == 200 and update.json()["success"]
                    committed = events.get_nowait().state
                    assert (committed.driver_temperature_c, committed.version) == (28, before.version + 1)
                    intervening_write_done.set()
                    response = await pending
            finally:
                if not pending.done():
                    pending.cancel()
                    await asyncio.gather(pending, return_exceptions=True)
            assert response.status_code == 200
            stale = AgentResponse.model_validate(response.json())
            assert stale.status == RequestStatus.FAILED and stale.error.code == "stale_state_version"
            call, = prepared
            assert call.arguments == {"temperature_c": 23} and call.expected_state_version == before.version
            assert stale.tool_result.call_id == call.call_id
            assert stale.tool_result.decision.decision == Decision.DENY
            assert stale.tool_result.decision.state_version == committed.version
            assert stale.tool_result.state is None
            assert VehicleState.model_validate((await api.get(STATE)).json()) == committed
            assert events.empty()
