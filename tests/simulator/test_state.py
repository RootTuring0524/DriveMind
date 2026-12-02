from pathlib import Path

import pytest

from backend.security.secure_executor import DriveGuard
from backend.simulator.state_store import Simulator
from backend.tools.registry import Registry
from contracts.enums import Decision, Gear, Permission
from contracts.schemas import ToolCall, VehicleState

pytestmark = [pytest.mark.anyio, pytest.mark.parametrize("anyio_backend", ["asyncio"])]
MOCK_DATA = Path(__file__).resolve().parents[2] / "mock_data"


@pytest.mark.parametrize(("filename", "gear", "speed", "battery"), [
    ("vehicle_defaults.json", Gear.PARK, 0.0, 85),
    ("scenarios/parked.json", Gear.PARK, 0.0, 85),
    ("scenarios/driving.json", Gear.DRIVE, 42.0, 85),
    ("scenarios/fault_state.json", Gear.PARK, 0.0, 3),
])
async def test_synthetic_scenarios_validate_strictly_and_load_only_in_test_simulator(filename, gear, speed, battery):
    scenario = VehicleState.model_validate_json((MOCK_DATA / filename).read_bytes(), strict=True)
    assert (scenario.gear, scenario.speed_kph, scenario.battery_percent) == (gear, speed, battery)
    assert set(scenario.model_fields_set) == VehicleState.model_fields.keys()
    runtime = Simulator()
    before = await runtime.read()
    assert before.model_dump(exclude={"timestamp"}) == VehicleState().model_dump(exclude={"timestamp"})
    with pytest.raises(PermissionError):
        await runtime.reset_for_test(scenario)
    assert await runtime.read() == before

    simulator = Simulator(testing=True)
    async with simulator.subscribe() as queue:
        original = queue.get_nowait().state
        await simulator.reset_for_test(scenario)
        reset = await simulator.read()
        assert reset.model_dump(exclude={"version", "timestamp"}) == scenario.model_dump(exclude={"version", "timestamp"})
        assert reset.version == original.version + 1 and reset.timestamp >= original.timestamp
        assert queue.get_nowait().state == reset

    guard = DriveGuard(Registry(), simulator._transaction)
    result = await guard.execute(ToolCall(name="set_media_volume", arguments={"volume": 65}), frozenset(Permission))
    if speed > 0:
        assert result.decision.decision == Decision.DENY and result.error.code == "vehicle_moving"
        assert await simulator.read() == reset
    else:
        assert result.success and result.state.media_volume == 65
