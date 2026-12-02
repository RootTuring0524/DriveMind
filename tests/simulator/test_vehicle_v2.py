from uuid import uuid4

import pytest
from pydantic import ValidationError

from backend.security.secure_executor import DriveGuard
from backend.services.errors import ServiceError
from backend.simulator.state_store import Simulator
from backend.tools.registry import Registry
from backend.tools.vehicle_v2 import VEHICLE_TOOL_IDS, propose_vehicle_state, vehicle_result, verify_vehicle_state
from contracts.enums import Permission
from contracts.schemas import ToolCall as LegacyCall
from contracts.v2.core import ErrorCode
from contracts.v2.events import VehicleSubscribe
from contracts.v2.tools import CATALOG, PROPOSED_CALL_MODELS
from contracts.v2.vehicle import VehicleCursor, VehicleInitialState

pytestmark = [pytest.mark.anyio, pytest.mark.parametrize("anyio_backend", ["asyncio"])]


def proposal(name, arguments):
    return PROPOSED_CALL_MODELS[name](call_id=uuid4(), name=name, arguments=arguments)


async def test_v2_starts_with_full_snapshot_and_catalog_excludes_future_window():
    simulator = Simulator()
    snapshot = await simulator.snapshot()
    legacy = await simulator.read()
    assert snapshot.version == legacy.version == 0
    assert snapshot.media_volume == legacy.media_volume
    assert (snapshot.air_conditioning_on, snapshot.dehumidification_on, snapshot.defog_on) == (False, False, False)
    assert snapshot.window_open_percent is None
    assert snapshot.stream_id != (await Simulator().snapshot()).stream_id
    assert {name for name in VEHICLE_TOOL_IDS if CATALOG[name].domain == "D01"} == {
        "get_vehicle_state", "set_driver_temperature", "set_passenger_temperature", "set_media_playback",
        "set_fan_level", "set_driver_seat_heating", "set_ambient_light", "set_media_volume",
        "set_air_conditioning", "set_dehumidification", "set_defog",
    }


@pytest.mark.parametrize(("name", "arguments", "field", "expected"), [
    ("set_driver_temperature", {"temperature_c": 25}, "driver_temperature_c", 25),
    ("set_passenger_temperature", {"delta_c": -2}, "passenger_temperature_c", 20),
    ("set_media_playback", {"playing": True}, "media_playing", True),
    ("set_fan_level", {"level": 4}, "fan_level", 4),
    ("set_driver_seat_heating", {"level": 3}, "driver_seat_heating_level", 3),
    ("set_ambient_light", {"enabled": True}, "ambient_light_on", True),
    ("set_media_volume", {"volume": 70}, "media_volume", 70),
    ("set_air_conditioning", {"enabled": True}, "air_conditioning_on", True),
    ("set_dehumidification", {"enabled": True}, "dehumidification_on", True),
    ("set_defog", {"enabled": True}, "defog_on", True),
])
async def test_v2_candidates_describe_one_effect_and_reject_unrelated_change(name, arguments, field, expected):
    simulator = Simulator()
    before = await simulator.snapshot()
    operation = proposal(name, arguments)
    after = propose_vehicle_state(operation, before)
    assert after.stream_id == before.stream_id
    assert after.version == before.version + 1 and after.timestamp >= before.timestamp
    assert getattr(after, field) == expected
    assert verify_vehicle_state(operation, before, after)
    assert not verify_vehicle_state(operation, before, after.model_copy(update={"battery_percent": 84}))
    assert vehicle_result(after).provenance.observed_at == after.timestamp


async def test_read_only_projection_and_relative_range_are_checked():
    before = await Simulator().snapshot()
    read = proposal("get_vehicle_state", {})
    after = propose_vehicle_state(read, before)
    assert verify_vehicle_state(read, before, after)
    assert not verify_vehicle_state(read, before, after.model_copy(update={"fan_level": 3}))
    with pytest.raises(ValidationError):
        propose_vehicle_state(proposal("set_driver_temperature", {"delta_c": -14}), before)


async def test_v1_and_v2_share_state_events_and_committed_operation_history():
    simulator = Simulator()
    legacy_guard = DriveGuard(Registry(), simulator._transaction)
    before = await simulator.snapshot()
    first = proposal("set_defog", {"enabled": True})
    second = LegacyCall(name="set_driver_temperature", arguments={"temperature_c": 26})
    third = proposal("set_passenger_temperature", {"delta_c": +2})

    async with simulator.subscribe() as legacy_events, simulator.subscribe_v2() as events:
        assert legacy_events.get_nowait().state.version == 0
        original = events.get_nowait()
        assert original.reason == "initial" and original.state == before
        await simulator._transaction_v2(
            lambda state: propose_vehicle_state(first, state), call_id=first.call_id, tool_id=first.name,
        )
        legacy_result = await legacy_guard.execute(second, frozenset({Permission.CONTROL}))
        assert legacy_result.success
        await simulator._transaction_v2(
            lambda state: propose_vehicle_state(third, state), call_id=third.call_id, tool_id=third.name,
        )
        assert legacy_events.maxsize == events.maxsize == 1
        old_event = legacy_events.get_nowait()
        new_event = events.get_nowait()
        assert new_event.reason == "update"
        assert old_event.state.version == new_event.state.version == 3
        assert new_event.state.defog_on and new_event.state.driver_temperature_c == 26
        assert old_event.state.passenger_temperature_c == new_event.state.passenger_temperature_c == 24
        assert new_event.state == await simulator.snapshot()

    page = await simulator.history(before.cursor, limit=2)
    assert page.state == new_event.state
    assert [operation.call_id for operation in page.operations] == [first.call_id, second.call_id]
    assert page.operations[0].before == before
    assert page.operations[0].after == page.operations[1].before
    assert page.operations[1].after.driver_temperature_c == legacy_result.state.driver_temperature_c
    following = await simulator.history(page.next_after, limit=2)
    assert [operation.call_id for operation in following.operations] == [third.call_id]
    assert following.operations[0].after == new_event.state and following.next_after is None
    latest = await simulator.history(new_event.state.cursor, limit=2)
    assert latest.operations == () and latest.next_after is None

    reconnect = VehicleSubscribe(type="vehicle_subscribe", after=before.cursor)
    async with simulator.subscribe_v2(reconnect) as events:
        event = events.get_nowait()
        assert event.reason == "reconnect" and event.state == new_event.state


async def test_reset_allocates_server_stream_identity_and_keeps_legacy_version_monotonic():
    simulator = Simulator(testing=True)
    before = await simulator.snapshot()
    initial = VehicleInitialState.model_validate({
        **before.model_dump(exclude={"stream_id", "timestamp", "version"}),
        "dehumidification_on": True,
    })
    with pytest.raises(ServiceError) as failure:
        await Simulator().reset_v2_for_test(initial)
    assert failure.value.code == ErrorCode.PERMISSION_DENIED
    with pytest.raises(ServiceError) as failure:
        await simulator.reset_v2_for_test(before)
    assert failure.value.code == ErrorCode.INVALID_ARGUMENTS

    async with simulator.subscribe_v2() as events:
        events.get_nowait()
        reset = await simulator.reset_v2_for_test(initial)
        assert reset.stream_id != before.stream_id and reset.version == 0
        assert reset.dehumidification_on
        assert reset.timestamp >= before.timestamp
        assert (await simulator.read()).version == 1
        assert events.get_nowait().reason == "reconnect"
    with pytest.raises(ServiceError) as failure:
        await simulator.history(before.cursor, limit=2)
    assert failure.value.code == ErrorCode.VEHICLE_STREAM_CHANGED
    guard = DriveGuard(Registry(), simulator._transaction)
    change = LegacyCall(name="set_media_volume", arguments={"volume": 60}, expected_state_version=1)
    result = await guard.execute(change, frozenset({Permission.CONTROL}))
    assert result.success and result.state.version == 2
    current = await simulator.snapshot()
    assert current.stream_id == reset.stream_id and current.version == 1
    assert current.dehumidification_on and current.media_volume == 60


async def test_history_rejects_expired_cursor_future_version_and_invalid_page_size(monkeypatch):
    monkeypatch.setattr("backend.simulator.state_store.HISTORY_CAPACITY", 2)
    simulator = Simulator()
    before = await simulator.snapshot()
    for level in range(3):
        call = proposal("set_fan_level", {"level": level})
        await simulator._transaction_v2(
            lambda state: propose_vehicle_state(call, state), call_id=call.call_id, tool_id=call.name,
        )
    with pytest.raises(ServiceError) as failure:
        await simulator.history(before.cursor, limit=1)
    assert failure.value.code == ErrorCode.HISTORY_CURSOR_EXPIRED
    retained = await simulator.history(VehicleCursor(stream_id=before.stream_id, version=1), limit=1)
    assert len(retained.operations) == 1 and retained.next_after.version == 2
    for cursor, limit in ((before.cursor, True), (before.cursor, 101), (before.cursor.model_copy(update={"version": 4}), 2)):
        with pytest.raises(ServiceError) as failure:
            await simulator.history(cursor, limit=limit)
        assert failure.value.code == ErrorCode.INVALID_ARGUMENTS


async def test_precommit_failure_and_duplicate_calls_leave_no_extra_revision_or_event():
    simulator = Simulator()
    before = await simulator.snapshot()
    call = proposal("set_defog", {"enabled": True})

    def candidate(state):
        return propose_vehicle_state(call, state)

    async with simulator.subscribe_v2() as events:
        events.get_nowait()
        with pytest.raises(ServiceError) as failure:
            await simulator._transaction_v2(lambda state: state, call_id=call.call_id, tool_id=call.name)
        assert failure.value.code == ErrorCode.TOOL_FAILURE
        assert await simulator.snapshot() == before and events.empty()

        await simulator._transaction_v2(candidate, call_id=call.call_id, tool_id=call.name)
        assert events.get_nowait().state.version == 1
        with pytest.raises(ServiceError) as failure:
            await simulator._transaction_v2(candidate, call_id=call.call_id, tool_id=call.name)
        assert failure.value.code == ErrorCode.TOOL_FAILURE
        assert events.empty()
    history = await simulator.history(before.cursor, limit=10)
    assert len(history.operations) == 1 and history.state.version == 1


async def test_post_commit_notification_failure_preserves_authoritative_state_without_retry(monkeypatch):
    simulator = Simulator()
    before = await simulator.snapshot()
    call = proposal("set_air_conditioning", {"enabled": True})

    def publication_failed(_legacy_state):
        raise RuntimeError("internals must never reach the tool client")

    monkeypatch.setattr(simulator, "_publish", publication_failed)
    with pytest.raises(ServiceError) as failure:
        await simulator._transaction_v2(
            lambda state: propose_vehicle_state(call, state), call_id=call.call_id, tool_id=call.name,
        )
    assert failure.value.code == ErrorCode.WRITE_OUTCOME_UNKNOWN
    current = await simulator.snapshot()
    assert current.air_conditioning_on and current.version == 1
    assert "internals" not in str(failure.value)
    history = await simulator.history(before.cursor, limit=10)
    assert len(history.operations) == 1 and history.operations[0].after == current
