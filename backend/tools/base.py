from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from contracts.enums import Permission, ToolDomain
from contracts.schemas import ToolSpec, VehicleState


@dataclass(frozen=True)
class RegisteredTool:
    """Registry metadata. Executable code stays in the private definition."""

    spec: ToolSpec
    arguments: type[BaseModel]


@dataclass(frozen=True)
class ToolDefinition:
    metadata: RegisteredTool
    handler: Callable[[VehicleState, Any], VehicleState]
    # Each pair is a permitted vehicle field and its independently expected argument.
    expected_fields: tuple[tuple[str, str], ...]


def define_tool(
    name: str,
    description: str,
    arguments: type[BaseModel],
    domain: ToolDomain,
    handler: Callable[[VehicleState, Any], VehicleState],
    *,
    expected_fields: tuple[tuple[str, str], ...] = (),
    requires_confirmation: bool = False,
) -> ToolDefinition:
    spec = ToolSpec(
        name=name,
        description=description,
        parameters_schema=arguments.model_json_schema(),
        domain=domain,
        required_permission=Permission.CONTROL if expected_fields else Permission.READ,
        modifies_state=bool(expected_fields),
        requires_confirmation=requires_confirmation,
    )
    return ToolDefinition(RegisteredTool(spec, arguments), handler, expected_fields)
