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

from .amap import Amap, Poi, with_amap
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
    return "".join(str(text).split()).removesuffix("市").casefold()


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


def _route_result(*, destination_label: str, origin_label: str, origin_simulated: bool,
                  destination_simulated: bool, origin_city_centre: bool, origin_source: str,
                  destination_source: str, points, distance_m: int, duration_s: int,
                  source: Source, provider: str, reason: str | None = None) -> ToolResult:
    degraded = reason is not None
    provenance = _provenance(
        source, ttl=ROUTE_FRESHNESS, degraded=degraded,
        unknowns=LIVE_ROUTE_UNKNOWNS if source == "real" else MOCK_ROUTE_UNKNOWNS,
    )
    attributes = {
        "destination": destination_label,
        "origin_simulated": origin_simulated,
        "destination_simulated": destination_simulated,
        "origin_source": origin_source,
        "destination_source": destination_source,
        "distance_kind": "driving_route" if source == "real" else "simulated_route",
        "duration_kind": "provider_estimate" if source == "real" else "simulated",
        "traffic_known": False,
    }
    if source == "mock":
        attributes["catalog_version"] = MOCK_CATALOG_VERSION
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
    value = result(source=source, title="导航路线", text=text, items=(item,),
                   degraded=degraded, detail=reason)
    return _tag_result(value, provenance)


async def _navigation_route(context: ToolContext, settings: Settings, amap: Amap,
                            args: NavigationRoute) -> ToolResult:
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
        drive = await amap.driving(origin.location, destination.location)
        return _route_result(
            destination_label=destination.label, origin_label=origin.label,
            origin_simulated=origin.simulated, destination_simulated=destination.simulated,
            origin_city_centre=origin.source == "amap_geocode",
            origin_source=origin.source, destination_source=destination.source,
            points=drive.points, distance_m=drive.distance_m, duration_s=drive.duration_s,
            source="real", provider=LIVE_PROVIDER,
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
