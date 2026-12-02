from math import cos, pi, radians, sin, sqrt
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime

from backend.services.errors import ServiceError
from backend.services.maps.providers import sorted_routes, stable_id, straight_line
from contracts.schemas import Contract, Identifier, StrictNonnegative, Text
from contracts.v2.core import ErrorCode, Provenance
from contracts.v2.places import AddressQuery, Coordinates, PoiQuery, ResolvedPlace, Route, WGS84Coordinates
from contracts.v2.results import Place, PlaceCategory, Weather, WeatherCondition

FIXTURE_PROVIDER = "synthetic_travel"
FIXTURE_ID = "step2_travel_v1"
_FIXTURE_PATH = Path(__file__).resolve().parents[3] / "mock_data" / "step02_travel.json"
_A = 6378245.0
_ECCENTRICITY = 0.00669342162296594323


class _FixturePlace(Contract):
    id: Identifier
    point: Identifier
    type: Literal["address", "poi"]
    name: Text
    address: Text
    aliases: tuple[Text, ...] = ()
    category: PlaceCategory | None = None


class _FixtureRoute(Contract):
    stops: tuple[Identifier, ...]
    geometry: tuple[Identifier, ...]
    distance_m: StrictNonnegative
    duration_s: StrictNonnegative


class _Dataset(Contract):
    fixture_id: Literal["step2_travel_v1"]
    observed_at: AwareDatetime
    city: Text
    points: dict[Identifier, tuple[float, float]]
    places: tuple[_FixturePlace, ...]
    routes: tuple[_FixtureRoute, ...]


def _convert_gps(point: WGS84Coordinates) -> Coordinates:
    longitude, latitude = point.longitude, point.latitude
    # Use the deterministic datum approximation for offline fixtures only. Live mode
    # delegates browser coordinate conversion to the provider's authorized endpoint.
    if not (72.004 <= longitude <= 137.8347 and 0.8293 <= latitude <= 55.8271):
        return Coordinates(longitude=longitude, latitude=latitude, crs="GCJ-02")
    x, y = longitude - 105, latitude - 35
    oscillation = 20 * sin(6 * x * pi) + 20 * sin(2 * x * pi)
    latitude_delta = -100 + 2 * x + 3 * y + 0.2 * y * y + 0.1 * x * y + 0.2 * sqrt(abs(x))
    latitude_delta += (oscillation + 20 * sin(y * pi) + 40 * sin(y * pi / 3)
                       + 160 * sin(y * pi / 12) + 320 * sin(y * pi / 30)) * 2 / 3
    longitude_delta = 300 + x + 2 * y + 0.1 * x * x + 0.1 * x * y + 0.1 * sqrt(abs(x))
    longitude_delta += (oscillation + 20 * sin(x * pi) + 40 * sin(x * pi / 3)
                        + 150 * sin(x * pi / 12) + 300 * sin(x * pi / 30)) * 2 / 3
    latitude_radians = radians(latitude)
    magic = 1 - _ECCENTRICITY * sin(latitude_radians) ** 2
    latitude_delta = latitude_delta * 180 / ((_A * (1 - _ECCENTRICITY) / magic ** 1.5) * pi)
    longitude_delta = longitude_delta * 180 / ((_A / sqrt(magic)) * cos(latitude_radians) * pi)
    return Coordinates(longitude=longitude + longitude_delta, latitude=latitude + latitude_delta, crs="GCJ-02")


class FixtureTravelProvider:
    """Fixed synthetic geography, route alternatives and observations for isolated modes."""

    def __init__(self) -> None:
        self._data = _Dataset.model_validate_json(_FIXTURE_PATH.read_bytes(), strict=True)
        self._points = {
            key: Coordinates(longitude=x, latitude=y, crs="GCJ-02") for key, (x, y) in self._data.points.items()
        }
        self._source = Provenance(
            provider=FIXTURE_PROVIDER, source="fixture", observed_at=self._data.observed_at,
            fixture_id=self._data.fixture_id,
        )

    def provenance(self) -> Provenance:
        return self._source

    async def convert(self, coordinates: WGS84Coordinates) -> Coordinates:
        return _convert_gps(coordinates)

    def _place(self, row: _FixturePlace) -> ResolvedPlace:
        return ResolvedPlace(
            kind="resolved_place", entity_id=row.id, name=row.name, location=self._points[row.point],
            match_type=row.type, formatted_address=row.address, provenance=self._source,
        )

    async def resolve(self, query: AddressQuery | PoiQuery) -> tuple[ResolvedPlace, ...]:
        if query.city_hint is not None and query.city_hint.casefold() != self._data.city.casefold():
            return ()
        text = query.text.casefold()
        rows = sorted(self._data.places, key=lambda row: row.id)
        return tuple(
            self._place(row) for row in rows if query.kind == row.type
            and any(text in label.casefold() for label in (row.name, row.address, *row.aliases))
        )[:10]

    async def nearby(
        self, origin: Coordinates, category: PlaceCategory, radius_m: int, limit: int,
    ) -> tuple[tuple[Place, ResolvedPlace], ...]:
        candidates = []
        for row in self._data.places:
            if row.category != category:
                continue
            resolved = self._place(row)
            distance = straight_line(origin, resolved.location)
            if distance <= radius_m:
                place = Place(
                    kind="place", entity_id=resolved.entity_id, name=resolved.name, location=resolved.location,
                    category=category, provenance=self._source, straight_line_m=distance,
                )
                candidates.append((place, resolved))
        return tuple(sorted(candidates, key=lambda pair: (pair[0].straight_line_m, pair[0].entity_id))[:limit])

    def _nearest_fixture_point(self, point: Coordinates) -> str | None:
        key = min(self._points, key=lambda key: (straight_line(point, self._points[key]), key))
        return key if straight_line(point, self._points[key]) <= 120 else None

    async def routes(
        self, origin: Coordinates, destination: Coordinates, waypoints: tuple[Coordinates, ...], limit: int,
    ) -> tuple[Route, ...]:
        point_names = tuple(self._nearest_fixture_point(point) for point in (origin, *waypoints, destination))
        return sorted_routes((
            Route(
                kind="route", entity_id=stable_id("fixture_route", row.geometry, row.distance_m, row.duration_s),
                name="合成示例路线", origin=origin, destination=destination, waypoints=waypoints, provenance=self._source,
                geometry=tuple(self._points[key] for key in row.geometry), distance_m=row.distance_m,
                duration_s=row.duration_s, traffic="unknown",
            )
            for row in self._data.routes if row.stops == point_names
        ), limit)

    async def weather(self, point: Coordinates) -> Weather:
        if straight_line(point, self._points["hub"]) > 20_000:
            raise ServiceError(ErrorCode.NOT_FOUND)
        return Weather(
            kind="weather", entity_id=stable_id("fixture_weather", self._data.city),
            name=self._data.city, provenance=self._source, location=point,
            condition=WeatherCondition.CLOUDY, temperature_c=24,
        )
