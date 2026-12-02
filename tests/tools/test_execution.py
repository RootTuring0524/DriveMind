from dataclasses import replace
from datetime import datetime, timedelta, timezone

import pytest

from backend.security.secure_executor import DriveGuard
from backend.simulator.state_store import Simulator
from backend.tools.base import define_tool
from backend.tools.executor import propose_update
from backend.tools.registry import Registry
from contracts.enums import Decision, Permission, ToolDomain
from contracts.schemas import MediaVolumeArguments, ToolCall

pytestmark = [pytest.mark.anyio, pytest.mark.parametrize("anyio_backend", ["asyncio"])]
CONTROL = frozenset({Permission.CONTROL})
READ = frozenset({Permission.READ})


@pytest.mark.parametrize(("name", "argument", "value", "field"), [
    ("set_passenger_temperature", "temperature_c", 16, "passenger_temperature_c"),
    ("set_passenger_temperature", "temperature_c", 30, "passenger_temperature_c"),
    ("set_fan_level", "level", 5, "fan_level"),
    ("set_driver_seat_heating", "level", 3, "driver_seat_heating_level"),
    ("set_ambient_light", "enabled", True, "ambient_light_on"),
    ("set_media_volume", "volume", 100, "media_volume"),
])
async def test_each_new_tool_changes_only_its_field_and_transaction_metadata(name, argument, value, field):
    simulator = Simulator()
    guard = DriveGuard(Registry(), simulator._transaction)
    before = await simulator.read()
    call = ToolCall(name=name, arguments={argument: value})
    result = await guard.execute(call, CONTROL)
    assert result.success and result.call_id == call.call_id
    assert result.decision.decision == Decision.ALLOW
    assert result.decision.state_version == before.version
    assert result.state == await simulator.read()
    assert result.state.version == before.version + 1
    assert result.state.timestamp >= before.timestamp
    assert result.state.timestamp.utcoffset() == timedelta(0)
    metadata = {"version", "timestamp"}
    assert result.state.model_dump(exclude=metadata) == before.model_dump(exclude=metadata) | {field: value}


async def test_same_value_still_writes_and_clock_rollback_preserves_utc_timestamp(monkeypatch):
    simulator = Simulator()
    guard = DriveGuard(Registry(), simulator._transaction)
    before = await simulator.read()
    monkeypatch.setattr("backend.simulator.vehicle.utc_now", lambda: datetime(2000, 1, 1, tzinfo=timezone.utc))
    result = await guard.execute(ToolCall(name="set_media_volume", arguments={"volume": before.media_volume}), CONTROL)
    assert result.success
    assert result.state == await simulator.read()
    assert result.state.version == before.version + 1
    assert result.state.timestamp == before.timestamp


async def test_query_requires_read_permission_and_does_not_publish_a_write():
    simulator = Simulator()
    guard = DriveGuard(Registry(), simulator._transaction)
    call = ToolCall(name="get_vehicle_state")
    async with simulator.subscribe() as queue:
        snapshot = queue.get_nowait().state
        rejected = await guard.execute(call, CONTROL)
        assert rejected.error.code == "permission_denied"
        result = await guard.execute(call, READ)
        assert result.success and result.state == snapshot == await simulator.read()
        assert queue.empty()


async def test_trusted_extension_executes_through_same_dispatch_and_verifier():
    def play_at_volume(state, arguments):
        return propose_update(state, media_volume=arguments.volume, media_playing=True)

    definition = define_tool(
        "test_volume_alias", "Test-only media volume handler", MediaVolumeArguments, ToolDomain.MEDIA, play_at_volume,
        expected_fields=(("media_volume", "volume"),),
    )
    simulator = Simulator()
    call = ToolCall(name="test_volume_alias", arguments={"volume": 90})
    before = await simulator.read()
    default_guard = DriveGuard(Registry(), simulator._transaction)
    assert (await default_guard.execute(call, CONTROL)).error.code == "unknown_tool"

    guard = DriveGuard(Registry(extensions=(definition,)), simulator._transaction)
    # The registered rule rejects the unlisted playback change even when the requested volume is correct.
    assert (await guard.execute(call, CONTROL)).error.code == "execution_failed"
    assert await simulator.read() == before

    def set_volume(state, arguments):
        return propose_update(state, media_volume=arguments.volume)


    guard = DriveGuard(Registry(extensions=(replace(definition, handler=set_volume),)), simulator._transaction)
    result = await guard.execute(call, CONTROL)
    assert result.success and result.state == await simulator.read()
    assert result.state.media_volume == 90 and result.state.version == before.version + 1
    assert result.state.media_playing == before.media_playing
