from datetime import timedelta

from backend.simulator.vehicle import next_timestamp
from contracts.v2.core import Provenance
from contracts.v2.results import VehicleResult
from contracts.v2.tools import CATALOG, RelativeTemperatureArguments, ToolCall
from contracts.v2.vehicle import VehicleSnapshot

VEHICLE_FIELDS = {
    "set_driver_temperature": ("driver_temperature_c", "temperature_c"),
    "set_passenger_temperature": ("passenger_temperature_c", "temperature_c"),
    "set_media_playback": ("media_playing", "playing"),
    "set_fan_level": ("fan_level", "level"),
    "set_driver_seat_heating": ("driver_seat_heating_level", "level"),
    "set_ambient_light": ("ambient_light_on", "enabled"),
    "set_media_volume": ("media_volume", "volume"),
    **{
        name: (definition.switch_field, "enabled")
        for name, definition in CATALOG.items()
        if definition.switch_field is not None
    },
}
VEHICLE_TOOL_IDS = frozenset({"get_vehicle_state", *VEHICLE_FIELDS})
METADATA_FIELDS = {"stream_id", "version", "timestamp"}


def _expected_change(proposal: ToolCall, before: VehicleSnapshot) -> dict[str, int | bool]:
    field, argument = VEHICLE_FIELDS[proposal.name]
    if isinstance(proposal.arguments, RelativeTemperatureArguments):
        return {field: getattr(before, field) + proposal.arguments.delta_c}
    return {field: getattr(proposal.arguments, argument)}


def propose_vehicle_state(proposal: ToolCall, before: VehicleSnapshot) -> VehicleSnapshot:
    if proposal.name == "get_vehicle_state":
        return before
    return VehicleSnapshot.model_validate(
        before.model_dump() | _expected_change(proposal, before) | {
            "version": before.version + 1, "timestamp": next_timestamp(before),
        },
        strict=True,
    )


def verify_vehicle_state(proposal: ToolCall, before: VehicleSnapshot, candidate: VehicleSnapshot) -> bool:
    if type(candidate) is not VehicleSnapshot:
        return False
    after = VehicleSnapshot.model_validate(candidate.model_dump(warnings="error"), strict=True)
    if proposal.name == "get_vehicle_state":
        return after == before and after.timestamp.isoformat() == before.timestamp.isoformat()
    expected = before.model_dump(exclude=METADATA_FIELDS) | _expected_change(proposal, before)
    return (
        after.stream_id == before.stream_id
        and after.version == before.version + 1
        and after.timestamp >= before.timestamp
        and after.timestamp.utcoffset() == timedelta(0)
        and after.model_dump(exclude=METADATA_FIELDS) == expected
    )


def vehicle_result(state: VehicleSnapshot) -> VehicleResult:
    return VehicleResult(
        kind="vehicle", state=state,
        provenance=Provenance(provider="drivemind_simulator", source="simulator", observed_at=state.timestamp),
    )
