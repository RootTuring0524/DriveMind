from typing import Annotated, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, StrictBool, model_validator

from contracts.enums import Gear
from contracts.schemas import Contract, FanLevel, Identifier, MediaVolume, SeatHeatingLevel, StrictNonnegative, Temperature


class VehicleInitialState(Contract):
    """State values only. A sandbox can propose them, and only the server assigns identity and version."""

    speed_kph: Annotated[float, Field(strict=True, ge=0, le=300)]
    gear: Gear
    battery_percent: Annotated[int, Field(strict=True, ge=0, le=100)]
    driver_temperature_c: Temperature
    passenger_temperature_c: Temperature
    media_playing: StrictBool
    fan_level: FanLevel
    driver_seat_heating_level: SeatHeatingLevel
    ambient_light_on: StrictBool
    media_volume: MediaVolume
    air_conditioning_on: StrictBool
    dehumidification_on: StrictBool
    defog_on: StrictBool
    window_open_percent: Annotated[int, Field(strict=True, ge=0, le=100)] | None


class VehicleCursor(Contract):
    stream_id: UUID
    version: StrictNonnegative


class VehicleSnapshot(VehicleInitialState, VehicleCursor):
    """One full authoritative v2 state, including at initialization and reconnect."""

    timestamp: AwareDatetime

    @property
    def cursor(self) -> VehicleCursor:
        return VehicleCursor(stream_id=self.stream_id, version=self.version)


class VehicleOperation(Contract):
    call_id: UUID
    tool_id: Identifier
    before: VehicleSnapshot
    after: VehicleSnapshot

    @model_validator(mode="after")
    def check_versions(self) -> Self:
        if (
            self.before.stream_id != self.after.stream_id
            or self.after.version != self.before.version + 1
            or self.after.timestamp < self.before.timestamp
        ):
            raise ValueError("committed vehicle transitions require consecutive versions in the same stream")
        return self


class VehicleHistory(Contract):
    """An ordered retained page after the supplied cursor, ending at or before the current snapshot."""

    after: VehicleCursor
    state: VehicleSnapshot
    operations: tuple[VehicleOperation, ...] = Field(max_length=100)
    next_after: VehicleCursor | None

    @model_validator(mode="after")
    def check_page(self) -> Self:
        if self.after.stream_id != self.state.stream_id:
            raise ValueError("vehicle history must stay within the same stream")
        if len({operation.call_id for operation in self.operations}) != len(self.operations):
            raise ValueError("vehicle history operation IDs must be unique")
        cursor = self.after
        previous = None
        for operation in self.operations:
            if operation.before.cursor != cursor or (previous is not None and operation.before != previous):
                raise ValueError("vehicle history must contain consecutive committed snapshots")
            cursor = operation.after.cursor
            previous = operation.after
        if cursor.version > self.state.version or (previous is not None and previous.timestamp > self.state.timestamp):
            raise ValueError("history cannot be newer than the authoritative snapshot")
        if cursor.version == self.state.version and previous is not None and previous != self.state:
            raise ValueError("the latest operation must match the authoritative snapshot")
        if cursor.version < self.state.version and not self.operations:
            raise ValueError("an incomplete history page must advance the cursor")
        expected = cursor if cursor.version < self.state.version else None
        if self.next_after != expected:
            raise ValueError("next_after must follow the last operation when another page remains")
        return self
