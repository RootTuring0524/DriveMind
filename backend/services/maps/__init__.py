import asyncio
import re
from collections import OrderedDict
from collections.abc import Callable
from datetime import datetime, timedelta
from time import monotonic
from uuid import UUID

from backend.services.errors import ServiceError
from backend.services.maps.amap import AMapProvider, JSONTransport
from backend.services.maps.fixture import FIXTURE_ID, FIXTURE_PROVIDER, FixtureTravelProvider
from backend.services.maps.providers import MapProvider, TravelProvider, WeatherProvider
from backend.services.network import AMAP_HOST, AMAP_PROVIDER
from contracts.schemas import utc_now
from contracts.v2.core import ErrorCode, ExecutionProfile, RunMode, ServiceGrant
from contracts.v2.places import (
    AddressQuery, Coordinates, CurrentLocation, DeviceLocation, InputCoordinates, LocationContext, LocationSelector,
    ManualOrigin, ManualPin, PlaceReference, PlaceResolution, PlaceSelector, PoiQuery, ResolvedPlace, RouteOptions,
)
from contracts.v2.results import BusinessResult, Place, ResultList
from contracts.v2.tools import AuthorizedCall, CATALOG, EnergySearchArguments, PlaceSearchArguments

__all__ = [
    "AMAP_HOST", "AMAP_PROVIDER", "FIXTURE_ID", "FIXTURE_PROVIDER", "AMapProvider", "FixtureTravelProvider",
    "MapProvider", "TravelServices", "WeatherProvider",
]

_TOOL_NAMES = frozenset({"get_weather", "find_places", "resolve_place", "plan_route", "find_energy_stations"})
_LOCATION_MAX_AGE = timedelta(minutes=5)
_LOCATION_CLOCK_TOLERANCE = timedelta(seconds=30)
_LOCATION_MAX_ACCURACY_M = 1000
_REFERENCE_TTL_S = 300
_MAX_REFERENCES = 1024
_ENERGY_ROUTE_LIMIT = 3
_ENERGY_SEARCH_RADIUS_M = 10_000


def usable_device(location: LocationContext | None, now: datetime) -> DeviceLocation | None:
    device = location.device if location is not None else None
    if isinstance(device, DeviceLocation):
        age = now - device.captured_at
        if -_LOCATION_CLOCK_TOLERANCE <= age <= _LOCATION_MAX_AGE and device.accuracy_m <= _LOCATION_MAX_ACCURACY_M:
            return device
    return None


def _named_candidates(text: str, candidates: tuple[ResolvedPlace, ...]) -> tuple[ResolvedPlace, ...]:
    name, separator, gate = text.rpartition(" ")
    if separator and re.fullmatch(r"(?:[东西南北]{1,2}|正|大)?门", gate):
        clean_name = re.sub(r"[\s()（）]", "", name)
        return tuple(
            place for place in candidates
            if clean_name in re.sub(r"[\s()（）]", "", place.name)
            and (
                re.search(r"(?:门|门口|出入口)$", place.name)
                if gate == "门" else re.search(re.escape(gate) + r"(?:口)?$", place.name)
            )
        )
    if text.endswith(("大学", "学院", "学校", "中学")):
        campus = re.compile(re.escape(text) + r"(?:[（(][^）)]{1,20}校区[）)]|[^()（）]{1,20}校区)")
        parents = tuple(place for place in candidates if campus.fullmatch(place.name))
        if len(parents) > 1:
            return parents
    return candidates


class TravelServices:
    """Session-scoped place resolution with explicit live or fixed-fixture providers.

    The application supplies authorized calls and location hints bound to the same
    trusted session. Tool proposals can select the server-bound context by name.
    """

    def __init__(
        self, *, transport: JSONTransport | None = None, api_key: str | None = None,
        now: Callable[[], datetime] = utc_now,
    ) -> None:
        self._fixture = FixtureTravelProvider()
        self._transport = transport
        self._api_key = api_key.strip() if api_key else None
        self._now = now
        self._references: OrderedDict[tuple[ExecutionProfile, UUID, str], tuple[float, ResolvedPlace]] = OrderedDict()

    def available(self, profile: ExecutionProfile, grant: ServiceGrant | None) -> bool:
        """Pure capability check for the server registry."""
        if profile.mode in {RunMode.DEV, RunMode.CONTEST}:
            return profile.business_backend == "fixture"
        return (
            profile.mode == RunMode.LIVE and profile.business_backend == "authorized"
            and self._transport is not None and bool(self._api_key)
            and grant is not None and grant.provider == AMAP_PROVIDER and AMAP_HOST in grant.https_hosts
        )

    def _provider(self, profile: ExecutionProfile, grant: ServiceGrant | None) -> TravelProvider:
        if not self.available(profile, grant):
            raise ServiceError(ErrorCode.TOOL_UNAVAILABLE)
        if profile.mode in {RunMode.DEV, RunMode.CONTEST}:
            return self._fixture
        assert self._transport is not None and self._api_key and grant is not None
        return AMapProvider(self._transport, self._api_key, profile, grant, now=self._now)

    def _remember(self, profile: ExecutionProfile, session_id: UUID, place: ResolvedPlace) -> None:
        now = monotonic()
        while self._references and now - next(iter(self._references.values()))[0] > _REFERENCE_TTL_S:
            self._references.popitem(last=False)
        key = (profile, session_id, place.entity_id)
        self._references[key] = now, place
        self._references.move_to_end(key)
        if len(self._references) > _MAX_REFERENCES:
            self._references.popitem(last=False)

    def _reference(self, profile: ExecutionProfile, session_id: UUID, entity_id: str) -> ResolvedPlace | None:
        key = (profile, session_id, entity_id)
        entry = self._references.get(key)
        if entry is None:
            return None
        fetched_at, place = entry
        age_s = monotonic() - fetched_at
        if age_s > _REFERENCE_TTL_S:
            del self._references[key]
            return None
        source = place.provenance.model_copy(update={"cache_age_ms": round(age_s * 1000)})
        return place.model_copy(update={"provenance": source})

    async def _resolution(
        self, selector: PlaceSelector, provider: TravelProvider, profile: ExecutionProfile, session_id: UUID,
        *, remember: bool = False,
    ) -> PlaceResolution:
        if isinstance(selector, PlaceReference):
            place = self._reference(profile, session_id, selector.entity_id)
            candidates = (place,) if place is not None else ()
        else:
            candidates = await provider.resolve(selector)
            if remember and isinstance(selector, PoiQuery):
                candidates = _named_candidates(selector.text, candidates)
            if remember:
                for candidate in candidates:
                    self._remember(profile, session_id, candidate)
        return PlaceResolution(
            kind="place_resolution", status=("not_found", "resolved")[len(candidates)] if len(candidates) < 2 else "ambiguous",
            provenance=candidates[0].provenance if candidates else provider.provenance(), candidates=candidates,
        )

    @staticmethod
    async def _coordinate(value: InputCoordinates, provider: TravelProvider) -> Coordinates:
        return value if isinstance(value, Coordinates) else await provider.convert(value)

    async def _point(
        self, selector: LocationSelector, provider: TravelProvider, profile: ExecutionProfile, session_id: UUID,
        location: LocationContext | None,
    ) -> Coordinates:
        if isinstance(selector, CurrentLocation):
            device = usable_device(location, self._now())
            if device is None:
                raise ServiceError(ErrorCode.LOCATION_UNAVAILABLE)
            return await self._coordinate(device.coordinates, provider)
        if isinstance(selector, ManualOrigin):
            manual = location.manual_origin if location is not None else None
            if manual is None:
                raise ServiceError(ErrorCode.LOCATION_UNAVAILABLE)
            if isinstance(manual, ManualPin):
                return await self._coordinate(manual.coordinates, provider)
            selector = manual
        result = await self._resolution(selector, provider, profile, session_id)
        if result.status == "not_found":
            raise ServiceError(ErrorCode.NOT_FOUND)
        if result.status == "ambiguous":
            raise ServiceError(ErrorCode.CLARIFICATION_REQUIRED)
        return result.candidates[0].location

    @staticmethod
    async def _station_route(provider: TravelProvider, origin: Coordinates, place: Place) -> Place | ServiceError:
        try:
            # A slow driving estimate should not erase the already verified station.
            async with asyncio.timeout(3):
                routes = await provider.routes(origin, place.location, (), 1)
        except TimeoutError:
            return place
        except ServiceError as error:
            if error.code in {ErrorCode.PROVIDER_TIMEOUT, ErrorCode.NO_ROUTE}:
                return place
            return error
        if not routes:
            return place
        return place.model_copy(update={"driving_m": routes[0].distance_m, "eta_s": routes[0].duration_s})

    async def _nearby(
        self, arguments: PlaceSearchArguments | EnergySearchArguments, origin: Coordinates,
        provider: TravelProvider, profile: ExecutionProfile, session_id: UUID,
    ) -> ResultList:
        if isinstance(arguments, EnergySearchArguments):
            candidates = await provider.nearby(
                origin, arguments.category, _ENERGY_SEARCH_RADIUS_M, max(arguments.limit, _ENERGY_ROUTE_LIMIT),
            )
        else:
            candidates = await provider.nearby(origin, arguments.category, arguments.radius_m, arguments.limit)
        ordered = sorted(candidates, key=lambda pair: (pair[0].straight_line_m is None, pair[0].straight_line_m, pair[0].entity_id))
        places = [place for place, _ in ordered]
        references = {place.entity_id: resolved for place, resolved in ordered}
        if isinstance(arguments, EnergySearchArguments):
            tasks = []
            async with asyncio.TaskGroup() as group:
                for place in places[:_ENERGY_ROUTE_LIMIT]:
                    tasks.append(group.create_task(self._station_route(provider, origin, place)))
            estimates = [task.result() for task in tasks]
            if error := next((item for item in estimates if isinstance(item, ServiceError)), None):
                raise error
            places[:_ENERGY_ROUTE_LIMIT] = [place for place in estimates if isinstance(place, Place)]
            metric = "eta_s" if arguments.sort == "eta" else "driving_m"
            places.sort(key=lambda place: (
                getattr(place, metric) is None, getattr(place, metric), place.straight_line_m is None,
                place.straight_line_m, place.entity_id,
            ))
        items = tuple(places[:arguments.limit])
        for place in items:
            self._remember(profile, session_id, references[place.entity_id])
        return ResultList(
            kind="list", provenance=items[0].provenance if items else provider.provenance(), items=items,
        )

    async def execute(
        self, call: AuthorizedCall, profile: ExecutionProfile, grant: ServiceGrant | None,
        *, session_id: UUID, location: LocationContext | None = None,
    ) -> BusinessResult:
        proposal = call.proposal
        name, arguments = proposal.name, proposal.arguments
        if name not in _TOOL_NAMES or CATALOG[name].domain not in profile.domain_profile.domains:
            raise ServiceError(ErrorCode.TOOL_UNAVAILABLE)
        if CATALOG[name].permission not in call.permissions:
            raise ServiceError(ErrorCode.PERMISSION_DENIED)
        provider = self._provider(profile, grant)
        if name == "resolve_place":
            return await self._resolution(arguments.query, provider, profile, session_id, remember=True)
        if name == "plan_route":
            origin = await self._point(arguments.origin, provider, profile, session_id, location)
            destination = await self._point(arguments.destination, provider, profile, session_id, location)
            waypoints = []
            for selector in arguments.waypoints:
                waypoints.append(await self._point(selector, provider, profile, session_id, location))
            routes = await provider.routes(origin, destination, tuple(waypoints), arguments.max_routes)
            if not routes:
                raise ServiceError(ErrorCode.NO_ROUTE)
            return RouteOptions(kind="route_options", routes=routes)
        if name == "get_weather" and isinstance(provider, AMapProvider):
            selector = arguments.location
            if isinstance(selector, ManualOrigin) and location is not None:
                selector = location.manual_origin
            if isinstance(selector, AddressQuery):
                return await provider.address_weather(selector)
        point = await self._point(arguments.location, provider, profile, session_id, location)
        if name == "get_weather":
            return await provider.weather(point)
        return await self._nearby(arguments, point, provider, profile, session_id)
