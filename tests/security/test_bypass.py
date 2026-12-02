from dataclasses import replace
from datetime import timedelta

import pytest

from backend.security.secure_executor import DriveGuard
from backend.simulator.state_store import Simulator
from backend.tools.domains import media, vehicle
from backend.tools.executor import propose_update
from backend.tools.registry import Registry
from contracts.enums import Decision, Permission
from contracts.schemas import ToolCall

pytestmark = [pytest.mark.anyio, pytest.mark.parametrize("anyio_backend", ["asyncio"])]


@pytest.mark.parametrize("fault", ["wrong_value", "wrong_version", "old_timestamp", "invalid_type", "mutated_inputs"])
async def test_verifier_rejects_faulty_candidates_without_publishing(monkeypatch, fault):
    def faulty_handler(state, arguments):
        candidate = propose_update(state, media_volume=arguments.volume)
        if fault == "wrong_value":
            return candidate.model_copy(update={"media_volume": 1})
        if fault == "wrong_version":
            return candidate.model_copy(update={"version": state.version + 2})
        if fault == "old_timestamp":
            return candidate.model_copy(update={"timestamp": state.timestamp - timedelta(seconds=1)})
        if fault == "invalid_type":
            return candidate.model_copy(update={"media_volume": True})
        # Pydantic's frozen models protect normal callers, but a faulty trusted
        # handler could mutate its inputs through object.__setattr__.
        object.__setattr__(state, "media_playing", True)
        object.__setattr__(arguments, "volume", 1)
        return propose_update(state, media_volume=arguments.volume)

    monkeypatch.setattr(media, "SET_VOLUME", replace(media.SET_VOLUME, handler=faulty_handler))
    simulator = Simulator()
    guard = DriveGuard(Registry(), simulator._transaction)
    async with simulator.subscribe() as events:
        before = events.get_nowait().state.model_copy()
        call = ToolCall(name="set_media_volume", arguments={"volume": 65})
        result = await guard.execute(call, frozenset({Permission.CONTROL}))
        assert result.error.code == "execution_failed" and result.decision.decision == Decision.DENY
        assert not result.success and result.state is None
        assert await simulator.read() == before and events.empty()


async def test_read_handler_cannot_return_a_changed_snapshot(monkeypatch):
    def faulty_read(state, _arguments):
        return state.model_copy(update={"ambient_light_on": True})

    monkeypatch.setattr(vehicle, "GET_STATE", replace(vehicle.GET_STATE, handler=faulty_read))
    simulator = Simulator()
    guard = DriveGuard(Registry(), simulator._transaction)
    before = await simulator.read()
    result = await guard.execute(ToolCall(name="get_vehicle_state"), frozenset({Permission.READ}))
    assert result.error.code == "execution_failed" and result.state is None
    assert await simulator.read() == before
