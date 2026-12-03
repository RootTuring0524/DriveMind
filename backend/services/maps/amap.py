import re
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta, timezone
from typing import Protocol

from backend.services.errors import ServiceError
from backend.services.maps.providers import point_key, sorted_routes, stable_id, straight_line
from backend.services.network import AMAP_HOST, AMAP_PROVIDER
from contracts.schemas import utc_now
from contracts.v2.core import ErrorCode, ExecutionProfile, Provenance, ServiceGrant
from contracts.v2.places import (
    AddressQuery, Coordinates, PoiQuery, ResolvedPlace, Route, RouteSegment, TrafficStatus, WGS84Coordinates,
)
from contracts.v2.results import Place, PlaceCategory, Weather, WeatherCondition


_AMAP_TYPES = {
    PlaceCategory.FOOD: "050000", PlaceCategory.SHOP: "060000", PlaceCategory.HOSPITAL: "090100|090200",
    PlaceCategory.FUEL: "010100", PlaceCategory.CHARGING: "011100",
}
_QUOTA_CODES = {
    "10003", "10004", "10010", "10014", "10015", "10016", "10019", "10020", "10021", "10029", "10044",
}
_CHINA_STANDARD_TIME = timezone(timedelta(hours=8))


class JSONTransport(Protocol):
    async def get_json(
        self, path: str, *, params: Mapping[str, str], profile: ExecutionProfile, grant: ServiceGrant | None,
    ) -> dict[str, object]: ...


def _malformed() -> ServiceError:
    return ServiceError(ErrorCode.PROVIDER_ERROR)


def _object(value: object) -> dict:
    if not isinstance(value, dict):
        raise _malformed()
    return value


def _rows(value: object) -> list[dict]:
    if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
        raise _malformed()
    return value


def _text(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    safe = " ".join("".join(character for character in value if character.isprintable()).split())
    return safe[:2000] or None


def _integer(value: object) -> int | None:
    if type(value) is int:
        return value
    if isinstance(value, str) and len(value) <= 12:
        try:
            return int(value)
        except ValueError:
            pass
    return None


def _nonnegative(value: object) -> int | None:
    number = _integer(value)
    return number if number is not None and number >= 0 else None


def _float_pair(value: object) -> Coordinates:
    if not isinstance(value, str):
        raise _malformed()
    try:
        longitude, latitude = value.split(",")
        return Coordinates(longitude=float(longitude), latitude=float(latitude), crs="GCJ-02")
    except ValueError:
        raise _malformed() from None


def _polyline(value: object) -> tuple[Coordinates, ...] | None:
    if value in (None, "", []):
        return None
    if not isinstance(value, str) or value.count(";") >= 20_000:
        raise _malformed()
    points = tuple(_float_pair(segment) for segment in value.split(";"))
    return points if len(points) >= 2 else None


def _traffic(value: object) -> TrafficStatus:
    if not isinstance(value, str):
        return "unknown"
    return {
        "畅通": "clear", "缓行": "slow", "拥堵": "congested", "严重拥堵": "congested",
    }.get(value, "unknown")


def _weather_condition(value: str) -> WeatherCondition:
    if "雪" in value:
        return WeatherCondition.SNOW
    if "雨" in value:
        return WeatherCondition.RAIN
    if "雾" in value:
        return WeatherCondition.FOG
    if value in {"多云", "阴", "少云", "晴间多云"}:
        return WeatherCondition.CLOUDY
    return WeatherCondition.CLEAR if value == "晴" else WeatherCondition.UNKNOWN


def _weather_time(value: object) -> datetime:
    # AMap weather reporttime is a China-local timestamp.
    if not isinstance(value, str):
        raise _malformed()
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=_CHINA_STANDARD_TIME)
    except ValueError:
        raise _malformed() from None


class AMapProvider:
    """Translate responses from approved AMap Web Service endpoints into the frozen models."""

    def __init__(
        self, transport: JSONTransport, api_key: str, profile: ExecutionProfile, grant: ServiceGrant,
        *, now: Callable[[], datetime] = utc_now,
    ) -> None:
        self._transport = transport
        self._key = api_key
        self._profile = profile
        self._grant = grant
        self._now = now

    def provenance(self) -> Provenance:
        return Provenance(provider=AMAP_PROVIDER, source="live", observed_at=self._now())

    async def _get(self, path: str, **params: str) -> dict:
        response = _object(await self._transport.get_json(
            path, params={"key": self._key, **params}, profile=self._profile, grant=self._grant,
        ))
        if str(response.get("status")) == "1":
            return response
        if str(response.get("infocode")) in _QUOTA_CODES:
            raise ServiceError(ErrorCode.QUOTA_EXCEEDED)
        raise ServiceError(ErrorCode.PROVIDER_ERROR)

    async def convert(self, coordinates: WGS84Coordinates) -> Coordinates:
        response = await self._get(
            "/v3/assistant/coordinate/convert",
            locations=f"{coordinates.longitude:.6f},{coordinates.latitude:.6f}", coordsys="gps",
        )
        return _float_pair(response.get("locations"))

    @staticmethod
    def _poi(row: dict, provenance: Provenance) -> ResolvedPlace:
        poi_id, name = _text(row.get("id")), _text(row.get("name"))
        if poi_id is None or name is None:
            raise _malformed()
        point = _float_pair(row.get("location"))
        address = _text(row.get("address")) or name
        return ResolvedPlace(
            kind="resolved_place", entity_id=stable_id("amap_poi", poi_id), name=name, formatted_address=address,
            location=point, match_type="poi", provenance=provenance,
        )

    async def resolve(self, query: AddressQuery | PoiQuery) -> tuple[ResolvedPlace, ...]:
        if isinstance(query, PoiQuery):
            params = {"keywords": query.text, "page_size": "10"}
            if query.city_hint:
                params.update(region=query.city_hint, city_limit="true")
            response = await self._get("/v5/place/text", **params)
            provenance = self.provenance()
            candidates = (self._poi(row, provenance) for row in _rows(response.get("pois"))[:10])
        else:
            candidates = (place for place, _ in await self._addresses(query))
        return tuple({item.entity_id: item for item in candidates}.values())

    async def _addresses(self, query: AddressQuery) -> tuple[tuple[ResolvedPlace, str | None], ...]:
        response = await self._get(
            "/v3/geocode/geo", address=query.text, **({"city": query.city_hint} if query.city_hint else {}),
        )
        provenance = self.provenance()
        return tuple(
            (self._address(row, provenance), _text(row.get("adcode")))
            for row in _rows(response.get("geocodes"))[:10]
        )

    @staticmethod
    def _address(row: dict, provenance: Provenance) -> ResolvedPlace:
        address = _text(row.get("formatted_address"))
        if address is None:
            raise _malformed()
        point = _float_pair(row.get("location"))
        return ResolvedPlace(
            kind="resolved_place", entity_id=stable_id("amap_address", address, point_key(point)), name=address,
            formatted_address=address, location=point, match_type="address", provenance=provenance,
        )

    async def nearby(
        self, origin: Coordinates, category: PlaceCategory, radius_m: int, limit: int,
    ) -> tuple[tuple[Place, ResolvedPlace], ...]:
        response = await self._get(
            "/v5/place/around", location=point_key(origin), types=_AMAP_TYPES[category], radius=str(radius_m),
            page_size=str(min(limit, 20)), sortrule="distance",
        )
        provenance = self.provenance()
        candidates = {}
        for row in _rows(response.get("pois"))[:limit]:
            resolved = self._poi(row, provenance)
            distance = straight_line(origin, resolved.location)
            if distance <= radius_m:
                item = Place(
                    kind="place", entity_id=resolved.entity_id, name=resolved.name, provenance=provenance,
                    category=category, location=resolved.location, straight_line_m=distance,
                )
                candidates[item.entity_id] = item, resolved
        return tuple(candidates.values())

    async def address_weather(self, query: AddressQuery) -> Weather:
        matches = {place.entity_id: (place, adcode) for place, adcode in await self._addresses(query)}
        if not matches:
            raise ServiceError(ErrorCode.NOT_FOUND)
        if len(matches) != 1:
            raise ServiceError(ErrorCode.CLARIFICATION_REQUIRED)
        place, adcode = next(iter(matches.values()))
        if adcode and re.fullmatch(r"[0-9]{6}", adcode):
            return await self._district_weather(place.location, adcode)
        return await self.weather(place.location)

    async def weather(self, point: Coordinates) -> Weather:
        response = await self._get("/v3/geocode/regeo", location=point_key(point), extensions="base")
        reverse = _object(response.get("regeocode"))
        district = _object(reverse.get("addressComponent"))
        adcode = _text(district.get("adcode"))
        if adcode is None:
            raise ServiceError(ErrorCode.NOT_FOUND)
        return await self._district_weather(point, adcode)

    async def _district_weather(self, point: Coordinates, adcode: str) -> Weather:
        response = await self._get("/v3/weather/weatherInfo", city=adcode, extensions="base")
        observations = _rows(response.get("lives"))
        if not observations:
            raise ServiceError(ErrorCode.NOT_FOUND)
        row = observations[0]
        city, condition = _text(row.get("city")), _text(row.get("weather"))
        temperature = _integer(row.get("temperature"))
        if city is None or condition is None or temperature is None or not -100 <= temperature <= 80:
            raise _malformed()
        return Weather(
            kind="weather", entity_id=stable_id("amap_weather", adcode), name=city, location=point,
            condition=_weather_condition(condition), temperature_c=temperature,
            provenance=Provenance(provider=AMAP_PROVIDER, source="live", observed_at=_weather_time(row.get("reporttime"))),
        )

    async def routes(
        self, origin: Coordinates, destination: Coordinates, waypoints: tuple[Coordinates, ...], limit: int,
    ) -> tuple[Route, ...]:
        params = {
            "origin": point_key(origin), "destination": point_key(destination),
            "show_fields": "cost,navi,polyline,tmcs", "strategy": "32",
        }
        if waypoints:
            params["waypoints"] = ";".join(map(point_key, waypoints))
        response = await self._get("/v5/direction/driving", **params)
        if response.get("route") in (None, {}, []) and str(response.get("count")) == "0":
            return ()
        paths = _rows(_object(response.get("route")).get("paths"))
        provenance = self.provenance()
        return sorted_routes(
            (self._route(row, origin, destination, waypoints, provenance) for row in paths[:12]), limit,
        )

    def _route(
        self, row: dict, origin: Coordinates, destination: Coordinates, waypoints: tuple[Coordinates, ...],
        provenance: Provenance,
    ) -> Route:
        distance = _nonnegative(row.get("distance"))
        duration = _nonnegative(_object(row.get("cost") or {}).get("duration", row.get("duration")))
        if distance is None or duration is None:
            raise _malformed()
        steps = _rows(row.get("steps", []))
        geometry, segments = self._geometry(row.get("polyline"), steps)
        traffic = _traffic(row.get("traffic_status"))
        observed = traffic != "unknown" or any(step.traffic is not None for step in segments)
        identity = [point_key(point) for point in (origin, *waypoints, destination)]
        geometry_id = (
            [point_key(point) for point in geometry] if geometry
            else [distance, *(_text(step.get("road_name")) for step in steps)]
        )
        return Route(
            kind="route", entity_id=stable_id("amap_route", identity, geometry_id), name="高德驾车路线",
            provenance=provenance, origin=origin, destination=destination, waypoints=waypoints,
            distance_m=distance, duration_s=duration, traffic=traffic, geometry=geometry, segments=segments,
            traffic_observed_at=provenance.observed_at if observed else None,
        )

    @staticmethod
    def _geometry(
        supplied: object, steps: Sequence[dict],
    ) -> tuple[tuple[Coordinates, ...] | None, tuple[RouteSegment, ...]]:
        geometry = _polyline(supplied)
        if not steps:
            return geometry, ()
        stitched = []
        segments = []
        collect_segments = len(steps) <= 512
        for step in steps:
            points = _polyline(step.get("polyline"))
            if points is None or (stitched and stitched[-1] != points[0]):
                # Missing or disconnected geometry must never be replaced by a synthetic line.
                return geometry, ()
            first_index = max(0, len(stitched) - 1)
            stitched.extend(points[1:] if stitched else points)
            if len(stitched) > 20_000:
                return geometry, ()
            if collect_segments:
                segments.extend(AMapProvider._segments(step, points, first_index))
                if len(segments) > 512:
                    segments.clear()
                    collect_segments = False
        if geometry is not None and tuple(stitched) != geometry:
            return geometry, ()
        return tuple(stitched), tuple(segments)

    @staticmethod
    def _segments(step: dict, points: tuple[Coordinates, ...], offset: int) -> tuple[RouteSegment, ...]:
        road = _text(step.get("road_name", step.get("road")))
        instruction = _text(step.get("instruction"))
        raw = step.get("tmcs")
        sections = AMapProvider._traffic_sections(raw, points, offset, road, instruction)
        if sections:
            return sections
        cost = _object(step.get("cost") or {})
        traffic = _traffic(step.get("traffic_status"))
        return (RouteSegment(
            from_index=offset, to_index=offset + len(points) - 1,
            distance_m=_nonnegative(step.get("step_distance", step.get("distance"))),
            duration_s=_nonnegative(cost.get("duration", step.get("duration"))),
            road_name=road, instruction=instruction, traffic=None if traffic == "unknown" else traffic,
        ),)

    @staticmethod
    def _traffic_sections(
        rows: object, points: tuple[Coordinates, ...], offset: int, road: str | None, instruction: str | None,
    ) -> tuple[RouteSegment, ...]:
        if not isinstance(rows, list) or not 1 <= len(rows) <= 512:
            return ()
        sections = []
        start = 0
        for row in rows:
            if not isinstance(row, dict):
                return ()
            try:
                part = _polyline(row.get("tmc_polyline", row.get("polyline")))
            except ServiceError:
                return ()
            if part is None or points[start:start + len(part)] != part:
                return ()
            end = start + len(part) - 1
            traffic = _traffic(row.get("tmc_status", row.get("status")))
            sections.append(RouteSegment(
                from_index=start + offset, to_index=end + offset,
                distance_m=_nonnegative(row.get("tmc_distance", row.get("distance"))),
                duration_s=_nonnegative(row.get("duration")), road_name=road,
                instruction=instruction if not sections else None, traffic=None if traffic == "unknown" else traffic,
            ))
            start = end
        if start != len(points) - 1 or all(segment.traffic is None for segment in sections):
            return ()
        return tuple(sections)
