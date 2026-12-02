import asyncio

import pytest

from backend.security.secure_executor import DriveGuard
from backend.simulator.state_store import Simulator
from backend.tools.registry import Registry
from contracts.enums import Decision, Permission
from contracts.schemas import ToolCall

pytestmark = [pytest.mark.anyio, pytest.mark.parametrize("anyio_backend", ["asyncio"])]


async def test_same_expected_version_commits_once_and_does_not_retry():
    simulator = Simulator()
    guard = DriveGuard(Registry(), simulator._transaction)
    before = await simulator.read()
    permissions = frozenset({Permission.CONTROL})
    fan = ToolCall(name="set_fan_level", arguments={"level": 5}, expected_state_version=before.version)
    light = ToolCall(name="set_ambient_light", arguments={"enabled": True}, expected_state_version=before.version)

    async with simulator.subscribe() as queue:
        assert queue.get_nowait().state == before
        async with simulator._lock:
            pending = [asyncio.create_task(guard.execute(call, permissions)) for call in (fan, light)]
            await asyncio.sleep(0)
            assert all(not task.done() for task in pending)
        winner, stale = await asyncio.gather(*pending)
        assert winner.success and winner.state.version == before.version + 1
        assert winner.state.fan_level == 5 and winner.state.ambient_light_on == before.ambient_light_on
        assert stale.decision.decision == Decision.DENY and not stale.success and stale.state is None
        assert stale.decision.state_version == winner.state.version
        assert stale.error.code == "stale_state_version"
        assert await simulator.read() == winner.state == queue.get_nowait().state
        assert queue.empty()


async def test_old_version_is_rejected_without_changing_state():
    simulator = Simulator()
    guard = DriveGuard(Registry(), simulator._transaction)
    permissions = frozenset({Permission.CONTROL})
    result = await guard.execute(ToolCall(name="set_fan_level", arguments={"level": 3}), permissions)
    stale_call = ToolCall(name="set_fan_level", arguments={"level": 4}, expected_state_version=0)
    stale = await guard.execute(stale_call, permissions)
    assert result.success and stale.error.code == "stale_state_version"
    assert not stale.success and await simulator.read() == result.state
