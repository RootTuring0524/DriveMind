from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, StrictBool

from contracts.enums import Permission
from contracts.schemas import Temperature, ToolSpec


class EmptyArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ClimateArguments(EmptyArguments):
    temperature_c: Temperature


class MediaArguments(EmptyArguments):
    playing: StrictBool


@dataclass(frozen=True)
class RegisteredTool:
    spec: ToolSpec
    arguments: type[EmptyArguments]


class Registry:
    def __init__(self) -> None:
        self._tools = {}
        for name, description, arguments, permission in (
            ("get_vehicle_state", "Read the simulated vehicle state.", EmptyArguments, Permission.READ),
            ("set_driver_temperature", "Set driver temperature in Celsius.", ClimateArguments, Permission.CONTROL),
            ("set_media_playback", "Play or pause simulated media.", MediaArguments, Permission.CONTROL),
        ):
            spec = ToolSpec(
                name=name, description=description, parameters_schema=arguments.model_json_schema(),
                required_permission=permission, modifies_state=permission == Permission.CONTROL,
            )
            self._tools[name] = RegisteredTool(spec, arguments)

    def get(self, name: str) -> RegisteredTool | None:
        return self._tools.get(name)

    def list(self) -> list[ToolSpec]:
        return [tool.spec.model_copy(deep=True) for tool in self._tools.values()]
