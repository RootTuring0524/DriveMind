import asyncio

import pytest

from backend.security.secure_executor import DriveGuard
from backend.simulator.state_store import Simulator
from backend.tools.registry import Registry
from contracts.enums import Decision, Permission
from contracts.schemas import ToolCall, VehicleState


def climate(value):
    return ToolCall(name="set_driver_temperature", arguments={"temperature_c": value})


@pytest.mark.parametrize(("call", "permissions", "code"), [
    (climate(100), {Permission.CONTROL}, "invalid_arguments"),
    (climate("26"), {Permission.CONTROL}, "invalid_arguments"),
    (climate(26), {Permission.READ}, "permission_denied"),
    (ToolCall(name="unregistered"), {Permission.CONTROL}, "unknown_tool"),
])
def test_rejected_calls_cannot_write(call, permissions, code):
    async def exercise():
        simulator = Simulator()
        guard = DriveGuard(Registry(), simulator._transaction)
        before = await simulator.read()
        result = await guard.execute(call, frozenset(permissions))
        assert not result.success
        assert result.decision.decision == Decision.DENY
        assert result.error.code == code
        assert await simulator.read() == before

    asyncio.run(exercise())


def test_current_state_is_checked_under_transaction_and_reset_requires_test_mode():
    async def exercise():
        with pytest.raises(PermissionError):
            await Simulator().reset_for_test(VehicleState())
        simulator = Simulator(testing=True)
        guard = DriveGuard(Registry(), simulator._transaction)
        await simulator.reset_for_test(VehicleState(speed_kph=12))
        result = await guard.execute(climate(26), frozenset({Permission.CONTROL}))
        assert result.error.code == "vehicle_moving"
        assert result.decision.state_version == 1
        assert (await simulator.read()).driver_temperature_c == 22

    asyncio.run(exercise())


def test_concurrent_mutations_have_distinct_revisions():
    async def exercise():
        simulator = Simulator()
        guard = DriveGuard(Registry(), simulator._transaction)
        permissions = frozenset({Permission.CONTROL})
        results = await asyncio.gather(guard.execute(climate(26), permissions), guard.execute(climate(27), permissions))
        assert [result.state.version for result in results] == [1, 2]
        assert [result.decision.state_version for result in results] == [0, 1]

    asyncio.run(exercise())
