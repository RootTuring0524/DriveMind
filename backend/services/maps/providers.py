import json
from collections.abc import Iterable
from hashlib import sha256
from math import asin, cos, radians, sin, sqrt
from typing import Protocol

from contracts.v2.core import Provenance
from contracts.v2.places import AddressQuery, Coordinates, PoiQuery, ResolvedPlace, Route, WGS84Coordinates
from contracts.v2.results import Place, PlaceCategory, Weather


class MapProvider(Protocol):
    def provenance(self) -> Provenance: ...

    async def convert(self, coordinates: WGS84Coordinates) -> Coordinates: ...

    async def resolve(self, query: AddressQuery | PoiQuery) -> tuple[ResolvedPlace, ...]: ...

    async def nearby(
        self, origin: Coordinates, category: PlaceCategory, radius_m: int, limit: int,
    ) -> tuple[tuple[Place, ResolvedPlace], ...]: ...

    async def routes(
        self, origin: Coordinates, destination: Coordinates, waypoints: tuple[Coordinates, ...], limit: int,
    ) -> tuple[Route, ...]: ...


class WeatherProvider(Protocol):
    async def weather(self, point: Coordinates) -> Weather: ...


class TravelProvider(MapProvider, WeatherProvider, Protocol):
    pass


def stable_id(prefix: str, *parts: object) -> str:
    encoded = json.dumps(parts, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return f"{prefix}_{sha256(encoded.encode('utf-8')).hexdigest()[:32]}"


def point_key(point: Coordinates) -> str:
    return f"{point.longitude:.6f},{point.latitude:.6f}"


def straight_line(origin: Coordinates, destination: Coordinates) -> int:
    first_lat, second_lat = radians(origin.latitude), radians(destination.latitude)
    distance = sin((first_lat - second_lat) / 2) ** 2
    distance += cos(first_lat) * cos(second_lat) * sin(radians(origin.longitude - destination.longitude) / 2) ** 2
    return round(12_742_000 * asin(sqrt(min(1, distance))))


def sorted_routes(routes: Iterable[Route], limit: int) -> tuple[Route, ...]:
    ranked = sorted(routes, key=lambda route: (route.duration_s, route.distance_m, route.entity_id))
    unique = {}
    for route in ranked:
        unique.setdefault(route.entity_id, route)
    return tuple(unique.values())[:limit]
