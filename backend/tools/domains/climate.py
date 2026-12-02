from backend.tools.base import define_tool
from backend.tools.executor import propose_update
from contracts.enums import ToolDomain
from contracts.schemas import FanLevelArguments, TemperatureArguments, VehicleState


def _driver_temperature(state: VehicleState, arguments: TemperatureArguments) -> VehicleState:
    return propose_update(state, driver_temperature_c=arguments.temperature_c)


def _passenger_temperature(state: VehicleState, arguments: TemperatureArguments) -> VehicleState:
    return propose_update(state, passenger_temperature_c=arguments.temperature_c)


def _fan_level(state: VehicleState, arguments: FanLevelArguments) -> VehicleState:
    return propose_update(state, fan_level=arguments.level)


SET_DRIVER_TEMPERATURE = define_tool(
    "set_driver_temperature", "Set driver temperature in Celsius.", TemperatureArguments,
    ToolDomain.CLIMATE, _driver_temperature, expected_fields=(("driver_temperature_c", "temperature_c"),),
)
SET_PASSENGER_TEMPERATURE = define_tool(
    "set_passenger_temperature", "Set passenger temperature in Celsius.", TemperatureArguments,
    ToolDomain.CLIMATE, _passenger_temperature, expected_fields=(("passenger_temperature_c", "temperature_c"),),
)
SET_FAN_LEVEL = define_tool(
    "set_fan_level", "Set the simulated fan level.", FanLevelArguments,
    ToolDomain.CLIMATE, _fan_level, expected_fields=(("fan_level", "level"),),
)
