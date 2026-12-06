"""Navigation domain tools (DSH S3).

Live mode queries AMap POI search and driving directions with the server-side
Web key. Development and contest modes answer from the self-authored
``navigation.json`` fixture and are labelled ``source="mock"``. Every value is
code-computed, coordinates from AMap stay GCJ-02, and no tool touches the
simulated vehicle state.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from drivemind.config import Settings
from drivemind.contracts import Domain, Location, Mode, PlaceItem, ToolResult, Wire
from drivemind.core.registry import Registry, Tool, ToolFailure
from drivemind.core.state import ToolContext

from .amap import Amap, Poi, with_amap
from .common import (
    ATTRIBUTE_DOMAIN,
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
DOMAIN = Domain.NAVIGATION.value
# UI targets resolved by the runtime may reference a location from any place domain.
TARGET_DOMAINS = frozenset({"navigation", "dining", "energy", "parking"})
TARGET_KINDS = frozenset({"poi", "dining"})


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


def _best_fixture_row(query: str) -> dict | None:
    """Pick the best matching fixture row, preserving file order for ties."""
    best: dict | None = None
    best_rank: int | None = None
    for row in fixture_items("navigation"):
        rank = _match_rank(row, query)
        if rank is not None and (best_rank is None or rank < best_rank):
            best, best_rank = row, rank
            if rank == 0:
                break
    return best


def _fixture_attributes(row: dict) -> dict[str, object]:
    tags = row.get("tags")
    return {
        "city": row.get("city"),
        "distance_m": row.get("distance_m"),
        "rating": row.get("rating"),
        "price_cny": row.get("price_cny"),
        "typecode": row.get("typecode"),
        "tags": "、".join(str(entry) for entry in tags) if isinstance(tags, list) else None,
    }


def _amap_attributes(poi: Poi) -> dict[str, object]:
    """Only the fields the provider actually returned; nothing is invented."""
    return {
        "distance_m": poi.distance_m,
        "rating": poi.rating,
        "price_cny": poi.cost,
        "typecode": poi.typecode or None,
    }


def _place_line(item: PlaceItem) -> str:
    distance = item.attributes.get("distance_m")
    if type(distance) in (int, float):
        return f"{item.label}（{fmt_distance(int(distance))}）"
    return item.label


def _poi_result(items, keywords: str, *, source: str, degraded: bool = False,
                detail: str | None = None) -> ToolResult:
    if not items:
        noun = "模拟地点" if source == "mock" else "地点"
        return empty_result(source=source, title="周边地点",
                            text=f"未找到与“{keywords}”相关的{noun}。", degraded=degraded, detail=detail)
    noun = "模拟地点" if source == "mock" else "地点"
    text = "、".join(_place_line(item) for item in items)
    return result(source=source, title="周边地点", text=f"找到 {len(items)} 个{noun}：{text}。",
                  items=items, degraded=degraded, detail=detail)


def _mock_poi(args: NavigationQuery, reason: str | None) -> ToolResult:
    keywords = args.keywords.strip()
    city = normalize_city(args.city) if args.city else None
    selected: list[PlaceItem] = []
    for row in fixture_items("navigation"):
        if city is not None and normalize_city(str(row.get("city", ""))) != city:
            continue
        if not _matches(row, keywords):
            continue
        selected.append(place_item(
            item_id=stable_id(row["id"]),
            label=str(row["label"]),
            source="mock",
            provider=PROVIDER,
            domain=DOMAIN,
            longitude=float(row["longitude"]),
            latitude=float(row["latitude"]),
            address=str(row.get("address") or "") or None,
            attributes=_fixture_attributes(row),
        ))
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
        items = [
            place_item(
                item_id=stable_id("amap", poi.id),
                label=poi.name,
                source="real",
                provider="amap",
                domain=DOMAIN,
                longitude=poi.location.longitude,
                latitude=poi.location.latitude,
                crs=poi.location.crs,
                address=poi.address,
                attributes=_amap_attributes(poi),
            )
            for poi in pois
        ]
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


def _mock_origin(args: NavigationRoute) -> tuple[Location, str, bool]:
    city = normalize_city(args.city)
    if args.origin:
        row = _best_fixture_row(args.origin.strip())
        if row is not None:
            location = gcj_location(float(row["longitude"]), float(row["latitude"]))
            return location, str(row["label"]), False
        return simulated_origin(city), args.origin.strip(), True
    return simulated_origin(city), f"{city}市区", True


async def _real_origin(amap: Amap, args: NavigationRoute) -> tuple[Location, str, bool]:
    city = normalize_city(args.city)
    if args.origin is None:
        return simulated_origin(city), f"{city}市区", True
    try:
        pois = await amap.text_search(args.origin, city=args.city, limit=1)
    except ToolFailure as exc:
        if str(exc) != "amap_no_results":
            raise
        point = await amap.geocode_city(args.origin)
        return point.location, point.name, False
    first = pois[0]
    return first.location, first.name, False


def _mock_destination(args: NavigationRoute) -> tuple[Location, str, bool]:
    assert args.destination is not None
    query = args.destination.strip()
    row = _best_fixture_row(query)
    if row is not None:
        location = gcj_location(float(row["longitude"]), float(row["latitude"]))
        return location, str(row["label"]), False
    # No fixture match: an explicitly simulated destination at the city centre.
    return city_location(args.city), query, True


def _route_text(*, origin_label: str, destination_label: str, distance_m: int, duration_s: int,
                simulated: bool, origin_simulated: bool, destination_simulated: bool) -> str:
    markers = []
    if origin_simulated:
        markers.append("模拟起点")
    if destination_simulated:
        markers.append("模拟目的地")
    prefix = "模拟路线" if simulated else "路线"
    if markers:
        prefix += "（" + "、".join(markers) + "）"
    return (f"{prefix}：从{origin_label}到{destination_label}，"
            f"全程{fmt_distance(distance_m)}，预计{fmt_duration(duration_s)}。")


def _route_result(*, destination_label: str, origin_label: str, origin_simulated: bool,
                  destination_simulated: bool, points, distance_m: int, duration_s: int,
                  source: str, provider: str, degraded: bool = False,
                  detail: str | None = None) -> ToolResult:
    attributes = {
        "destination": destination_label,
        "origin_simulated": origin_simulated,
        "destination_simulated": destination_simulated,
    }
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
    text = _route_text(
        origin_label=origin_label, destination_label=destination_label, distance_m=distance_m,
        duration_s=duration_s, simulated=source == "mock", origin_simulated=origin_simulated,
        destination_simulated=destination_simulated,
    )
    return result(source=source, title="导航路线", text=text, items=(item,), degraded=degraded, detail=detail)


async def _navigation_route(context: ToolContext, settings: Settings, amap: Amap,
                            args: NavigationRoute) -> ToolResult:
    target = _route_target(context, args)
    if settings.mode == Mode.LIVE and not (args.origin or "").strip():
        # There is no authorised live position source in this correction round.
        # Do not pretend the city centre is the user's current location: ask for
        # an explicit origin instead.
        return result(source="real", title="导航路线", degraded=True, detail="origin_required",
                      text="真实模式需要明确出发地（或用户提供的位置）；当前没有可靠实时定位，未生成导航路线。")

    async def real() -> ToolResult:
        origin, origin_label, origin_simulated = await _real_origin(amap, args)
        if target is not None:
            destination, destination_label, destination_simulated = target[0], target[1], False
        else:
            pois = await amap.text_search(args.destination, city=args.city, limit=1)
            first = pois[0]
            destination, destination_label, destination_simulated = first.location, first.name, False
        drive = await amap.driving(origin, destination)
        return _route_result(
            destination_label=destination_label, origin_label=origin_label,
            origin_simulated=origin_simulated, destination_simulated=destination_simulated,
            points=drive.points, distance_m=drive.distance_m, duration_s=drive.duration_s,
            source="real", provider="amap",
        )

    def mock(reason: str | None) -> ToolResult:
        origin, origin_label, origin_simulated = _mock_origin(args)
        if target is not None:
            destination, destination_label, destination_simulated = target[0], target[1], False
        else:
            destination, destination_label, destination_simulated = _mock_destination(args)
        points, distance_m, duration_s = simulated_route(origin, destination)
        return _route_result(
            destination_label=destination_label, origin_label=origin_label,
            origin_simulated=origin_simulated, destination_simulated=destination_simulated,
            points=points, distance_m=distance_m, duration_s=duration_s,
            source="mock", provider=PROVIDER, degraded=reason is not None, detail=reason,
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
        "Search navigation points of interest by keyword, optionally within a city. "
        "Real AMap data is used in live mode; development and contest modes use labelled mock data.",
        NavigationQuery, poi,
    ))
    registry.register(Tool(
        "navigation_route", Domain.NAVIGATION,
        "Plan a driving route to a resolved interface POI target, a target item ID or a destination "
        "place name. Returns an explicit mock route outside live mode; never claims live traffic.",
        NavigationRoute, route,
    ))
