import pytest

from backend.security.secure_executor import DriveGuard
from backend.simulator.state_store import Simulator
from backend.tools.base import define_tool
from backend.tools.registry import Registry
from contracts.enums import Decision, Permission, ToolDomain
from contracts.schemas import FanLevelArguments, ToolCall


@pytest.mark.anyio
@pytest.mark.parametrize("anyio_backend", ["asyncio"])
async def test_confirmation_is_required_after_permission_and_blocks_handler():
    def confirmed_operation(_state, _arguments):
        pytest.fail("a handler requiring confirmation must not run")

    tool = define_tool(
        "test_confirmed_fan", "Test-only confirmation policy", FanLevelArguments, ToolDomain.CLIMATE,
        confirmed_operation, expected_fields=(("fan_level", "level"),), requires_confirmation=True,
    )
    simulator = Simulator()
    guard = DriveGuard(Registry(extensions=(tool,)), simulator._transaction)
    call = ToolCall(name="test_confirmed_fan", arguments={"level": 5})
    before = await simulator.read()

    without_permission = await guard.execute(call, frozenset({Permission.READ}))
    assert without_permission.error.code == "permission_denied"
    result = await guard.execute(call, frozenset({Permission.CONTROL}))
    assert result.decision.decision == Decision.CONFIRM
    assert result.error.code == "confirmation_unavailable"
    assert not result.success and result.state is None
    assert await simulator.read() == before
