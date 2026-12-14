"""Navigation domain tools (DSH S3/S4, F2/F3 W05).

Live mode queries AMap POI search and driving directions with the server-side
Web key. Development and contest modes answer from the self-authored
``navigation.json`` fixture and are labelled ``source="mock"``. Every value is
code-computed, coordinates from AMap stay GCJ-02, and no tool touches the
simulated vehicle state.

Semantics that the caller must be able to rely on:

* **Provenance** - every result and structured item carries ``Provenance`` with
  kind/provider/observed_at/valid_until/degraded/unknowns. Live data uses the
  provider response time and a short freshness window (routes go stale faster
  than places); simulated data is never presented as live and keeps live
  traffic/open-hours/driving-distance as explicit unknowns.
* **Distance kind** - a POI ``distance_m`` is the provider place-reference
  distance; only the route item's ``distance_m`` is the AMap *driving route*
  distance. Route items expose ``distance_kind``/``duration_kind`` and both are
  described in the user text so the two are never conflated.
* **Location source** - route items expose ``origin_source`` /
  ``destination_source`` (simulated / fixture / amap POI / amap geocode /
  verified UI target). Live mode never invents a current position: without an
  explicit origin it returns an honest ``origin_required`` result.
* **Disambiguation** - ambiguous, multi-result or same-name destinations and
  origins are never guessed. The tool returns the explicit candidate items in a
  clarification result (``navigation_place_ambiguous``) that the interface can
  resolve, or the legacy ``route_destination_required`` failure when no name is
  supplied at all.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import Field

from drivemind.config import Settings
from drivemind.contracts import (
    Domain,
    Location,
    Mode,
    PlaceItem,
    Provenance,
    Source,
    ToolResult,
    Wire,
)
from drivemind.core.registry import Registry, Tool, ToolFailure
from drivemind.core.state import ToolContext
from drivemind.core.navigation_state import NavigationState

from .amap import Amap, Drive, Poi, with_amap
from .common import (
    ATTRIBUTE_DOMAIN,
    business,
    empty_result,
    fmt_distance,
    fmt_duration,
    gcj_location,
    limited,
    place_item,
    result,
    route_item,
    simulated_origin,
    simulated_route,
    sorted_items,
    stable_id,
)
from .fixtures import city_location, fixture_items, normalize_city

PROVIDER = "fixture-navigation"
LIVE_PROVIDER = "amap"
DOMAIN = Domain.NAVIGATION.value
MOCK_CATALOG_VERSION = "w05-mock-1"
# UI targets resolved by the runtime may reference a location from any place domain.
TARGET_DOMAINS = frozenset({"navigation", "dining", "energy", "parking"})
TARGET_KINDS = frozenset({"poi", "dining"})
#: Freshness policies for provider data (not provider update guarantees):
#: a driving estimate is only used as "current" for a few minutes, while stable
#: place metadata is kept a little longer.
ROUTE_FRESHNESS = timedelta(minutes=5)
POI_FRESHNESS = timedelta(minutes=30)
MAX_CANDIDATES = 5
#: Single-character fuzzy matches are useful for keyword search but never a
#: trustworthy route endpoint (they caused cross-city "上海站" style mistakes).
_WEAK_RANK = 3
LIVE_POI_UNKNOWNS = ("driving_distance_m", "live_traffic", "open_hours")
MOCK_POI_UNKNOWNS = ("live_provider_data", "driving_distance_m", "live_traffic", "open_hours")
LIVE_ROUTE_UNKNOWNS = ("live_traffic", "tolls", "restrictions")
MOCK_ROUTE_UNKNOWNS = ("live_provider_data", "live_traffic", "tolls", "restrictions")


class NavigationQuery(Wire):
    keywords: str = Field(min_length=1, max_length=40)
    city: str | None = Field(default=None, min_length=1, max_length=30)
    sort_by: Literal["distance", "rating"] | None = None
    limit: int = Field(default=5, ge=1, le=10, strict=True)


class NavigationRoute(Wire):
    destination: str | None = Field(default=None, min_length=1, max_length=60)
    city: str | None = Field(default=None, min_length=1, max_length=30)
    origin: str | None = Field(default=None, min_length=1, max_length=60)
    item_id: str | None = Field(default=None, min_length=1, max_length=64)
    # Additive deterministic follow-up fields.  Existing callers that omit them
    # keep the original single-route planning behaviour.
    selection: Literal["list", "fastest", "shortest", "fewest_tolls", "no_highway",
                       "avoid_congestion", "index", "first", "previous"] | None = None
    route_index: int | None = Field(default=None, ge=1, le=5)


@dataclass(frozen=True)
class _Place:
    """A resolved route endpoint with an explicit, non-invented source."""

    location: Location
    label: str
    source: str
    simulated: bool


@dataclass(frozen=True)
class _Candidates:
    """An unresolved endpoint: the caller must choose one of the real candidates."""

    query: str
    role: str
    code: str
    items: tuple[PlaceItem, ...]


def _dedupe(values: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(value for value in values if value))


def _provenance(source: Source | str, *, ttl: timedelta, degraded: bool = False,
                unknowns: tuple[str, ...] = ()) -> Provenance:
    real = source == "real"
    observed = datetime.now(UTC)
    return Provenance(
        kind="real" if real else "simulated",
        provider=LIVE_PROVIDER if real else PROVIDER,
        observed_at=observed,
        valid_until=observed + ttl,
        degraded=degraded,
        unknowns=_dedupe(unknowns),
    )


def _tag_result(value: ToolResult, provenance: Provenance) -> ToolResult:
    return ToolResult.model_validate({**value.model_dump(), "provenance": provenance})


def _tag_item(item, provenance: Provenance):  # type: ignore[no-untyped-def]
    return type(item).model_validate({**item.model_dump(), "provenance": provenance})


def _haystack(row: dict, fields: tuple[str, ...]) -> str:
    parts: list[str] = []
    for name in fields:
        value = row.get(name)
        if isinstance(value, list):
            parts.extend(str(entry) for entry in value)
        elif value is not None:
            parts.append(str(value))
    return " ".join(parts)


def _matches(row: dict, query: str, fields: tuple[str, ...] = ("id", "label", "address", "tags")) -> bool:
    """Fixture matching: the full keyword or any single keyword character."""
    text = _haystack(row, fields)
    return query in text or any(char in text for char in query if not char.isspace())


def _match_rank(row: dict, query: str) -> int | None:
    """Rank how well a fixture row matches a place name; lower is better."""
    label = str(row.get("label", ""))
    if query == label:
        return 0
    if query in label:
        return 1
    if query in _haystack(row, ("address", "tags")):
        return 2
    if _matches(row, query):
        return 3
    return None


def _fixture_attributes(row: dict) -> dict[str, object]:
    tags = row.get("tags")
    return {
        "city": row.get("city"),
        "distance_m": row.get("distance_m"),
        "distance_kind": "provider_place_distance",
        "rating": row.get("rating"),
        "price_cny": row.get("price_cny"),
        "typecode": row.get("typecode"),
        "tags": "、".join(str(entry) for entry in tags) if isinstance(tags, list) else None,
        "catalog_version": MOCK_CATALOG_VERSION,
    }


def _amap_attributes(poi: Poi) -> dict[str, object]:
    """Only the fields the provider actually returned; nothing is invented."""
    return {
        "distance_m": poi.distance_m,
        "rating": poi.rating,
        "price_cny": poi.cost,
        "typecode": poi.typecode or None,
    }


def _mock_place_item(row: dict, *, degraded: bool = False) -> PlaceItem:
    provenance = _provenance("mock", ttl=POI_FRESHNESS, degraded=degraded,
                             unknowns=MOCK_POI_UNKNOWNS)
    return place_item(
        item_id=stable_id(row["id"]),
        label=str(row["label"]),
        source="mock",
        provider=PROVIDER,
        domain=DOMAIN,
        longitude=float(row["longitude"]),
        latitude=float(row["latitude"]),
        address=str(row.get("address") or "") or None,
        attributes=_fixture_attributes(row),
        provenance=provenance,
    )


def _real_place_item(poi: Poi) -> PlaceItem:
    provenance = _provenance("real", ttl=POI_FRESHNESS, unknowns=LIVE_POI_UNKNOWNS)
    return place_item(
        item_id=stable_id("amap", poi.id),
        label=poi.name,
        source="real",
        provider=LIVE_PROVIDER,
        domain=DOMAIN,
        longitude=poi.location.longitude,
        latitude=poi.location.latitude,
        crs=poi.location.crs,
        address=poi.address,
        attributes=_amap_attributes(poi),
        provenance=provenance,
    )


def _poi_result(items, keywords: str, *, source: Source, degraded: bool = False,
                detail: str | None = None) -> ToolResult:
    provenance = _provenance(source, ttl=POI_FRESHNESS, degraded=degraded,
                             unknowns=LIVE_POI_UNKNOWNS if source == "real" else MOCK_POI_UNKNOWNS)
    noun = "模拟地点" if source == "mock" else "地点"
    if not items:
        value = empty_result(source=source, title="周边地点",
                             text=f"未找到与“{keywords}”相关的{noun}。",
                             degraded=degraded, detail=detail)
        return _tag_result(value, provenance)
    text = "、".join(_place_line(item) for item in items)
    message = (f"找到 {len(items)} 个{noun}：{text}。"
               "距离为地点参考距离，非驾车路线距离。")
    if source == "mock":
        message += "模拟数据，非实时。"
    if degraded:
        message += f"实时地点不可用（{detail or 'amap_unavailable'}），已降级展示模拟地点，可稍后重试。"
    labels = [item.label for item in items]
    if len(set(labels)) != len(labels):
        message += "存在同名地点，请按地址和坐标确认。"
    value = result(source=source, title="周边地点", text=message, items=items,
                   degraded=degraded, detail=detail)
    return _tag_result(value, provenance)


def _place_line(item: PlaceItem) -> str:
    distance = item.attributes.get("distance_m")
    if type(distance) in (int, float):
        return f"{item.label}（{fmt_distance(int(distance))}）"
    return item.label


def _mock_poi(args: NavigationQuery, reason: str | None) -> ToolResult:
    keywords = args.keywords.strip()
    city = normalize_city(args.city) if args.city else None
    selected: list[PlaceItem] = []
    for row in fixture_items("navigation"):
        if city is not None and normalize_city(str(row.get("city", ""))) != city:
            continue
        if not _matches(row, keywords):
            continue
        selected.append(_mock_place_item(row, degraded=reason is not None))
    ordered = sorted_items(selected, args.sort_by)
    shown = limited(ordered, args.limit)
    return _poi_result(shown, keywords, source="mock", degraded=reason is not None, detail=reason)


async def _navigation_poi(settings: Settings, amap: Amap, args: NavigationQuery) -> ToolResult:
    async def real() -> ToolResult:
        try:
            pois = await amap.text_search(args.keywords, city=args.city, limit=10)
        except ToolFailure as exc:
            if str(exc) != "amap_no_results":
                raise
            return _poi_result((), args.keywords, source="real")
        items = [_real_place_item(poi) for poi in pois]
        ordered = sorted_items(items, args.sort_by)
        return _poi_result(limited(ordered, args.limit), args.keywords, source="real")

    return await with_amap(settings, amap, real, lambda reason: _mock_poi(args, reason))


def _route_target(context: ToolContext, args: NavigationRoute) -> tuple[Location, str] | None:
    """Resolve a runtime-verified UI target, honouring item IDs supplied by the model."""
    target = context.ui_target
    if target is not None:
        item = target.item
        if (item is None or not isinstance(item, PlaceItem) or item.kind not in TARGET_KINDS
                or item.attributes.get(ATTRIBUTE_DOMAIN) not in TARGET_DOMAINS):
            raise ToolFailure("ui_target_invalid")
        if args.item_id is not None and item.id != args.item_id:
            raise ToolFailure("ui_target_invalid")
        return item.location, item.label
    if args.item_id is not None:
        # A bare item ID is never trusted without the server-resolved target.
        raise ToolFailure("ui_target_invalid")
    if args.destination is None:
        raise ToolFailure("route_destination_required")
    return None


def _fixture_endpoint(query: str, city: str | None, role: str, code: str) -> _Place | _Candidates | None:
    """Resolve a fixture endpoint; same-name/partial matches become candidates."""
    wanted = normalize_city(city) if city else None
    matches: list[tuple[int, dict]] = []
    for row in fixture_items("navigation"):
        if wanted is not None and normalize_city(str(row.get("city", ""))) != wanted:
            continue
        rank = _match_rank(row, query)
        if rank is None or rank >= _WEAK_RANK:
            continue
        matches.append((rank, row))
    if not matches:
        return None
    best_rank = min(rank for rank, _ in matches)
    best = [row for rank, row in matches if rank == best_rank]
    if len(best) == 1:
        row = best[0]
        return _Place(
            location=gcj_location(float(row["longitude"]), float(row["latitude"])),
            label=str(row["label"]),
            source="fixture",
            simulated=False,
        )
    return _Candidates(
        query=query, role=role, code=code,
        items=tuple(_mock_place_item(row) for row in best[:MAX_CANDIDATES]),
    )


def _mock_origin(args: NavigationRoute) -> _Place | _Candidates:
    city = normalize_city(args.city)
    if args.origin:
        query = args.origin.strip()
        found = _fixture_endpoint(query, args.city, "出发地", "origin")
        if found is not None:
            return found
        return _Place(simulated_origin(city), query, "simulated", True)
    return _Place(simulated_origin(city), f"{city}市区", "simulated", True)


def _mock_destination(args: NavigationRoute) -> _Place | _Candidates:
    assert args.destination is not None
    query = args.destination.strip()
    found = _fixture_endpoint(query, args.city, "目的地", "destination")
    if found is not None:
        return found
    # No fixture match: an explicitly simulated destination at the city centre.
    return _Place(city_location(args.city), query, "simulated", True)


def _normal_name(text: object) -> str:
    value = "".join(str(text).split()).removesuffix("市").casefold()
    # AMap mixes full-width and half-width brackets for company/campus names;
    # punctuation never changes place identity for this exact-match check.
    for char in "()（）[]【】·-—_/\\,，.。":
        value = value.replace(char, "")
    return value


def _real_endpoint(pois: tuple[Poi, ...], query: str, role: str, code: str) -> _Place | _Candidates:
    """Prefer a unique exact-name POI; otherwise expose the candidates."""
    exact = [poi for poi in pois if _normal_name(poi.name) == _normal_name(query)]
    pool = exact or list(pois)
    if len(pool) == 1:
        poi = pool[0]
        return _Place(poi.location, poi.name, "amap_poi", False)
    return _Candidates(
        query=query, role=role, code=code,
        items=tuple(_real_place_item(poi) for poi in pool[:MAX_CANDIDATES]),
    )


async def _real_origin(amap: Amap, args: NavigationRoute) -> _Place | _Candidates:
    assert args.origin is not None
    try:
        pois = await amap.text_search(args.origin, city=args.city, limit=10)
    except ToolFailure as exc:
        if str(exc) != "amap_no_results":
            raise
        point = await amap.geocode_city(args.origin)
        return _Place(point.location, point.name, "amap_geocode", False)
    return _real_endpoint(pois, args.origin.strip(), "出发地", "origin")


def _ambiguous_result(candidates: _Candidates, *, source: Source,
                      degraded: bool = False) -> ToolResult:
    """Return the explicit candidates instead of guessing one of them."""
    labels: list[str] = []
    for item in candidates.items:
        labels.append(f"{item.label}（{item.address}）" if item.address else item.label)
    text = (f"“{candidates.query}”匹配到多个可能的{candidates.role}：{'、'.join(labels)}。"
            "请确认具体地点后再规划路线。")
    if source == "mock":
        text += "（模拟数据，非实时。）"
    if degraded:
        text += "（实时数据不可用，当前候选为模拟数据，可稍后重试。）"
    unknowns = (("route", "live_provider_data", "live_traffic") if source == "mock"
                else ("route", "live_traffic"))
    provenance = _provenance(source, ttl=POI_FRESHNESS, degraded=degraded, unknowns=unknowns)
    return ToolResult(
        source=source, title="导航地点待确认", text=text, provenance=provenance,
        degraded=degraded, detail=f"{candidates.code}_ambiguous",
        data=business(*candidates.items),
    )


def _route_text(*, origin_label: str, destination_label: str, distance_m: int, duration_s: int,
                simulated: bool, origin_simulated: bool, destination_simulated: bool,
                origin_city_centre: bool, reason: str | None) -> str:
    markers = []
    if origin_simulated:
        markers.append("模拟起点")
    if destination_simulated:
        markers.append("模拟目的地")
    if origin_city_centre:
        markers.append("起点为城市中心")
    prefix = "模拟路线" if simulated else "路线"
    if markers:
        prefix += "（" + "、".join(markers) + "）"
    text = (f"{prefix}：从{origin_label}到{destination_label}，"
            f"驾车路线全程{fmt_distance(distance_m)}，预计{fmt_duration(duration_s)}。")
    if simulated:
        text += "模拟路线不代表真实路况。"
        if reason is not None:
            text += f"实时路线不可用（{reason}），已降级展示模拟路线，可稍后重试。"
    return text


def _route_attributes(*, destination_label: str, origin_label: str, origin_simulated: bool,
                      destination_simulated: bool, origin_source: str, destination_source: str,
                      source: Source, route_index: int, route_count: int,
                      selected: bool, recommended: bool, fastest: bool, shortest: bool,
                      fewest_tolls: bool, drive: Drive | None) -> dict[str, object]:
    """Wire-safe route metadata, staying under the contract's 24-attribute cap."""
    attributes: dict[str, object] = {
        "destination": destination_label,
        "origin": origin_label,
        "origin_simulated": origin_simulated,
        "destination_simulated": destination_simulated,
        "origin_source": origin_source,
        "destination_source": destination_source,
        "distance_kind": "driving_route" if source == "real" else "simulated_route",
        "duration_kind": "provider_estimate" if source == "real" else "simulated",
        "traffic_known": False,
        "route_index": route_index,
        "route_count": route_count,
        "selected": selected,
        "recommended": recommended,
        "fastest": fastest,
        "shortest": shortest,
        "fewest_tolls": fewest_tolls,
    }
    if source == "mock":
        attributes["catalog_version"] = MOCK_CATALOG_VERSION
    if drive is not None:
        if drive.strategy:
            attributes["provider_strategy"] = drive.strategy[:80]
        if drive.tolls_m is not None:
            attributes["tolls_cny"] = drive.tolls_m
        if drive.toll_distance_m is not None:
            attributes["toll_distance_m"] = drive.toll_distance_m
        if drive.traffic_lights is not None:
            attributes["traffic_lights"] = drive.traffic_lights
        if drive.roads:
            attributes["roads"] = "、".join(drive.roads)[:240]
        if drive.uses_highway is not None and source == "real":
            # Derived from provider step text, not a client-side guess; the
            # companion flag makes the inference explicit on the wire.
            attributes["no_highway"] = not drive.uses_highway
            attributes["no_highway_inferred"] = True
    return attributes


def _route_result(*, destination_label: str, origin_label: str, origin_simulated: bool,
                  destination_simulated: bool, origin_city_centre: bool, origin_source: str,
                  destination_source: str, points, distance_m: int, duration_s: int,
                  source: Source, provider: str, reason: str | None = None,
                  drive: Drive | None = None, selected: bool = True,
                  single_provider_route: bool = False) -> ToolResult:
    """Backward-compatible single-route result.

    The text and item shape for one route are intentionally unchanged; extra
    route metadata is additive so existing callers keep working.
    """
    degraded = reason is not None
    provenance = _provenance(
        source, ttl=ROUTE_FRESHNESS, degraded=degraded,
        unknowns=LIVE_ROUTE_UNKNOWNS if source == "real" else MOCK_ROUTE_UNKNOWNS,
    )
    attributes = _route_attributes(
        destination_label=destination_label, origin_label=origin_label,
        origin_simulated=origin_simulated, destination_simulated=destination_simulated,
        origin_source=origin_source, destination_source=destination_source,
        source=source, route_index=1, route_count=1, selected=selected,
        recommended=True, fastest=True, shortest=True, fewest_tolls=True, drive=drive,
    )
    item = route_item(
        item_id=stable_id("route", destination_label),
        label=f"前往{destination_label}",
        source=source,
        provider=provider,
        domain=DOMAIN,
        points=points,
        distance_m=distance_m,
        duration_s=duration_s,
        attributes=attributes,
    )
    item = _tag_item(item, provenance)
    text = _route_text(
        origin_label=origin_label, destination_label=destination_label, distance_m=distance_m,
        duration_s=duration_s, simulated=source == "mock", origin_simulated=origin_simulated,
        destination_simulated=destination_simulated, origin_city_centre=origin_city_centre,
        reason=reason,
    )
    if single_provider_route and source == "real":
        text += "高德本次仅返回1条路线，未编造其他备选路线。"
    if source == "real" and drive is not None and drive.uses_highway is False:
        text += "“不走高速”仅依据高德返回的步骤文本推断，不是绝对保证。"
    value = result(source=source, title="导航路线", text=text, items=(item,),
                   degraded=degraded, detail=reason)
    return _tag_result(value, provenance)


def _route_tags(index: int, *, fastest: bool, shortest: bool, fewest_tolls: bool,
                recommended: bool) -> list[str]:
    tags: list[str] = []
    if recommended:
        tags.append("推荐")
    if fastest:
        tags.append("最快")
    if shortest:
        tags.append("最短")
    if fewest_tolls:
        tags.append("少收费")
    return tags or ["备选"]


def _route_line(item, *, anonymous: bool = False) -> str:
    distance = fmt_distance(item.distance_m)
    duration = fmt_duration(item.duration_s)
    index = int(item.attributes.get("route_index", 1))
    label = f"路线{index}" if anonymous else item.label
    tolls = item.attributes.get("tolls_cny")
    toll_text = ""
    if type(tolls) is int:
        toll_text = f"，收费{max(0, tolls)}元"
    return f"{label}（{distance}，约{duration}{toll_text}）"


def _with_selected(item, selected: bool):
    attributes = {**item.attributes, "selected": selected}
    return type(item).model_validate({**item.model_dump(), "attributes": attributes})


def navigation_state_from_result(result: ToolResult,
                                 *, updated_at: datetime | None = None) -> NavigationState | None:
    """Rebuild per-session navigation state from a route tool result.

    Route items carry only wire-safe scalars; the origin/destination coordinates
    are the first/last geometry points, which are exactly the resolved endpoints
    used for the provider request.
    """
    if result.data is None:
        return None
    routes = [item for item in result.data.items if item.kind == "route"]
    if not routes:
        return None
    first = routes[0]
    geometry = first.geometry
    if geometry.crs != "gcj02" or len(geometry.points) < 2:
        return None
    origin = Location(longitude=geometry.points[0].longitude,
                      latitude=geometry.points[0].latitude, crs="gcj02")
    destination = Location(longitude=geometry.points[-1].longitude,
                           latitude=geometry.points[-1].latitude, crs="gcj02")
    selected_index = 0
    for index, item in enumerate(routes):
        if item.attributes.get("selected") is True:
            selected_index = index
            break
    attributes = first.attributes
    return NavigationState(
        origin_label=str(attributes.get("origin") or ""),
        destination_label=str(attributes.get("destination") or ""),
        origin=origin,
        destination=destination,
        candidates=tuple(routes),
        selected_id=routes[selected_index].id,
        selected_index=selected_index,
        source=result.source,
        updated_at=updated_at or datetime.now(UTC),
        strategy=(str(attributes["provider_strategy"])
                  if attributes.get("provider_strategy") is not None else None),
    )


async def _replan_navigation(state: NavigationState, settings: Settings, amap: Amap,
                             strategy: int, note: str) -> ToolResult | None:
    """One deterministic provider replan for an explicit route preference."""
    if (settings.mode != Mode.LIVE or not amap.configured or state.source != "real"
            or state.origin is None or state.destination is None):
        return None
    try:
        drives = await amap.driving_multi(state.origin, state.destination, strategy=strategy)
    except ToolFailure:
        return None
    value = _multi_route_result(
        destination_label=state.destination_label, origin_label=state.origin_label,
        origin_simulated=False, destination_simulated=False, origin_city_centre=False,
        origin_source="state", destination_source="state", drives=drives,
        source="real", provider=LIVE_PROVIDER,
    )
    return value.model_copy(update={"text": note + " " + value.text})


async def _select_navigation_route(context: ToolContext, settings: Settings, amap: Amap,
                                   args: NavigationRoute) -> ToolResult:
    state = context.session.navigation
    if state is None or not state.candidates:
        return ToolResult(source="real", title="导航路线",
                          text="当前没有可比较的导航候选路线，请先告诉我要去哪里。")
    candidates = list(state.candidates)
    selection = args.selection or ("index" if args.route_index is not None else "list")
    selected_index = state.selected_index
    limitation = ""
    caveat = ""

    if selection == "index":
        if args.route_index is None:
            return ToolResult(source=state.source, title="导航路线",
                              text="请说明要选择第几条路线。")
        selected_index = args.route_index - 1
        if not 0 <= selected_index < len(candidates):
            return ToolResult(source=state.source, title="导航路线",
                              text=f"当前只有{len(candidates)}条候选路线，"
                                   f"没有第{args.route_index}条。")
    elif selection == "first":
        selected_index = 0
    elif selection == "previous":
        selected_index = max(0, state.selected_index - 1)
    elif selection == "fastest":
        selected_index = min(range(len(candidates)),
                             key=lambda i: candidates[i].duration_s)
    elif selection == "shortest":
        selected_index = min(range(len(candidates)),
                             key=lambda i: candidates[i].distance_m)
    elif selection == "fewest_tolls":
        known = [(i, candidates[i].attributes.get("tolls_cny")) for i in range(len(candidates))
                 if type(candidates[i].attributes.get("tolls_cny")) is int]
        if known:
            selected_index = min(known, key=lambda pair: (pair[1], pair[0]))[0]
        else:
            limitation = "高德没有返回可比较的收费金额，无法判断哪条收费更少。"
    elif selection == "no_highway":
        no_highway = [i for i, item in enumerate(candidates)
                      if item.attributes.get("no_highway") is True]
        if no_highway:
            selected_index = no_highway[0]
            caveat = "“不走高速”仅依据高德返回的步骤/道路文本推断，不是绝对道路属性保证。"
        else:
            replanned = await _replan_navigation(
                state, settings, amap, 6,
                "已按高德“不走高速”策略重新规划；以下为本次真实返回的候选。"
                "是否经过高速仅依据步骤文本推断，不是绝对保证。")
            if replanned is not None:
                return replanned
            limitation = ("当前候选路线没有可信的“不走高速”标识，不能把任意一条冒充为不走高速；"
                          "高德重新规划也未返回可用路线。")
    elif selection == "avoid_congestion":
        replanned = await _replan_navigation(
            state, settings, amap, 4,
            "已按高德实时路况策略重新规划；高德未返回可独立核验的拥堵指数，"
            "不能把估算耗时冒充为拥堵程度。")
        if replanned is not None:
            return replanned
        selected_index = min(range(len(candidates)),
                             key=lambda i: candidates[i].duration_s)
        limitation = ("高德当前返回中未包含实时拥堵指数，不能声称已核实躲避拥堵；"
                      "已按预计耗时选择最快候选。")
    elif selection == "list":
        pass
    else:
        return ToolResult(source=state.source, title="导航路线", text="不支持的路线选择方式。")

    updated = [
        _with_selected(item, index == selected_index) for index, item in enumerate(candidates)
    ]
    selected = updated[selected_index]
    lines = "；".join(_route_line(item, anonymous=True) for item in updated)
    if limitation:
        text = f"{limitation} 当前候选：{lines}。"
    elif selection == "list":
        text = f"当前共有{len(updated)}条候选路线：{lines}。当前选中路线{selected_index + 1}。"
    else:
        text = f"已切换到路线{selected_index + 1}：{_route_line(selected, anonymous=True)}。"
        if caveat:
            text = caveat + " " + text
    if len(updated) > 1 and selection != "list":
        text += f" 其余{len(updated) - 1}条仍保留在地图和路线卡片中。"
    return ToolResult(
        source=state.source,
        title="导航路线选择",
        text=text,
        data=business(*updated),
        provenance=selected.provenance,
    )


def _multi_route_result(*, destination_label: str, origin_label: str, origin_simulated: bool,
                        destination_simulated: bool, origin_city_centre: bool,
                        origin_source: str, destination_source: str, drives,
                        source: Source, provider: str, reason: str | None = None) -> ToolResult:
    """Render every real candidate while preserving the single-route shape."""
    degraded = reason is not None
    provenance = _provenance(
        source, ttl=ROUTE_FRESHNESS, degraded=degraded,
        unknowns=LIVE_ROUTE_UNKNOWNS if source == "real" else MOCK_ROUTE_UNKNOWNS,
    )
    if len(drives) == 1:
        drive = drives[0]
        return _route_result(
            destination_label=destination_label, origin_label=origin_label,
            origin_simulated=origin_simulated, destination_simulated=destination_simulated,
            origin_city_centre=origin_city_centre, origin_source=origin_source,
            destination_source=destination_source, points=drive.points,
            distance_m=drive.distance_m, duration_s=drive.duration_s,
            source=source, provider=provider, reason=reason, drive=drive,
            single_provider_route=True,
        )

    durations = [drive.duration_s for drive in drives]
    distances = [drive.distance_m for drive in drives]
    toll_values = [drive.tolls_m for drive in drives]
    fastest_index = min(range(len(drives)), key=lambda i: (durations[i], i))
    shortest_index = min(range(len(drives)), key=lambda i: (distances[i], i))
    known_tolls = [(i, value) for i, value in enumerate(toll_values) if value is not None]
    fewest_index = min(known_tolls, key=lambda item: (item[1], item[0]))[0] if known_tolls else None
    items = []
    for index, drive in enumerate(drives):
        fastest = index == fastest_index
        shortest = index == shortest_index
        fewest = index == fewest_index
        tags = _route_tags(index + 1, fastest=fastest, shortest=shortest,
                           fewest_tolls=fewest, recommended=index == 0)
        attributes = _route_attributes(
            destination_label=destination_label, origin_label=origin_label,
            origin_simulated=origin_simulated, destination_simulated=destination_simulated,
            origin_source=origin_source, destination_source=destination_source,
            source=source, route_index=index + 1, route_count=len(drives),
            selected=index == 0, recommended=index == 0, fastest=fastest,
            shortest=shortest, fewest_tolls=fewest, drive=drive,
        )
        item = route_item(
            item_id=stable_id("route", destination_label, index + 1,
                              drive.distance_m, drive.duration_s,
                              drive.points[0].longitude, drive.points[0].latitude,
                              drive.points[-1].longitude, drive.points[-1].latitude,
                              len(drive.points)),
            label=f"前往{destination_label} · 路线{index + 1}（{'、'.join(tags)}）",
            source=source,
            provider=provider,
            domain=DOMAIN,
            points=drive.points,
            distance_m=drive.distance_m,
            duration_s=drive.duration_s,
            attributes=attributes,
        )
        items.append(_tag_item(item, provenance))
    lines = "；".join(_route_line(item) for item in items)
    markers = []
    if origin_simulated:
        markers.append("模拟起点")
    if destination_simulated:
        markers.append("模拟目的地")
    if origin_city_centre:
        markers.append("起点为城市中心")
    prefix = "模拟路线" if source == "mock" else "真实驾车路线"
    if markers:
        prefix += "（" + "、".join(markers) + "）"
    fastest = _route_line(items[fastest_index])
    shortest = _route_line(items[shortest_index])
    text = (f"{prefix}：从{origin_label}到{destination_label}，高德实际返回{len(drives)}条候选路线："
            f"{lines}。最快的是{fastest}；最短的是{shortest}。")
    if fewest_index is not None and known_tolls:
        text += f"收费最少的是{_route_line(items[fewest_index])}。"
    if source == "real":
        text += "实时路况、临时管制仍需以高德导航为准；价格与耗时是实际返回的估算值。"
        if any(drive.uses_highway is False for drive in drives):
            text += "“不走高速”仅依据高德返回的步骤文本推断，不是绝对保证。"
    if reason is not None:
        text += f"（实时路线不可用：{reason}，候选为模拟数据。）"
    value = result(source=source, title="导航路线", text=text, items=tuple(items),
                   degraded=degraded, detail=reason)
    return _tag_result(value, provenance)


async def _navigation_route(context: ToolContext, settings: Settings, amap: Amap,
                            args: NavigationRoute) -> ToolResult:
    if args.selection is not None or args.route_index is not None:
        return await _select_navigation_route(context, settings, amap, args)
    target = _route_target(context, args)
    if settings.mode == Mode.LIVE and not (args.origin or "").strip():
        # There is no authorised live position source in this correction round.
        # Do not pretend the city centre is the user's current location: ask for
        # an explicit origin instead.
        provenance = Provenance(
            kind="real", provider=None, observed_at=None, valid_until=None, degraded=True,
            unknowns=("live_location", "origin", "route"),
        )
        return ToolResult(
            source="real", title="导航路线", degraded=True, detail="origin_required",
            provenance=provenance,
            text="真实模式需要明确出发地（或用户提供的位置）；当前没有可靠实时定位，未生成导航路线。",
        )

    async def real() -> ToolResult:
        origin = await _real_origin(amap, args)
        if isinstance(origin, _Candidates):
            return _ambiguous_result(origin, source="real")
        if target is not None:
            destination = _Place(target[0], target[1], "ui_target", False)
        else:
            assert args.destination is not None
            pois = await amap.text_search(args.destination, city=args.city, limit=10)
            destination = _real_endpoint(pois, args.destination.strip(), "目的地", "destination")
            if isinstance(destination, _Candidates):
                return _ambiguous_result(destination, source="real")
        drives = await amap.driving_multi(origin.location, destination.location)
        if len(drives) == 1:
            drive = drives[0]
            return _route_result(
                destination_label=destination.label, origin_label=origin.label,
                origin_simulated=origin.simulated, destination_simulated=destination.simulated,
                origin_city_centre=origin.source == "amap_geocode",
                origin_source=origin.source, destination_source=destination.source,
                points=drive.points, distance_m=drive.distance_m, duration_s=drive.duration_s,
                source="real", provider=LIVE_PROVIDER, drive=drive,
                single_provider_route=True,
            )
        return _multi_route_result(
            destination_label=destination.label, origin_label=origin.label,
            origin_simulated=origin.simulated, destination_simulated=destination.simulated,
            origin_city_centre=origin.source == "amap_geocode",
            origin_source=origin.source, destination_source=destination.source,
            drives=drives, source="real", provider=LIVE_PROVIDER,
        )

    def mock(reason: str | None) -> ToolResult:
        origin = _mock_origin(args)
        if isinstance(origin, _Candidates):
            return _ambiguous_result(origin, source="mock", degraded=reason is not None)
        if target is not None:
            destination = _Place(target[0], target[1], "ui_target", False)
        else:
            destination = _mock_destination(args)
            if isinstance(destination, _Candidates):
                return _ambiguous_result(destination, source="mock", degraded=reason is not None)
        points, distance_m, duration_s = simulated_route(origin.location, destination.location)
        return _route_result(
            destination_label=destination.label, origin_label=origin.label,
            origin_simulated=origin.simulated, destination_simulated=destination.simulated,
            origin_city_centre=False, origin_source=origin.source,
            destination_source=destination.source,
            points=points, distance_m=distance_m, duration_s=duration_s,
            source="mock", provider=PROVIDER, reason=reason,
        )

    return await with_amap(settings, amap, real, mock)


def register(registry: Registry, settings: Settings, amap: Amap) -> None:
    """Register the navigation POI search and driving route tools."""

    async def poi(context: ToolContext, args: NavigationQuery) -> ToolResult:
        return await _navigation_poi(settings, amap, args)

    async def route(context: ToolContext, args: NavigationRoute) -> ToolResult:
        return await _navigation_route(context, settings, amap, args)

    registry.register(Tool(
        "navigation_poi", Domain.NAVIGATION,
        "Search navigation places by keyword and optional city. Live mode uses real AMap POI "
        "data; development and contest modes use labelled mock data. A POI distance is a place "
        "reference distance, not a driving-route distance.",
        NavigationQuery, poi,
    ))
    registry.register(Tool(
        "navigation_route", Domain.NAVIGATION,
        "Plan a driving route to a verified interface target, a target item ID or a destination "
        "name. Ambiguous or same-name places return explicit candidates instead of guessing. "
        "Mock outside live mode; never claims live traffic.",
        NavigationRoute, route,
    ))
