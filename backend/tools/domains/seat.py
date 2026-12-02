from backend.tools.base import define_tool
from backend.tools.executor import propose_update
from contracts.enums import ToolDomain
from contracts.schemas import SeatHeatingArguments, VehicleState


def _driver_heating(state: VehicleState, arguments: SeatHeatingArguments) -> VehicleState:
    return propose_update(state, driver_seat_heating_level=arguments.level)


SET_DRIVER_HEATING = define_tool(
    "set_driver_seat_heating", "Set simulated driver seat heating.", SeatHeatingArguments,
    ToolDomain.SEAT, _driver_heating, expected_fields=(("driver_seat_heating_level", "level"),),
)
