from dataclasses import replace

from backend.tools.base import RegisteredTool, ToolDefinition
from backend.tools.domains import climate, lighting, media, seat, vehicle
from contracts.enums import Permission
from contracts.schemas import ToolSpec, VehicleState


class Registry:
    """Register trusted Python definitions once during composition."""

    def __init__(self, *, extensions: tuple[ToolDefinition, ...] = ()) -> None:
        self._tools: dict[str, ToolDefinition] = {}
        for tool in (
            vehicle.GET_STATE, climate.SET_DRIVER_TEMPERATURE, media.SET_PLAYBACK,
            climate.SET_PASSENGER_TEMPERATURE, climate.SET_FAN_LEVEL, seat.SET_DRIVER_HEATING,
            lighting.SET_AMBIENT_LIGHT, media.SET_VOLUME, *extensions,
        ):
            metadata = tool.metadata
            spec = metadata.spec
            if spec.name in self._tools:
                raise ValueError(f"Duplicate tool registration: {spec.name}")

            fields = {field for field, _ in tool.expected_fields}
            permission = Permission.CONTROL if fields else Permission.READ
            if (
                metadata.arguments.model_config.get("extra") != "forbid"
                or spec.modifies_state != bool(fields)
                or spec.required_permission != permission
                or len(fields) != len(tool.expected_fields)
                or not fields <= VehicleState.model_fields.keys() - {"version", "timestamp"}
                or any(argument not in metadata.arguments.model_fields for _, argument in tool.expected_fields)
            ):
                raise ValueError(f"Invalid tool registration: {spec.name}")

            self._tools[spec.name] = replace(tool, metadata=self._copy_metadata(metadata))

    @staticmethod
    def _copy_metadata(metadata: RegisteredTool) -> RegisteredTool:
        return replace(metadata, spec=metadata.spec.model_copy(deep=True))

    def _definition(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)

    def get(self, name: str) -> RegisteredTool | None:
        tool = self._tools.get(name)
        return None if tool is None else self._copy_metadata(tool.metadata)

    def list(self) -> list[ToolSpec]:
        return [tool.metadata.spec.model_copy(deep=True) for tool in self._tools.values()]
