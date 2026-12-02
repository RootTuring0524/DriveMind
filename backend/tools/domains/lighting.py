from backend.tools.base import define_tool
from backend.tools.executor import propose_update
from contracts.enums import ToolDomain
from contracts.schemas import AmbientLightArguments, VehicleState


def _ambient_light(state: VehicleState, arguments: AmbientLightArguments) -> VehicleState:
    return propose_update(state, ambient_light_on=arguments.enabled)


SET_AMBIENT_LIGHT = define_tool(
    "set_ambient_light", "Enable or disable simulated ambient lighting.", AmbientLightArguments,
    ToolDomain.LIGHTING, _ambient_light, expected_fields=(("ambient_light_on", "enabled"),),
)
