"""HTTP/WS boundary regressions using the merged A+B smoke harness and real B services."""

import runpy
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from time import monotonic
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from starlette.websockets import WebSocketDisconnect

from backend.main import create_app
from backend.providers.config import ModelConfig
from backend.security.secure_executor_v2 import DriveGuardV2
from backend.services.errors import ServiceError
from backend.simulator.state_store import HISTORY_CAPACITY
from contracts.schemas import utc_now
from contracts.v2.core import ErrorCode
from contracts.v2.music import MusicPlayerReceipt
from contracts.v2.events import VehicleSubscribe
from contracts.v2.tools import AuthorizedCall, Permission
from contracts.v2.vehicle import VehicleInitialState

SMOKE = runpy.run_path(str(Path(__file__).resolve().parents[2] / "reports/tests/B/step02/ab-smoke.py"))
Harness = SMOKE["Harness"]
plan = SMOKE["plan"]
receipt = SMOKE["receipt"]
media_event = SMOKE["media_event"]


def test_history_eviction_returns_structured_conflict_and_preserves_retained_page():
    app = Harness()
    with app.client(raise_server_exceptions=False) as web:
        before = web.get("/api/v2/vehicle/state").json()

        async def fill_history():
            guard = DriveGuardV2(app.vehicle, app.registry, profile=app.profile, session_id=uuid4())
            for _ in range(HISTORY_CAPACITY + 1):
                proposal = plan(("set_defog", {"enabled": True})).steps[0].call
                outcome = await guard.execute(AuthorizedCall(
                    proposal=proposal, permissions=frozenset({Permission.VEHICLE_CONTROL}),
                    expected_vehicle=(await app.vehicle.snapshot()).cursor,
                ), app.profile)
                assert outcome.status == "succeeded"

        web.portal.call(fill_history)
        params = {"stream_id": before["stream_id"], "after_version": before["version"], "limit": 1}
        expired = web.get("/api/v2/vehicle/history", params=params)
        assert expired.status_code == 409, expired.text
        assert expired.json()["code"] == "history_cursor_expired"
        held = web.get("/api/v2/vehicle/history", params={**params, "after_version": 1})
        assert held.status_code == 200
        assert held.json()["operations"][0]["after"]["version"] == 2


@pytest.mark.parametrize("timing", ["before-snapshot", "before-history"])
def test_history_conflict_when_real_simulator_switches_stream(timing):
    app = Harness()
    app.host = create_app(ModelConfig(), testing=True, v2=app.config, v2_ports=app.ports)
    with app.client(raise_server_exceptions=False) as web:
        before = web.portal.call(app.vehicle.snapshot)
        initial = VehicleInitialState.model_validate(before.model_dump(include=set(VehicleInitialState.model_fields)))

        def expired_stream():
            return web.get("/api/v2/vehicle/history", params={"stream_id": str(before.stream_id), "after_version": 0})

        if timing == "before-snapshot":
            replacement = web.portal.call(app.vehicle.reset_v2_for_test, initial)
            response = expired_stream()
        else:
            real_history = app.vehicle.history

            async def switch_then_query(after, limit):
                assert after == before.cursor
                await app.vehicle.reset_v2_for_test(initial)
                return await real_history(after, limit)

            with patch.object(app.vehicle, "history", switch_then_query):
                response = expired_stream()
            replacement = web.portal.call(app.vehicle.snapshot)
        assert replacement.stream_id != before.stream_id and replacement.version == 0
        assert response.status_code == 409, response.text
        assert response.json()["code"] == "vehicle_stream_changed"


@pytest.mark.parametrize("failure", [RuntimeError("synthetic internal error"), ServiceError(ErrorCode.TOOL_FAILURE)])
def test_history_does_not_translate_unexpected_failures(failure):
    app = Harness()
    with app.client(raise_server_exceptions=False) as web:
        before = web.portal.call(app.vehicle.snapshot)

        async def fail(_after, _limit):
            raise failure

        with patch.object(app.vehicle, "history", fail):
            response = web.get("/api/v2/vehicle/history", params={"stream_id": str(before.stream_id), "after_version": 0})
        assert response.status_code == 500
        assert "history_cursor_expired" not in response.text and "vehicle_stream_changed" not in response.text


def dispatch(web, session, command):
    response = web.post("/api/v2/music/control", json={
        "request_id": str(uuid4()), "session_id": str(session), "command": command,
    })
    assert response.status_code == 202, response.text
    pending = response.json()
    assert pending["status"] == "pending"
    return pending


def connect(web, session):
    return web.websocket_connect(f"ws://127.0.0.1/ws/v2/events?session_id={session}")


def subscribe(app, socket, session, player):
    app.bound.clear()
    socket.send_json({"type": "music_subscribe", "session_id": str(session), "player_id": str(player)})
    assert app.bound.wait(2)


def test_music_error_receipt_broadcasts_b_normalized_state_and_keeps_socket_open():
    app = Harness()
    session, player = uuid4(), uuid4()
    raw_detail = "synthetic untrusted provider detail"
    with app.client() as web, connect(web, session) as socket:
        subscribe(app, socket, session, player)
        selected = dispatch(web, session, {"action": "select", "track_id": "song_demo"})
        original = receipt(selected, "error", 0, error={"code": "provider_error", "message": raw_detail})
        socket.send_json(original)
        event = media_event(socket)
        state_response = web.get("/api/v2/music/state", params={"session_id": str(session)})
        assert state_response.status_code == 200
        state = state_response.json()
        assert event["status"] == "error" and event["revision"] == 1
        assert event["last_receipt"] == state["last_receipt"]
        assert event["last_receipt"]["error"]["code"] == "playback_error"
        assert raw_detail not in str(event) and raw_detail not in str(state)
        assert MusicPlayerReceipt.model_validate(event["last_receipt"]).model_dump(exclude={"error"}) == (
            MusicPlayerReceipt.model_validate(original).model_dump(exclude={"error"})
        )

        followup = dispatch(web, session, {"action": "select", "track_id": "song_demo"})
        socket.send_json(receipt(followup, "loaded", 0))
        assert media_event(socket)["revision"] == 2


@pytest.mark.parametrize("problem", ["session", "player", "command", "playback", "track", "expired", "replay"])
def test_invalid_receipts_never_advance_b_state(problem):
    app = Harness()
    session, player = uuid4(), uuid4()
    with app.client() as web:
        with connect(web, session) as socket:
            subscribe(app, socket, session, player)
            pending = dispatch(web, session, {"action": "select", "track_id": "song_demo"})
            invalid = receipt(pending, "loaded", 0)
            if problem == "session":
                invalid["session_id"] = str(uuid4())
            elif problem == "player":
                invalid["target"]["player_id"] = str(uuid4())
            elif problem == "command":
                invalid["command_id"] = str(uuid4())
            elif problem == "playback":
                invalid["target"]["playback_id"] = str(uuid4())
            elif problem == "track":
                invalid["target"]["track_id"] = "unknown_track"
            elif problem == "expired":
                invalid["timestamp"] = (utc_now() - timedelta(minutes=3)).isoformat()
            else:
                socket.send_json(invalid)
                assert media_event(socket)["revision"] == 1
            socket.send_json(invalid)
            with pytest.raises(WebSocketDisconnect) as rejected:
                media_event(socket)
            assert rejected.value.code == 1008
        state = web.get("/api/v2/music/state", params={"session_id": str(session)}).json()
        assert state["revision"] == int(problem == "replay")
        assert state["status"] == ("ready" if problem == "replay" else "idle")


@pytest.mark.parametrize("tries_to_bind", [False, True])
def test_a_second_socket_cannot_acknowledge_another_sockets_bound_player(tries_to_bind):
    app = Harness()
    session, player = uuid4(), uuid4()
    with app.client() as web, connect(web, session) as owner:
        subscribe(app, owner, session, player)
        pending = dispatch(web, session, {"action": "select", "track_id": "song_demo"})
        message = receipt(pending, "loaded", 0)
        with connect(web, session) as intruder:
            if tries_to_bind:
                intruder.send_json({"type": "music_subscribe", "session_id": str(session), "player_id": str(player)})
            else:
                intruder.send_json(message)
            with pytest.raises(WebSocketDisconnect) as rejected:
                media_event(intruder)
            assert rejected.value.code == 1008
        assert web.get("/api/v2/music/state", params={"session_id": str(session)}).json()["revision"] == 0
        owner.send_json(message)
        assert media_event(owner)["revision"] == 1


def test_player_disconnect_revokes_pending_dispatch_and_releases_b_binding():
    app = Harness()
    session = uuid4()
    with app.client() as web:
        with connect(web, session) as first:
            subscribe(app, first, session, uuid4())
            issued = dispatch(web, session, {"action": "select", "track_id": "song_demo"})
            asset = "/api/v2/music/assets/" + issued["track"]["asset"]["asset_id"]
            assert web.get(asset, params={"session_id": str(session)}).status_code == 200
        assert web.get(asset, params={"session_id": str(session)}).status_code == 404

        next_player = uuid4()
        with connect(web, session) as second:
            subscribe(app, second, session, next_player)
            rebound = dispatch(web, session, {"action": "select", "track_id": "song_demo"})
            assert rebound["target"]["player_id"] == str(next_player)
            assert rebound["command_id"] != issued["command_id"]
            second.send_json(receipt(rebound, "loaded", 0))
            assert media_event(second)["revision"] == 1



def test_history_does_not_read_the_simulator_for_an_unauthorized_peer():
    async def authorize(_connection, _scope):
        return None

    app = Harness(authorize=authorize)
    with app.client() as web:
        with patch.object(app.vehicle, "snapshot", new_callable=AsyncMock) as snapshot:
            response = web.get("/api/v2/vehicle/history", params={"stream_id": str(uuid4()), "after_version": 0})
        assert response.status_code == 403 and response.json()["code"] == "permission_denied"
        snapshot.assert_not_awaited()


@pytest.mark.parametrize("reason", ["sequence", "command-expired"])
def test_b_rejects_non_advancing_sequence_or_expired_command(reason):
    app = Harness()
    session, player = uuid4(), uuid4()
    with app.client() as web:
        with connect(web, session) as socket:
            subscribe(app, socket, session, player)
            selection = dispatch(web, session, {"action": "select", "track_id": "song_demo"})
            socket.send_json(receipt(selection, "loaded", 1))
            assert media_event(socket)["revision"] == 1
            playing = dispatch(web, session, {"action": "play"})
            if reason == "sequence":
                socket.send_json(receipt(playing, "started", 1))
                with pytest.raises(WebSocketDisconnect) as rejected:
                    media_event(socket)
            else:
                with patch("backend.services.music.monotonic", return_value=monotonic() + 121):
                    socket.send_json(receipt(playing, "started", 2))
                    with pytest.raises(WebSocketDisconnect) as rejected:
                        media_event(socket)
            assert rejected.value.code == 1008
        state = web.get("/api/v2/music/state", params={"session_id": str(session)}).json()
        assert state["revision"] == 1 and state["status"] == "ready"


@pytest.mark.parametrize("field", ["command_id", "sequence", "position_ms"])
def test_a_verifies_non_error_fields_of_b_acknowledgement(field):
    app = Harness()
    session, player = uuid4(), uuid4()
    with app.client() as web, connect(web, session) as socket:
        subscribe(app, socket, session, player)
        pending = dispatch(web, session, {"action": "select", "track_id": "song_demo"})
        acknowledge = app.music.record_receipt

        async def modified_acknowledgement(message):
            state = await acknowledge(message)
            changed = {"command_id": uuid4(), "sequence": 23, "position_ms": 321}[field]
            return state.model_copy(update={"last_receipt": state.last_receipt.model_copy(update={field: changed})})

        with patch.object(app.music, "record_receipt", modified_acknowledgement):
            socket.send_json(receipt(pending, "error", 0, error={"code": "provider_error", "message": "synthetic detail"}))
            with pytest.raises(WebSocketDisconnect) as rejected:
                media_event(socket)
        assert rejected.value.code == 1008


def test_direct_b_player_port_binds_and_releases_on_socket_close():
    app = Harness()

    @asynccontextmanager
    async def ports(legacy, profile):
        async with app.ports(legacy, profile) as wiring:
            yield replace(wiring, bind_player=None)

    app.host = create_app(ModelConfig(), v2=app.config, v2_ports=ports)
    session, player = uuid4(), uuid4()
    with app.client() as web:
        with connect(web, session) as socket:
            vehicle = web.portal.call(app.vehicle.snapshot)
            socket.send_json({"type": "music_subscribe", "session_id": str(session), "player_id": str(player)})
            socket.send_json(VehicleSubscribe(type="vehicle_subscribe", after=vehicle.cursor).model_dump(mode="json"))
            for _ in range(5):
                if socket.receive_json().get("reason") == "reconnect":
                    break
            else:
                pytest.fail("Server did not process the message following player binding")
            pending = dispatch(web, session, {"action": "select", "track_id": "song_demo"})
            assert pending["target"]["player_id"] == str(player)

        asset = "/api/v2/music/assets/" + pending["track"]["asset"]["asset_id"]
        assert web.get(asset, params={"session_id": str(session)}).status_code == 404
