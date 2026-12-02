import pytest

from backend.security.secure_executor import DriveGuard
from backend.simulator.state_store import Simulator
from backend.tools.registry import Registry
from contracts.enums import Decision, Permission
from contracts.schemas import ToolCall

pytestmark = [pytest.mark.anyio, pytest.mark.parametrize("anyio_backend", ["asyncio"])]


@pytest.mark.parametrize(("name", "arguments"), [
    ("set_passenger_temperature", {"temperature_c": 15}),
    ("set_passenger_temperature", {"temperature_c": 31}),
    ("set_passenger_temperature", {"temperature_c": True}),
    ("set_fan_level", {"level": 6}),
    ("set_fan_level", {"level": 2.0}),
    ("set_fan_level", {"level": True}),
    ("set_driver_seat_heating", {"level": -1}),
    ("set_driver_seat_heating", {"level": 4}),
    ("set_driver_seat_heating", {"level": "3"}),
    ("set_ambient_light", {"enabled": 1}),
    ("set_ambient_light", {"enabled": "true"}),
    ("set_media_volume", {"volume": 101}),
    ("set_media_volume", {"volume": "30"}),
    ("set_media_volume", {"volume": 30, "permission": "vehicle:control"}),
    ("set_media_playback", {"playing": 1}),
    ("get_vehicle_state", {"unrecognized": None}),
])
async def test_strict_validation_fails_before_handler_or_publish(name, arguments):
    simulator = Simulator()
    guard = DriveGuard(Registry(), simulator._transaction)
    async with simulator.subscribe() as events:
        before = events.get_nowait().state
        result = await guard.execute(ToolCall(name=name, arguments=arguments), frozenset(Permission))
        assert not result.success and result.state is None
        assert result.decision.decision == Decision.DENY
        assert result.error.code == "invalid_arguments"
        assert await simulator.read() == before
        assert events.empty()
