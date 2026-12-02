import pytest

from backend.security.secure_executor import DriveGuard
from backend.simulator.state_store import Simulator
from backend.tools.registry import Registry
from contracts.enums import Permission
from contracts.schemas import ToolCall

pytestmark = [pytest.mark.anyio, pytest.mark.parametrize("anyio_backend", ["asyncio"])]


async def test_slow_subscriber_receives_latest_full_snapshot_and_reconnect_reads_authoritative_state():
    simulator = Simulator()
    guard = DriveGuard(Registry(), simulator._transaction)
    control = frozenset({Permission.CONTROL})
    async with simulator.subscribe() as slow:
        assert slow.maxsize == 1
        for name, arguments in (
            ("set_passenger_temperature", {"temperature_c": 26}),
            ("set_media_volume", {"volume": 72}),
        ):
            result = await guard.execute(ToolCall(name=name, arguments=arguments), control)
            assert result.success
        assert slow.qsize() == 1
        state = slow.get_nowait().state
        assert state == await simulator.read() == result.state
        assert (state.version, state.passenger_temperature_c, state.media_volume) == (2, 26, 72)

    async with simulator.subscribe() as reconnected:
        assert reconnected.get_nowait().state == state
        assert reconnected.empty()
