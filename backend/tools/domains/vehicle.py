from backend.tools.base import define_tool
from contracts.enums import ToolDomain
from contracts.schemas import VehicleState, VehicleStateArguments


def _read(state: VehicleState, _arguments: VehicleStateArguments) -> VehicleState:
    return state


GET_STATE = define_tool(
    "get_vehicle_state", "Read the simulated vehicle state.", VehicleStateArguments, ToolDomain.VEHICLE, _read,
)
