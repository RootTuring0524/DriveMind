from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, Field, model_validator

from contracts.schemas import Contract, Identifier, StrictNonnegative, Text
from contracts.v2.core import Entity, Provenance


class CoordinateValues(Contract):
    longitude: Annotated[float, Field(strict=True, ge=-180, le=180)]
    latitude: Annotated[float, Field(strict=True, ge=-90, le=90)]


class Coordinates(CoordinateValues):
    crs: Literal["GCJ-02"]


class WGS84Coordinates(CoordinateValues):
    crs: Literal["WGS84"]


InputCoordinates = Annotated[Coordinates | WGS84Coordinates, Field(discriminator="crs")]


class AddressQuery(Contract):
    kind: Literal["address"]
    text: Text
    city_hint: Text | None = None


class PoiQuery(Contract):
    kind: Literal["poi"]
    text: Text
    city_hint: Text | None = None


class PlaceReference(Contract):
    kind: Literal["place_ref"]
    entity_id: Identifier


class CurrentLocation(Contract):
    kind: Literal["current_location"]


class ManualOrigin(Contract):
    kind: Literal["manual_origin"]


PlaceSelector = Annotated[AddressQuery | PoiQuery | PlaceReference, Field(discriminator="kind")]
LocationSelector = Annotated[
    AddressQuery | PoiQuery | PlaceReference | CurrentLocation | ManualOrigin, Field(discriminator="kind"),
]


class DeviceLocation(Contract):
    status: Literal["available"]
    coordinates: InputCoordinates
    captured_at: AwareDatetime
    accuracy_m: Annotated[float, Field(strict=True, ge=0)]


class LocationUnavailable(Contract):
    status: Literal["unavailable"]
    reason: Literal["permission_denied", "unavailable", "timeout"]


class ManualPin(Contract):
    kind: Literal["map_pin"]
    coordinates: InputCoordinates


class LocationContext(Contract):
    """Session-scoped user hints, supplied through a trusted UI path after consent."""

    device: Annotated[DeviceLocation | LocationUnavailable, Field(discriminator="status")] | None = None
    manual_origin: Annotated[AddressQuery | PoiQuery | PlaceReference | ManualPin, Field(discriminator="kind")] | None = None


class ResolvePlaceArguments(Contract):
    query: PlaceSelector


class RouteArguments(Contract):
    origin: LocationSelector
    destination: PlaceSelector
    waypoints: tuple[PlaceSelector, ...] = Field(default=(), max_length=5)
    max_routes: Annotated[int, Field(strict=True, ge=1, le=3)] = 1


class ResolvedPlace(Entity):
    kind: Literal["resolved_place"]
    match_type: Literal["address", "poi"]
    formatted_address: Text
    location: Coordinates

    @model_validator(mode="after")
    def check_provenance(self) -> Self:
        if self.provenance.source not in {"live", "fixture"}:
            raise ValueError("resolved places require actual provider or fixture coordinates")
        return self


class PlaceResolution(Contract):
    kind: Literal["place_resolution"]
    status: Literal["resolved", "ambiguous", "not_found"]
    provenance: Provenance
    candidates: tuple[ResolvedPlace, ...] = Field(max_length=10)

    @model_validator(mode="after")
    def check_candidates(self) -> Self:
        count = len(self.candidates)
        if (self.status == "resolved" and count != 1) or (self.status == "ambiguous" and count < 2) or (
            self.status == "not_found" and count
        ):
            raise ValueError("candidate count must match the resolution status")
        if self.provenance.source not in {"live", "fixture"} or any(
            (item.provenance.provider, item.provenance.source, item.provenance.fixture_id) !=
            (self.provenance.provider, self.provenance.source, self.provenance.fixture_id)
            for item in self.candidates
        ):
            raise ValueError("place resolution must preserve provider or fixture provenance")
        if len({item.entity_id for item in self.candidates}) != count:
            raise ValueError("resolved place IDs must be unique")
        return self


TrafficStatus = Literal["unknown", "clear", "slow", "congested"]


class RouteSegment(Contract):
    """Inclusive point indices into the provider's ordered geometry."""

    from_index: StrictNonnegative
    to_index: StrictNonnegative
    distance_m: StrictNonnegative | None
    duration_s: StrictNonnegative | None
    road_name: Text | None = None
    instruction: Text | None = None
    traffic: TrafficStatus | None = None

    @model_validator(mode="after")
    def check_indices(self) -> Self:
        if self.from_index >= self.to_index:
            raise ValueError("a segment must span at least two geometry points")
        return self


class Route(Entity):
    kind: Literal["route"]
    origin: Coordinates
    destination: Coordinates
    waypoints: tuple[Coordinates, ...] = Field(default=(), max_length=5)
    distance_m: StrictNonnegative
    duration_s: StrictNonnegative
    traffic: TrafficStatus
    geometry: Annotated[tuple[Coordinates, ...], Field(min_length=2, max_length=20_000)] | None
    segments: tuple[RouteSegment, ...] = Field(default=(), max_length=512)
    traffic_observed_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def check_geometry(self) -> Self:
        if self.provenance.source not in {"live", "fixture"}:
            raise ValueError("routes require provider or fixture provenance")
        if self.traffic != "unknown" or any(segment.traffic not in {None, "unknown"} for segment in self.segments):
            if self.traffic_observed_at is None:
                raise ValueError("reported traffic requires an observation time")
        if self.segments:
            if self.geometry is None:
                raise ValueError("segments require provider geometry")
            ends = (0, *(segment.to_index for segment in self.segments))
            if tuple(segment.from_index for segment in self.segments) != ends[:-1] or ends[-1] != len(self.geometry) - 1:
                raise ValueError("segments must cover geometry in order without gaps or overlaps")
        return self


class RouteOptions(Contract):
    kind: Literal["route_options"]
    routes: tuple[Route, ...] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def check_alternatives(self) -> Self:
        first = self.routes[0]
        if len({route.entity_id for route in self.routes}) != len(self.routes):
            raise ValueError("alternative route IDs must be unique")
        for route in self.routes[1:]:
            if (route.origin, route.destination, route.waypoints) != (first.origin, first.destination, first.waypoints):
                raise ValueError("alternative routes must serve the same resolved stops")
            if (route.provenance.provider, route.provenance.source, route.provenance.fixture_id) != (
                first.provenance.provider, first.provenance.source, first.provenance.fixture_id,
            ):
                raise ValueError("alternative routes must share provider or fixture provenance")
        return self
