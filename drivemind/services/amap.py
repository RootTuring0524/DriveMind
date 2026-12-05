"""Server-side AMap (Gaode) adapters with explicit provenance and safe errors.

Only the server reads the Web service key. Failures surface as safe
machine-readable ``ToolFailure`` codes; domain tools then either return an
explicit empty real result, fail the step, or fall back to clearly-labelled
mock data. Coordinates returned by AMap are GCJ-02 and are kept that way.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx

from drivemind.config import Settings
from drivemind.contracts import Location, Mode, ToolResult
from drivemind.core.registry import ToolFailure

from .common import gcj_location
from .common import integer, number, scalar

BASE_URL = "https://restapi.amap.com"
MAX_LIMIT = 20
_STOCK_ASYNC_CLIENT = httpx.AsyncClient


def async_client(**kwargs) -> httpx.AsyncClient:
    """Build the provider client, forcing IPv4 connect when not substituted.

    This Windows network advertises IPv6 for restapi.amap.com but cannot route
    it, so a stock client spends seconds on unreachable IPv6 attempts per call.
    Binding the local address to IPv4 keeps real AMap calls inside the runtime
    timeout. Protocol tests that monkeypatch ``httpx.AsyncClient`` keep using
    their own substitute transport untouched.
    """
    if httpx.AsyncClient is _STOCK_ASYNC_CLIENT and "transport" not in kwargs:
        kwargs["transport"] = httpx.AsyncHTTPTransport(local_address="0.0.0.0")
    return httpx.AsyncClient(**kwargs)


def configured(settings: Settings) -> bool:
    """True only when a server-side AMap Web key is present."""
    return bool(settings.amap_web_key.get_secret_value().strip())


def budget(settings: Settings) -> float:
    """Wall-clock budget reserved for one AMap call chain inside a tool.

    The executor timeout is the hard ceiling; reserving a fraction of it keeps a
    graceful labelled-mock fallback possible inside the same tool step. The cap
    allows the authorised live probe (extended timeout) to verify slower real
    AMap business endpoints on high-latency links without changing product
    defaults.
    """
    return max(1.0, min(settings.timeout_s * 0.7, 30.0))


@dataclass(frozen=True)
class GeoPoint:
    adcode: str
    location: Location
    name: str


@dataclass(frozen=True)
class Poi:
    id: str
    name: str
    address: str | None
    location: Location
    typecode: str
    rating: float | None
    cost: float | None
    distance_m: int | None


@dataclass(frozen=True)
class Drive:
    distance_m: int
    duration_s: int
    points: tuple[Location, ...]


def _normal(text: object) -> str:
    return scalar(text).removesuffix("市")


def _place_location(row: dict) -> Location | None:
    coordinates = scalar(row.get("location")).split(",")
    if len(coordinates) != 2:
        return None
    try:
        longitude, latitude = float(coordinates[0]), float(coordinates[1])
    except ValueError:
        return None
    if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
        return None
    return gcj_location(longitude, latitude)


def _polyline(text: str) -> tuple[Location, ...]:
    points: list[Location] = []
    for chunk in text.split(";"):
        pair = chunk.split(",")
        if len(pair) != 2:
            continue
        try:
            longitude, latitude = float(pair[0]), float(pair[1])
        except ValueError:
            continue
        point = gcj_location(longitude, latitude)
        if not points or points[-1] != point:
            points.append(point)
    return tuple(points)


def _sample(points: tuple[Location, ...], limit: int = 5000) -> tuple[Location, ...]:
    if len(points) <= limit:
        return points
    step = len(points) / limit
    sampled = [points[int(index * step)] for index in range(limit - 1)] + [points[-1]]
    return tuple(sampled)


class Amap:
    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def configured(self) -> bool:
        return configured(self.settings)

    async def geocode_city(self, city: str) -> GeoPoint:
        """Resolve a Chinese city name to its adcode and GCJ-02 centre."""
        name = _normal(city)
        if not name:
            raise ToolFailure("map_city_not_found")
        async with async_client(base_url=BASE_URL, timeout=self.settings.timeout_s) as client:
            data = await self._get(client, "/v3/geocode/geo", address=name)
        rows = data.get("geocodes")
        if not isinstance(rows, list):
            raise ToolFailure("amap_protocol_error")
        matches = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            level = scalar(row.get("level"))
            city_name = _normal(row.get("city"))
            province = _normal(row.get("province"))
            # A city query must resolve to the city-level match; district or
            # POI rows would otherwise make the adcode look ambiguous.
            if level != "市" or name not in {city_name, province}:
                continue
            center = _place_location({"location": scalar(row.get("location"))})
            adcode = scalar(row.get("adcode"))
            if center is not None and adcode:
                matches.append(GeoPoint(adcode=adcode, location=center, name=name))
        if not matches:
            raise ToolFailure("map_city_not_found")
        if len({item.adcode for item in matches}) != 1:
            raise ToolFailure("map_city_ambiguous")
        return matches[0]

    async def text_search(self, keywords: str, *, city: str | None = None,
                          limit: int = 10) -> tuple[Poi, ...]:
        """Search POIs by keyword. Empty successful results raise ``amap_no_results``."""
        query = keywords.strip()
        if not query:
            raise ToolFailure("invalid_arguments")
        params: dict[str, object] = {
            "keywords": query, "offset": max(1, min(limit, MAX_LIMIT)), "page": 1, "extensions": "all",
        }
        if city:
            params["city"] = _normal(city)
        async with async_client(base_url=BASE_URL, timeout=self.settings.timeout_s) as client:
            data = await self._get(client, "/v3/place/text", **params)
        rows = data.get("pois")
        if not isinstance(rows, list):
            raise ToolFailure("amap_protocol_error")
        if not rows:
            raise ToolFailure("amap_no_results")
        pois: list[Poi] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            poi_id = scalar(row.get("id"))
            name = scalar(row.get("name"))
            center = _place_location(row)
            if not poi_id or not name or center is None:
                continue
            business_extension = row.get("biz_ext")
            if not isinstance(business_extension, dict):
                business_extension = {}
            pois.append(Poi(
                id=poi_id, name=name, address=scalar(row.get("address")) or None,
                location=center, typecode=scalar(row.get("typecode")),
                rating=number(business_extension.get("rating")),
                cost=number(business_extension.get("cost")),
                distance_m=integer(row.get("distance")),
            ))
        if not pois:
            raise ToolFailure("amap_protocol_error")
        unique: dict[str, Poi] = {}
        for poi in pois:
            unique.setdefault(poi.id, poi)
        return tuple(unique.values())

    async def driving(self, origin: Location, destination: Location) -> Drive:
        """Driving route between two GCJ-02 points."""
        if origin.crs != "gcj02" or destination.crs != "gcj02":
            raise ToolFailure("map_crs_unsupported")
        origin_text = f"{origin.longitude:.6f},{origin.latitude:.6f}"
        destination_text = f"{destination.longitude:.6f},{destination.latitude:.6f}"
        async with async_client(base_url=BASE_URL, timeout=self.settings.timeout_s) as client:
            data = await self._get(client, "/v3/direction/driving", origin=origin_text,
                                  destination=destination_text, strategy=0, extensions="base")
        paths = ((data.get("route") or {}).get("paths") if isinstance(data.get("route"), dict) else None)
        if not isinstance(paths, list) or not paths:
            raise ToolFailure("map_route_unavailable")
        path = paths[0]
        distance = integer(path.get("distance"))
        duration = integer(path.get("duration"))
        points: list[Location] = []
        steps = path.get("steps")
        if isinstance(steps, list):
            for step in steps:
                if not isinstance(step, dict):
                    continue
                points.extend(_polyline(scalar(step.get("polyline"))))
        if not points or distance is None or duration is None or distance <= 0:
            raise ToolFailure("map_route_unavailable")
        deduplicated = [points[0]]
        for point in points[1:]:
            if point != deduplicated[-1]:
                deduplicated.append(point)
        if len(deduplicated) < 2:
            deduplicated.append(destination)
        return Drive(distance_m=distance, duration_s=duration, points=_sample(tuple(deduplicated)))

    async def _get(self, client: httpx.AsyncClient, path: str, **parameters: object) -> dict:
        key = self.settings.amap_web_key.get_secret_value()
        if not key:
            raise ToolFailure("amap_not_configured")
        try:
            response = await client.get(path, params={**parameters, "key": key})
            response.raise_for_status()
            data = response.json()
        except (httpx.HTTPError, ValueError, TypeError) as exc:
            raise ToolFailure("amap_unavailable") from exc
        if not isinstance(data, dict):
            raise ToolFailure("amap_protocol_error")
        if scalar(data.get("status")) != "1":
            raise ToolFailure("amap_unavailable")
        return data


async def with_amap(settings: Settings, amap: Amap,
                    real: Callable[[], Awaitable[ToolResult]],
                    mock: Callable[[str | None], ToolResult]) -> ToolResult:
    """Choose real AMap data in live mode and clearly-labelled mock data elsewhere.

    ``real`` may itself catch ``amap_no_results`` to return an honest empty real
    result. Any other failure degrades to ``mock(reason)``; the caller must set
    ``source="mock"`` and ``degraded=True`` with the reason in that branch.
    """
    if settings.mode != Mode.LIVE:
        return mock(None)
    if not amap.configured:
        return mock("amap_not_configured")
    try:
        async with asyncio.timeout(budget(settings)):
            return await real()
    except ToolFailure as exc:
        return mock(str(exc))
    except TimeoutError:
        return mock("amap_timeout")
