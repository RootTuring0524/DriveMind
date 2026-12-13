"""DriveJourney domain adapter for the F4 product entry.

This module is the DSH-owned boundary between the product surface (Codex runtime/
API) and the deterministic energy journey algorithm.  It resolves real/fixture
places and routes, builds a ``JourneyRequest`` from the authoritative telemetry,
publishes through ``ScenarioHub.set_journey`` and implements journey edits with
the stable ``plan_id``/``edit_id`` contract.

It is intentionally independent of FastAPI and of the runtime's private turn
objects: Codex can call :func:`plan_intent`, :func:`plan_edit` and
:func:`publish_facts` from the API layer without changing the DSH algorithm.
No provider field is invented; a missing route/position/energy basis yields an
explicit unknown/clarification result.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
import re
from typing import Literal, Protocol, Sequence
from uuid import UUID

from drivemind.contracts import Location, Mode, PlaceItem, Provenance, RouteItem
from drivemind.contracts_v4 import (
    ChargingCandidate,
    JourneyEdit,
    JourneyPlan,
    Position,
    VehicleTelemetry,
)
from drivemind.core.registry import ToolFailure
from drivemind.core.scenarios import ScenarioError, ScenarioHub

from .amap import Amap
from .common import haversine_m, route_item, simulated_route, stable_id
from .journey import (
    JourneyInputError,
    JourneyRequest,
    StopSpec,
    plan_journey,
)
from .navigation import _Candidates, _Place, _fixture_endpoint, _real_place_item  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# Place and route sources


@dataclass(frozen=True)
class ResolvedPlace:
    place_id: str
    label: str
    location: Location
    source: str  # mock | real | manual | current_position


@dataclass(frozen=True)
class PlaceResolution:
    query: str
    role: str
    place: ResolvedPlace | None = None
    candidates: tuple[PlaceItem, ...] = ()
    reason: str | None = None

    @property
    def ambiguous(self) -> bool:
        return self.place is None and bool(self.candidates)


class PlaceResolver(Protocol):
    async def resolve(self, query: str, city: str | None, role: str) -> PlaceResolution:
        ...


def _fixture_place(place: _Place, role: str) -> ResolvedPlace:
    return ResolvedPlace(
        place_id=stable_id("fixture-place", place.label, place.location.longitude,
                           place.location.latitude),
        label=place.label, location=place.location,
        source="mock" if place.simulated else "fixture",
    )


class FixturePlaceResolver:
    """Deterministic offline resolver used in dev/contest tests."""

    async def resolve(self, query: str, city: str | None, role: str) -> PlaceResolution:
        found = _fixture_endpoint(query, city, role, "destination")
        if isinstance(found, _Place):
            return PlaceResolution(query=query, role=role, place=_fixture_place(found, role))
        if isinstance(found, _Candidates):
            return PlaceResolution(query=query, role=role, candidates=found.items)
        return PlaceResolution(query=query, role=role, reason="place_unavailable")


class AmapPlaceResolver:
    """Live resolver; only a unique exact provider name is auto-selected."""

    def __init__(self, amap: Amap):
        self.amap = amap

    async def resolve(self, query: str, city: str | None, role: str) -> PlaceResolution:
        try:
            pois = await self.amap.text_search(query, city=city, limit=10)
        except ToolFailure as exc:
            if str(exc) == "amap_no_results":
                return PlaceResolution(query=query, role=role, reason="place_unavailable")
            raise
        exact = [poi for poi in pois if "".join(poi.name.split()).casefold()
                 == "".join(query.split()).casefold()]
        pool = exact or list(pois)
        if len(pool) == 1:
            poi = pool[0]
            return PlaceResolution(query=query, role=role, place=ResolvedPlace(
                place_id=stable_id("amap-place", poi.id), label=poi.name,
                location=poi.location, source="real"))
        return PlaceResolution(query=query, role=role,
                               candidates=tuple(_real_place_item(poi) for poi in pool[:8]))


class RouteSource(Protocol):
    async def route(self, origin: Location, destination: Location) -> RouteItem | None:
        ...


class MockRouteSource:
    """Deterministic code-interpolated route; always labelled simulated."""

    async def route(self, origin: Location, destination: Location) -> RouteItem | None:
        points, distance, duration = simulated_route(origin, destination)
        item = route_item(item_id=stable_id("journey-route", origin.longitude, origin.latitude,
                                            destination.longitude, destination.latitude),
                          label="DriveJourney路线", source="mock", provider="fixture-journey",
                          domain="navigation", points=points, distance_m=distance,
                          duration_s=duration,
                          attributes={"distance_kind": "simulated_route", "traffic_known": False})
        return RouteItem(**item.model_dump(), provenance=Provenance(
            kind="simulated", provider="fixture-journey", observed_at=datetime.now(UTC),
            valid_until=datetime.now(UTC) + timedelta(minutes=10)))


class AmapRouteSource:
    def __init__(self, amap: Amap):
        self.amap = amap

    async def route(self, origin: Location, destination: Location) -> RouteItem | None:
        try:
            drive = await self.amap.driving(origin, destination)
        except ToolFailure:
            return None
        now = datetime.now(UTC)
        item = route_item(item_id=stable_id("journey-route", origin.longitude, origin.latitude,
                                            destination.longitude, destination.latitude),
                          label="DriveJourney路线", source="real", provider="amap",
                          domain="navigation", points=drive.points,
                          distance_m=drive.distance_m, duration_s=drive.duration_s,
                          attributes={"distance_kind": "driving_route", "traffic_known": False})
        return RouteItem(**item.model_dump(), provenance=Provenance(
            kind="real", provider="amap", observed_at=now, valid_until=now + timedelta(minutes=5),
            unknowns=("live_traffic",)))


def route_source_for(amap: Amap | None, *, live: bool) -> RouteSource:
    if live and amap is not None and amap.configured:
        return AmapRouteSource(amap)
    return MockRouteSource()


def resolver_for(amap: Amap | None, *, live: bool) -> PlaceResolver:
    if live and amap is not None and amap.configured:
        return AmapPlaceResolver(amap)
    return FixturePlaceResolver()


# ---------------------------------------------------------------------------
# Intent and result


@dataclass(frozen=True)
class StopIntent:
    query: str | None = None
    place: ResolvedPlace | None = None
    stop_id: str | None = None
    dwell_s: int = 0
    required: bool = True
    arrive_by: datetime | None = None
    depart_by: datetime | None = None
    charges: tuple[ChargingCandidate, ...] = ()


@dataclass(frozen=True)
class JourneyIntent:
    session_id: UUID
    origin_query: str | None
    destination_query: str | None
    depart_at: datetime
    arrive_by: datetime
    city: str | None = None
    origin: ResolvedPlace | None = None
    destination: ResolvedPlace | None = None
    stops: tuple[StopIntent, ...] = ()
    reserve_pct: float = 15.0
    fixed_order: bool = True
    plan_id: UUID | None = None


@dataclass(frozen=True)
class JourneyAdapterResult:
    status: Literal["planned", "needs_clarification", "unknown", "infeasible", "stale", "conflict"]
    explanation: str
    plan: JourneyPlan | None = None
    request: JourneyRequest | None = None
    candidates: tuple[PlaceItem, ...] = ()
    unknowns: tuple[str, ...] = ()


JOURNEY_QUERY = re.compile(
    r"^(?:请)?(?:带我|导航到|导航去|开车去|去|到|前往)(.+?)(?:[，,。；;]|$)")
TURN_TRIP_QUERY = re.compile(
    r"^(?:请|帮我)?(?:规划|安排|计划|做)(?:一下|一个)?(?:去|到|前往)"
    r"(?P<destination>[^，,。；;]{1,40}?)(?:的)?(?:行程|路线|出行)(?:吧)?$")
TURN_TRIP_MARKERS = ("行程", "补能", "续航", "电量", "到达时间", "停靠", "沿途", "安排去", "规划去")


def parse_turn_journey(query: str, *, session_id: UUID, now: datetime,
                       city: str | None = None) -> JourneyIntent | None:
    """Parse a *comprehensive* journey request from the normal assistant entry.

    Simple navigation ("导航到...") deliberately falls through to the normal
    navigation planner.  Questions, negations, conditions and compound actions
    also fall through rather than being guessed into a journey plan.
    """
    text = "".join(str(query).split())
    if not text or text.endswith(("？", "?")):
        return None
    if any(marker in text for marker in ("不", "别", "取消", "如果", "然后", "再查", "顺便")):
        return None
    if not any(marker in text for marker in TURN_TRIP_MARKERS):
        return None
    match = TURN_TRIP_QUERY.fullmatch(text)
    if match is None:
        # A natural "帮我安排一下去X的行程" variant; keep the destination clause explicit.
        match = re.fullmatch(r"^(?:请|帮我)?(?:安排|规划|计划)(?:一下)?去(?P<destination>[^，,。；;]{1,40}?)的?(?:行程|路线|出行)(?:吧)?$", text)
    if match is None:
        return None
    destination = match.group("destination").strip("，,。；; ")
    if not destination or len(destination) > 40:
        return None
    return JourneyIntent(
        session_id=session_id, origin_query=None, destination_query=destination,
        depart_at=now + timedelta(minutes=1),
        arrive_by=now + timedelta(hours=2),
        city=city, reserve_pct=15.0,
    )


def parse_user_intent(query: str, *, session_id: UUID, depart_at: datetime,
                      arrive_by: datetime, city: str | None = None,
                      reserve_pct: float = 15.0) -> JourneyIntent | None:
    """Parse only a complete destination clause; no guessed deadline/city.

    The caller supplies the authoritative departure/arrival window.  Complex
    phrases (multiple clauses, negations, questions) deliberately fall through
    to the normal planner instead of a regex guess.
    """
    text = "".join(str(query).split())
    if not text or text.endswith(("？", "?")):
        return None
    if any(marker in text for marker in ("不", "别", "取消", "如果", "明天", "然后")):
        return None
    match = JOURNEY_QUERY.fullmatch(text)
    if match is None:
        return None
    destination = match.group(1).strip("，,。；; ")
    if not destination or len(destination) > 40:
        return None
    return JourneyIntent(
        session_id=session_id, origin_query=None, destination_query=destination,
        depart_at=depart_at, arrive_by=arrive_by, city=city, reserve_pct=reserve_pct,
    )


def _position(place: ResolvedPlace, now: datetime) -> Position:
    return Position(point=place.location, source="simulator" if place.source == "mock" else "manual",
                    observed_at=now)


PRODUCT_TZ = timezone(timedelta(hours=8))


def _item_location(item) -> Location | None:
    location = getattr(item, "location", None)
    if isinstance(location, Location):
        return location
    attributes = getattr(item, "attributes", {}) or {}
    longitude, latitude = attributes.get("longitude"), attributes.get("latitude")
    if type(longitude) in (int, float) and type(latitude) in (int, float):
        return Location(longitude=float(longitude), latitude=float(latitude), crs="gcj02")
    return None


def stop_from_item(item, *, dwell_s: int = 0, required: bool = True,
                   arrive_by: datetime | None = None,
                   charges: tuple[ChargingCandidate, ...] = ()) -> StopIntent:
    """Build a cross-domain stop from a dining/parking/cinema/poi item.

    Only provider/result coordinates are used.  If an item has no coordinates the
    caller gets ``ValueError`` instead of a city-centre placeholder.
    """
    location = _item_location(item)
    if location is None:
        raise ValueError("item has no usable coordinates")
    label = str(getattr(item, "label", "地点"))
    item_id = str(getattr(item, "id", stable_id("item", label)))
    return StopIntent(
        place=ResolvedPlace(place_id=stable_id("cross-domain", item_id), label=label,
                            location=location, source=str(getattr(item, "source", "manual"))),
        dwell_s=dwell_s, required=required, arrive_by=arrive_by, charges=charges,
    )


def cinema_stop_from_item(item, *, required: bool = True) -> StopIntent:
    """Build a cinema stop whose arrival deadline is the show's arrival buffer."""
    attributes = getattr(item, "attributes", {}) or {}
    arrival_text = attributes.get("arrival_by")
    start_text, date_text = attributes.get("start_time"), attributes.get("date")
    arrival_by: datetime | None = None
    if isinstance(arrival_text, str) and isinstance(date_text, str):
        try:
            arrival_by = datetime.strptime(f"{date_text} {arrival_text}",
                                           "%Y-%m-%d %H:%M").replace(tzinfo=PRODUCT_TZ)
        except ValueError:
            arrival_by = None
    duration_min = attributes.get("duration_min")
    dwell = int(duration_min) * 60 if type(duration_min) is int else 0
    return stop_from_item(item, dwell_s=dwell, required=required, arrive_by=arrival_by)


def stops_from_items(items: Sequence[object], *, required: bool = True) -> tuple[StopIntent, ...]:
    stops: list[StopIntent] = []
    for item in items:
        stops.append(stop_from_item(item, required=required))
    return tuple(stops)


def _stop_spec(stop: StopIntent, place: ResolvedPlace, index: int) -> StopSpec:
    return StopSpec(
        stop_id=stop.stop_id or stable_id("stop", index, place.place_id),
        place_id=place.place_id,
        label=place.label, location=_position(place, datetime.now(UTC)),
        dwell_s=stop.dwell_s, required=stop.required, arrive_by=stop.arrive_by,
        depart_by=stop.depart_by, charges=stop.charges,
    )


def _latest_basis(hub: ScenarioHub, session_id: UUID):
    session = hub.runtime.sessions.get(session_id)
    book = hub.books.get(session_id)
    if session is None or book is None or book.latest is None:
        return None, None, "telemetry_unavailable"
    latest = book.latest
    if latest.vehicle_revision != session.vehicle.revision:
        return session, latest, "telemetry_stale"
    return session, latest, None


async def _resolve_one(resolver: PlaceResolver, query: str, city: str | None,
                       role: str) -> PlaceResolution:
    return await resolver.resolve(query, city, role)


async def _resolve_intent(intent: JourneyIntent, *, resolver: PlaceResolver,
                          telemetry: VehicleTelemetry | None,
                          now: datetime) -> tuple[ResolvedPlace | None, ResolvedPlace | None,
                                                  list[tuple[StopIntent, ResolvedPlace]],
                                                  JourneyAdapterResult | None]:
    # Origin: an explicit resolved/query place wins; otherwise the latest
    # authoritative position is the only accepted origin.
    if intent.origin is not None:
        origin = intent.origin
    elif intent.origin_query:
        resolution = await _resolve_one(resolver, intent.origin_query, intent.city, "出发地")
        if resolution.candidates:
            return None, None, [], JourneyAdapterResult(
                "needs_clarification", f"出发地“{intent.origin_query}”有多个候选，请明确地点。",
                candidates=resolution.candidates)
        if resolution.place is None:
            return None, None, [], JourneyAdapterResult("unknown", "无法解析出发地，未生成路线。")
        origin = resolution.place
    elif telemetry is not None and telemetry.position is not None:
        point = telemetry.position
        origin = ResolvedPlace(place_id=stable_id("current-position", point.point.longitude,
                                                  point.point.latitude),
                               label="当前位置", location=point.point, source="current_position")
    else:
        return None, None, [], JourneyAdapterResult("unknown", "缺少可信当前位置，不能生成行程。")

    if intent.destination is not None:
        destination = intent.destination
    elif intent.destination_query:
        resolution = await _resolve_one(resolver, intent.destination_query, intent.city, "目的地")
        if resolution.candidates:
            return origin, None, [], JourneyAdapterResult(
                "needs_clarification", f"目的地“{intent.destination_query}”有多个候选，请确认。",
                candidates=resolution.candidates)
        if resolution.place is None:
            return origin, None, [], JourneyAdapterResult("unknown", "无法解析目的地，未生成路线。")
        destination = resolution.place
    else:
        return origin, None, [], JourneyAdapterResult("unknown", "缺少目的地，不能生成行程。")

    stops: list[tuple[StopIntent, ResolvedPlace]] = []
    for index, stop in enumerate(intent.stops):
        if stop.place is not None:
            stop_place = stop.place
        elif stop.query:
            resolution = await _resolve_one(resolver, stop.query, intent.city, f"停靠点{index + 1}")
            if resolution.candidates:
                return origin, destination, stops, JourneyAdapterResult(
                    "needs_clarification", f"停靠点“{stop.query}”有多个候选，请确认。",
                    candidates=resolution.candidates)
            if resolution.place is None:
                return origin, destination, stops, JourneyAdapterResult(
                    "unknown", f"无法解析停靠点“{stop.query}”，未生成路线。")
            stop_place = resolution.place
        else:
            return origin, destination, stops, JourneyAdapterResult(
                "unknown", f"停靠点{index + 1}没有目标。")
        stops.append((stop, stop_place))
    return origin, destination, stops, None


async def _fetch_routes(origin: Location, targets: Sequence[Location],
                        source: RouteSource) -> list[RouteItem] | None:
    routes: list[RouteItem] = []
    current = origin
    for target in targets:
        route = await source.route(current, target)
        if route is None:
            return None
        routes.append(route)
        current = target
    return routes


async def plan_intent(hub: ScenarioHub, intent: JourneyIntent, *,
                      resolver: PlaceResolver | None = None,
                      route_source: RouteSource | None = None,
                      publish: bool = True,
                      lifecycle_epoch: int | None = None) -> JourneyAdapterResult:
    """Resolve, plan and (optionally) publish one user journey intent.

    ``publish=False`` is for previews and tests only; production callers publish
    through the same function so plan/edit identity remains atomic.  The
    lifecycle epoch is captured *before* any asynchronous route/place call so a
    cancellation that happens while a route is in flight cannot be bypassed.
    """
    session, latest, error = _latest_basis(hub, intent.session_id)
    if error:
        return JourneyAdapterResult("stale" if error == "telemetry_stale" else "unknown",
                                    "没有与当前车辆版本匹配的新鲜遥测，不能规划行程。" if error == "telemetry_stale"
                                    else "尚无遥测，不能规划行程。")
    assert session is not None and latest is not None
    epoch = session.journey_epoch if lifecycle_epoch is None else lifecycle_epoch
    live = hub.runtime.settings.mode == Mode.LIVE
    resolver = resolver or FixturePlaceResolver()
    route_source = route_source or MockRouteSource()
    if live and isinstance(resolver, FixturePlaceResolver):
        return JourneyAdapterResult("unknown", "live 模式没有可用的真实地点解析器，未生成模拟路线。")
    if live and isinstance(route_source, MockRouteSource):
        return JourneyAdapterResult("unknown", "live 模式没有可用的真实路线源，未生成模拟路线。")
    now = hub.clock()
    telemetry = latest.telemetry
    origin, destination, resolved_stops, clarification = await _resolve_intent(
        intent, resolver=resolver, telemetry=telemetry, now=now)
    if clarification:
        return clarification
    assert origin is not None and destination is not None
    try:
        specs = [_stop_spec(stop, place, index) for index, (stop, place) in enumerate(resolved_stops)]
        if not intent.fixed_order:
            # Keep the pre-fetched route sequence in exactly the order the
            # deterministic flexible planner will use.
            specs.sort(key=lambda spec: (
                haversine_m(origin.location, spec.location.point), spec.stop_id))
        request = JourneyRequest(
            session_id=intent.session_id, vehicle=session.vehicle, telemetry=telemetry,
            telemetry_sequence=latest.sequence, origin=_position(origin, now),
            destination=_position(destination, now), depart_at=intent.depart_at,
            arrive_by=intent.arrive_by, stops=tuple(specs), reserve_pct=intent.reserve_pct,
            fixed_order=intent.fixed_order, now=now,
        )
    except (ValueError, JourneyInputError) as exc:
        return JourneyAdapterResult("unknown", f"行程参数不符合约束：{exc}")
    targets = [spec.location.point for spec in specs] + [destination.location]
    routes = await _fetch_routes(origin.location, targets, route_source)
    if routes is None:
        return JourneyAdapterResult("unknown", "地图未返回完整路线，未生成虚构路线。")

    # ``plan_journey`` asks for the successive legs in declaration order; the
    # pre-fetched sequence is consumed exactly once so provider failure cannot be
    # hidden by coordinate equality or a fallback route.
    sequence = iter(routes)

    def next_route(_origin: Location, _destination: Location) -> RouteItem | None:
        try:
            return next(sequence)
        except StopIteration:
            return None

    try:
        result = plan_journey(request, next_route)
    except ValueError as exc:
        # A frozen-contract evidence mismatch must become an honest unknown,
        # never an HTTP 500 or a fabricated verified plan.
        return JourneyAdapterResult("unknown", f"路线逐段证据无法通过校验：{exc}")
    plan = result.plan
    if plan is not None and intent.plan_id is not None:
        plan = plan.model_copy(update={"plan_id": intent.plan_id})
    if plan is not None:
        plan = plan.model_copy(update={"lifecycle_epoch": epoch})
    if plan is not None and publish:
        try:
            await hub.set_journey(plan)
        except ScenarioError as exc:
            code = str(exc)
            return JourneyAdapterResult("stale" if code == "stale_state" else "conflict",
                                        "行程依据已变化，未发布旧计划。", plan=plan, request=request)
    if plan is not None and plan.selected_id is None and any(
            candidate.status == "infeasible" for candidate in plan.candidates):
        status = "infeasible"
    elif result.status == "planned":
        status = "planned"
    elif result.status == "infeasible":
        status = "infeasible"
    else:
        status = "unknown"
    return JourneyAdapterResult(status, result.explanation, plan=plan, request=request,
                                unknowns=tuple(item.code for item in result.unknowns))


async def plan_edit(hub: ScenarioHub, edit: JourneyEdit, *,
                    resolver: PlaceResolver | None = None,
                    route_source: RouteSource | None = None,
                    publish: bool = True) -> JourneyAdapterResult:
    """Replan an existing journey while preserving its plan_id and edit identity."""
    session, latest, error = _latest_basis(hub, edit.session_id)
    if error:
        return JourneyAdapterResult("stale" if error == "telemetry_stale" else "unknown",
                                    "行程依据已过期，不能发布修订。")
    assert session is not None and latest is not None
    old = session.journey
    if old is None or old.plan_id != edit.plan_id:
        return JourneyAdapterResult("conflict", "当前行程已变化，修订不能应用。")
    epoch = session.journey_epoch
    live = hub.runtime.settings.mode == Mode.LIVE
    resolver = resolver or FixturePlaceResolver()
    route_source = route_source or MockRouteSource()
    if live and isinstance(resolver, FixturePlaceResolver):
        return JourneyAdapterResult("unknown", "live 模式没有可用的真实地点解析器，未生成模拟路线。")
    if live and isinstance(route_source, MockRouteSource):
        return JourneyAdapterResult("unknown", "live 模式没有可用的真实路线源，未生成模拟路线。")
    try:
        if session.journey_edit is None:
            hub.stage_journey_edit(session, edit)
        elif session.journey_edit.request_id != edit.request_id:
            return JourneyAdapterResult("conflict", "已有另一条行程修订在等待重算。")
        elif session.journey_edit != edit:
            return JourneyAdapterResult("conflict", "行程修订内容已变化，请重新提交。")
    except ScenarioError as exc:
        return JourneyAdapterResult("conflict", f"行程修订已失效：{exc}")
    now = hub.clock()
    resolver = resolver or FixturePlaceResolver()
    route_source = route_source or MockRouteSource()
    resolved_destination: ResolvedPlace | None = None
    if edit.destination_query is not None:
        resolution = await _resolve_one(resolver, edit.destination_query, None, "目的地")
        if resolution.candidates:
            return JourneyAdapterResult("needs_clarification", "修改后的目的地有多个候选，请确认。",
                                        candidates=resolution.candidates)
        if resolution.place is None:
            return JourneyAdapterResult("unknown", "无法解析修改后的目的地。")
        resolved_destination = resolution.place
    elif edit.destination is not None:
        resolved_destination = ResolvedPlace(
            place_id=stable_id("edit-destination", edit.destination.longitude, edit.destination.latitude),
            label="修改后的目的地", location=edit.destination, source="manual")
    else:
        selected = next((candidate for candidate in old.candidates
                         if candidate.route.id == old.selected_id), None)
        geometry = selected.route.geometry if selected else old.candidates[0].route.geometry
        last = geometry.points[-1]
        resolved_destination = ResolvedPlace(
            place_id=stable_id("edit-destination", last.longitude, last.latitude),
            label="当前目的地",
            location=Location(longitude=last.longitude, latitude=last.latitude, crs=geometry.crs),
            source="manual")

    if edit.stops is not None:
        stop_specs: list[StopIntent] = []
        for index, stop in enumerate(edit.stops):
            stop_specs.append(StopIntent(
                place=ResolvedPlace(place_id=stop.place_id, label=str(stop.stop_id or stop.place_id),
                                    location=stop.location.point, source="manual"),
                stop_id=stop.stop_id or stable_id("edit-stop", index, stop.place_id),
                dwell_s=stop.dwell_s, required=bool(stop.required),
                arrive_by=stop.arrive_by, depart_by=stop.depart_by))
        stops = tuple(stop_specs)
    else:
        stops = tuple(StopIntent(
            place=ResolvedPlace(place_id=stop.place_id, label=str(stop.stop_id or stop.place_id),
                                location=stop.location.point, source="manual"),
            stop_id=stop.stop_id or stable_id("old-stop", index, stop.place_id),
            dwell_s=stop.dwell_s, required=bool(stop.required),
            arrive_by=stop.arrive_by, depart_by=stop.depart_by)
            for index, stop in enumerate(old.stops))
    required = edit.required_stops if edit.required_stops is not None else old.required_stops
    # The frozen edit contract carries required order separately; mark exactly
    # those stop instances required while keeping the edit stop list.
    marked = tuple(StopIntent(
        query=stop.query, place=stop.place, stop_id=stop.stop_id, dwell_s=stop.dwell_s,
        required=stop.stop_id in required,
        arrive_by=stop.arrive_by, depart_by=stop.depart_by, charges=stop.charges)
        for stop in stops)
    intent = JourneyIntent(
        session_id=edit.session_id, origin_query=None, destination_query=None,
        destination=resolved_destination, depart_at=now, arrive_by=edit.arrive_by or old.arrive_by,
        city=None, stops=marked, reserve_pct=old.reserve_pct,
        fixed_order=old.stop_order == "fixed", plan_id=old.plan_id,
    )
    result = await plan_intent(hub, intent, resolver=resolver, route_source=route_source,
                               publish=False, lifecycle_epoch=epoch)
    if result.plan is None:
        return result
    if publish and result.status == "planned":
        try:
            await hub.set_journey(result.plan, edit_id=edit.request_id,
                                  resolved=resolved_destination.location if resolved_destination else None)
        except ScenarioError as exc:
            code = str(exc)
            return JourneyAdapterResult("conflict" if code == "journey_edit_conflict" else "stale",
                                        "修订依据已变化，未发布新计划。", plan=result.plan,
                                        request=result.request)
    return result
