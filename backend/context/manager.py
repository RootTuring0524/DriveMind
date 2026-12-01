from backend.context.reference import TEMPERATURE_TOOLS, TemperatureTarget, resolve_target
from contracts.interfaces import VehicleStateStore
from contracts.schemas import AgentRequest, ContextSnapshot, ToolCall, UIContext


class RequestContext:
    def resolve(self, request: AgentRequest) -> UIContext | None:
        return request.ui_context


def snapshot_context(ui: UIContext | None, remembered: frozenset[TemperatureTarget]) -> ContextSnapshot:
    return ContextSnapshot(temperature_reference=resolve_target(ui, remembered))


async def relative_call(vehicle: VehicleStateStore, target: TemperatureTarget, delta: int) -> ToolCall:
    state = await vehicle.read()
    current = state.driver_temperature_c if target == "driver" else state.passenger_temperature_c
    name = next(name for name, value in TEMPERATURE_TOOLS.items() if value == target)
    return ToolCall(name=name, arguments={"temperature_c": current + delta}, expected_state_version=state.version)
