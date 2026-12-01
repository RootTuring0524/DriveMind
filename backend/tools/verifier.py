from backend.tools.registry import ClimateArguments, EmptyArguments, MediaArguments
from contracts.schemas import VehicleState


def verify_result(before: VehicleState, after: VehicleState, arguments: EmptyArguments) -> bool:
    expected = before.model_dump(exclude={"version", "timestamp"})
    changes: dict = {}
    if isinstance(arguments, ClimateArguments):
        changes["driver_temperature_c"] = arguments.temperature_c
    elif isinstance(arguments, MediaArguments):
        changes["media_playing"] = arguments.playing
    if not changes:
        return before == after
    return (
        after.version == before.version + 1
        and after.timestamp >= before.timestamp
        and after.model_dump(exclude={"version", "timestamp"}) == (expected | changes)
    )
