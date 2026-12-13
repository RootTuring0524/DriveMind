"""Deterministic helpers shared by the DSH business adapters.

Every structured business result is built here so that identity, provenance,
coordinate systems, ordering and numeric values stay code-computed. The model
only proposes tool names and parameters; it never produces the values below.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Iterable, Sequence
from typing import Literal

from drivemind.config import Settings
from drivemind.contracts import (
    BusinessData,
    BusinessItem,
    ListItem,
    Location,
    PlaceItem,
    Provenance,
    RouteGeometry,
    RouteItem,
    SeatItem,
    Source,
    ToolResult,
    WeatherCondition,
)
from drivemind.core.registry import ToolFailure
from drivemind.core.state import ToolContext

# The three numeric attributes the runtime already uses for UI references.
SORT_ATTRIBUTES = {"distance": "distance_m", "price": "price_cny", "rating": "rating"}
MAX_ITEMS = 20
GCJ02 = "gcj02"
ATTRIBUTE_DOMAIN = "domain"
#: Fraction of the shared execution deadline used inside one provider tool call;
#: the remainder is reserved for an explicit failure reply or labelled mock fallback.
TOOL_BUDGET_RATIO = 0.8
_SLUG = re.compile(r"[^a-zA-Z0-9_-]+")
_NUMERIC = re.compile(r"-?\d+(?:\.\d+)?")


def tool_budget(settings: Settings, ratio: float = TOOL_BUDGET_RATIO) -> float:
    """Wall-clock budget for one external provider call chain inside a tool.

    The executor deadline (``Settings.timeout_s``) is the hard ceiling. Product
    live mode is expected to be configurable at 60 s (dev stays 8 s, contest is
    configured independently), so this helper scales with the configured value
    and deliberately has **no fixed upper cap**: a hard cap would degrade real
    calls while the surrounding deadline still had plenty of headroom. Keeping
    ``TOOL_BUDGET_RATIO`` of the deadline leaves the remaining time for a clear
    failure code or a labelled mock fallback within the same tool step.
    """
    if not 0 < ratio < 1:
        raise ValueError("tool budget ratio must be between 0 and 1")
    return max(0.5, settings.timeout_s * ratio)


def stable_id(*parts: object) -> str:
    """Return a contract-safe stable identifier derived only from ``parts``.

    ASCII parts keep readability; a hash suffix keeps collisions away and the
    result always satisfies the ``Identifier`` pattern used by the wire models.
    """
    text = "-".join(str(part) for part in parts if str(part) != "")
    slug = _SLUG.sub("-", text).strip("-").lower()
    digest = hashlib.sha1(text.encode("utf-8")).hexdigest()
    if not slug:
        return digest[:16]
    if len(slug) > 64:
        return f"{slug[:48]}-{digest[:8]}"
    return slug


def scalar(value: object) -> str:
    """Normalise AMap scalar fields that may be strings, lists or empty lists."""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (list, tuple)):
        for item in value:
            if isinstance(item, str) and item.strip():
                return item.strip()
    return ""


def number(value: object) -> float | None:
    """Parse a finite number from a provider scalar; never invent a value."""
    if type(value) in (int, float):
        parsed = float(value)
    elif isinstance(value, str) and value.strip():
        match = _NUMERIC.search(value)
        if match is None:
            return None
        parsed = float(match.group())
    else:
        return None
    return parsed if math.isfinite(parsed) else None


def integer(value: object) -> int | None:
    parsed = number(value)
    if parsed is None or parsed < 0:
        return None
    return int(round(parsed))


def location(longitude: float, latitude: float, crs: str = GCJ02) -> Location:
    return Location(longitude=longitude, latitude=latitude, crs=crs)  # type: ignore[arg-type]


def gcj_location(longitude: float, latitude: float) -> Location:
    return location(longitude, latitude, GCJ02)


def _attributes(domain: str, values: dict[str, object] | None) -> dict[str, object]:
    attributes: dict[str, object] = {ATTRIBUTE_DOMAIN: domain}
    for key, value in (values or {}).items():
        if value is None:
            continue
        if isinstance(value, (str, int, float, bool)):
            attributes[key] = value
    return attributes


def list_item(*, item_id: str, label: str, source: Source, provider: str, domain: str,
              attributes: dict[str, object] | None = None) -> ListItem:
    return ListItem(kind="item", id=stable_id(item_id), label=label, source=source,
                    provider=stable_id(provider), attributes=_attributes(domain, attributes))


def place_item(*, item_id: str, label: str, source: Source, provider: str, domain: str,
               longitude: float, latitude: float, crs: str = GCJ02,
               address: str | None = None, attributes: dict[str, object] | None = None,
               kind: Literal["poi", "dining"] = "poi",
               provenance: Provenance | None = None) -> PlaceItem:
    fields = _attributes(domain, attributes)
    if provenance:
        for key in provenance.unknowns:
            if attributes and key in attributes and attributes[key] is None:
                fields[key] = None
    return PlaceItem(
        kind=kind, id=stable_id(item_id), label=label, source=source, provider=stable_id(provider),
        location=location(longitude, latitude, crs), address=address,
        attributes=fields, provenance=provenance,
    )


def seat_item(*, item_id: str, label: str, source: Source, provider: str, domain: str,
              row: str, number_: int, available: bool,
              attributes: dict[str, object] | None = None) -> SeatItem:
    return SeatItem(
        kind="seat", id=stable_id(item_id), label=label, source=source, provider=stable_id(provider),
        row=row, number=number_, available=available, attributes=_attributes(domain, attributes),
    )


def route_item(*, item_id: str, label: str, source: Source, provider: str, domain: str,
               points: Sequence[Location], distance_m: int, duration_s: int,
               attributes: dict[str, object] | None = None) -> RouteItem:
    geometry = RouteGeometry(crs=points[0].crs if points else GCJ02, points=tuple(points))
    return RouteItem(
        kind="route", id=stable_id(item_id), label=label, source=source, provider=stable_id(provider),
        geometry=geometry, distance_m=distance_m, duration_s=duration_s,
        attributes=_attributes(domain, attributes),
    )


def business(*items: BusinessItem) -> BusinessData:
    """Pack items into typed business data, rejecting duplicate stable IDs."""
    seen: set[str] = set()
    for item in items:
        if item.id in seen:
            raise ValueError(f"Duplicate business item id: {item.id}")
        seen.add(item.id)
    return BusinessData(items=tuple(items))


def result(*, source: Source, title: str, text: str, items: Iterable[BusinessItem] = (),
           degraded: bool = False, detail: str | None = None,
           weather: WeatherCondition | None = None) -> ToolResult:
    packed = tuple(items)
    return ToolResult(
        source=source, title=title, text=text, weather=weather, degraded=degraded,
        detail=detail, data=business(*packed) if packed else None,
    )


def empty_result(*, source: Source, title: str, text: str, degraded: bool = False,
                 detail: str | None = None) -> ToolResult:
    return ToolResult(source=source, title=title, text=text, degraded=degraded, detail=detail,
                      data=BusinessData(items=()))


def attribute(item: BusinessItem, name: str) -> float | None:
    """Read a numeric attribute or typed numeric field (price/rating/distance)."""
    value: object = item.attributes.get(name)
    if value is None:
        value = getattr(item, name, None)
    if type(value) not in (int, float):
        return None
    return float(value)


def sorted_items(items: Sequence[BusinessItem], sort_by: str | None) -> list[BusinessItem]:
    """Deterministic ordering: requested metric first, then stable ID ascending."""
    attribute_name = SORT_ATTRIBUTES.get(sort_by or "")
    if attribute_name is None:
        return sorted(items, key=lambda item: item.id)
    present = [item for item in items if attribute(item, attribute_name) is not None]
    missing = [item for item in items if attribute(item, attribute_name) is None]
    descending = attribute_name == "rating"
    present.sort(key=lambda item: (-attribute(item, attribute_name) if descending
                                   else attribute(item, attribute_name), item.id))
    missing.sort(key=lambda item: item.id)
    return present + missing


def limited(items: Sequence[BusinessItem], limit: int, *, maximum: int = MAX_ITEMS) -> tuple[BusinessItem, ...]:
    return tuple(items[: max(1, min(limit, maximum))])


def require_target(context: ToolContext, *, domain: str, kinds: tuple[str, ...] = ("item", "poi", "dining", "seat", "route")) -> BusinessItem:
    """Validate the server-resolved UI target handed to a domain tool."""
    target = context.ui_target
    if target is None or target.item is None:
        raise ToolFailure("ui_target_missing")
    item = target.item
    if item.kind not in kinds:
        raise ToolFailure("ui_target_invalid")
    if item.attributes.get(ATTRIBUTE_DOMAIN) != domain:
        raise ToolFailure("ui_target_invalid")
    return item


def haversine_m(first: Location, second: Location) -> int:
    radius = 6_371_008.8
    lon1, lat1 = math.radians(first.longitude), math.radians(first.latitude)
    lon2, lat2 = math.radians(second.longitude), math.radians(second.latitude)
    delta_lon, delta_lat = lon2 - lon1, lat2 - lat1
    value = math.sin(delta_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    return int(round(2 * radius * math.asin(min(1.0, math.sqrt(value)))))


def simulated_route(origin: Location, destination: Location, *, point_count: int = 16) -> tuple[tuple[Location, ...], int, int]:
    """Build a deterministic synthetic route between two coordinates.

    The geometry is code-interpolated and the duration uses a fixed simulated
    speed, so the values are reproducible and clearly a simulation, never a
    claim about live traffic.
    """
    direct = haversine_m(origin, destination)
    distance = max(1, int(round(direct * 1.25)))
    duration = max(1, int(round(distance / (11.1 if distance > 3000 else 6.9))))
    points = []
    steps = max(2, min(point_count, 2 + distance // 250))
    for index in range(steps):
        ratio = index / (steps - 1)
        points.append(Location(
            longitude=round(origin.longitude + (destination.longitude - origin.longitude) * ratio, 6),
            latitude=round(origin.latitude + (destination.latitude - origin.latitude) * ratio, 6),
            crs=origin.crs,
        ))
    return tuple(points), distance, duration


def simulated_origin(city: str = "上海") -> Location:
    """Stable simulated current position used by mock business data."""
    from .fixtures import city_location

    return city_location(city)


def limit_items(items: Sequence[BusinessItem], limit: int) -> tuple[BusinessItem, ...]:
    return limited(items, limit)


def fmt_distance(distance_m: int) -> str:
    return f"{distance_m / 1000:.1f}公里" if distance_m >= 1000 else f"{distance_m}米"


def fmt_duration(duration_s: int) -> str:
    minutes = max(1, int(round(duration_s / 60)))
    return f"{minutes}分钟"
