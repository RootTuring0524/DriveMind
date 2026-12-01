from contracts.schemas import VehicleState, utc_now
from backend.tools.registry import ClimateArguments, EmptyArguments, MediaArguments


def proposed_state(state: VehicleState, arguments: EmptyArguments) -> VehicleState:
    changes: dict = {}
    if isinstance(arguments, ClimateArguments):
        changes["driver_temperature_c"] = arguments.temperature_c
    elif isinstance(arguments, MediaArguments):
        changes["media_playing"] = arguments.playing
    if not changes:
        return state
    return VehicleState.model_validate({
        **state.model_dump(), **changes, "version": state.version + 1, "timestamp": utc_now(),
    })
