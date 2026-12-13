"""Parking domain tools (DSH S3).

Live mode uses AMap POI search with the server-side Web key; only provider
returned fields are exposed, so real results never claim available spaces.
Development and contest modes answer from the self-authored ``parking.json``
fixture and are labelled ``source="mock"``. Details are rendered from an
already-verified UI target; a bare lot ID only resolves against the fixture in
non-live modes. No tool mutates the simulated vehicle.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from drivemind.config import Settings
from drivemind.contracts import Domain, Mode, PlaceItem, Provenance, Source, ToolResult, Wire
from drivemind.core.registry import Registry, Tool, ToolFailure
from drivemind.core.state import ToolContext

from .amap import Amap, Poi, with_amap
from .common import (
    ATTRIBUTE_DOMAIN,
    empty_result,
    fmt_distance,
    limited,
    place_item,
    require_target,
    result,
    sorted_items,
    stable_id,
)
from .fixtures import fixture_items, normalize_city

PROVIDER = "fixture-parking"
DOMAIN = Domain.PARKING.value
FIXTURE_FIELDS = ("id", "label", "address", "tags")
PROVENANCE = {"mock": "模拟数据", "real": "高德地图实时数据", "cache": "缓存数据", "simulator": "模拟器数据"}
DETAIL_LABELS = {
    "city": "城市",
    "distance_m": "距离",
    "price_cny": "停车费",
    "total_spaces": "总车位",
    "available_spaces": "空余车位",
    "rating": "评分",
    "open_24h": "24小时开放",
    "tags": "标签",
    "typecode": "类型编码",
}


class ParkingQuery(Wire):
    city: str | None = Field(default=None, min_length=1, max_length=30)
    area: str | None = Field(default=None, min_length=1, max_length=40)
    sort_by: Literal["distance", "price"] | None = None
    limit: int = Field(default=5, ge=1, le=10, strict=True)


class ParkingDetail(Wire):
    lot_id: str | None = Field(default=None, min_length=1, max_length=64)


def _haystack(row: dict, fields: tuple[str, ...]) -> str:
    parts: list[str] = []
    for name in fields:
        value = row.get(name)
        if isinstance(value, list):
            parts.extend(str(entry) for entry in value)
        elif value is not None:
            parts.append(str(value))
    return " ".join(parts)


def _matches(row: dict, query: str, fields: tuple[str, ...] = FIXTURE_FIELDS) -> bool:
    """Area filter: the query must appear as a whole in one searchable field."""
    return query in _haystack(row, fields)


def _joiner(values: object) -> str | None:
    if isinstance(values, list):
        return "、".join(str(entry) for entry in values)
    return None


def _fixture_attributes(row: dict) -> dict[str, object]:
    return {
        "city": row.get("city"),
        "distance_m": row.get("distance_m"),
        "price_cny": row.get("price_cny"),
        "total_spaces": row.get("total_spaces"),
        "available_spaces": row.get("available_spaces"),
        "rating": row.get("rating"),
        "open_24h": row.get("open_24h"),
        "tags": _joiner(row.get("tags")),
    }


def _amap_attributes(poi: Poi) -> dict[str, object]:
    """Only the fields the provider actually returned; spaces are unknown."""
    return {
        "distance_m": poi.distance_m,
        "rating": poi.rating,
        "price_cny": None,  # Generic POI cost has no verified tariff unit.
        "typecode": poi.typecode or None,
    }


def _fmt_number(value: object) -> str:
    number = float(value)  # type: ignore[arg-type]
    return str(int(number)) if number.is_integer() else f"{number:g}"


def _line(item: PlaceItem) -> str:
    parts: list[str] = []
    distance = item.attributes.get("distance_m")
    if type(distance) in (int, float):
        parts.append(fmt_distance(int(distance)))
    price = item.attributes.get("price_cny")
    if type(price) in (int, float):
        parts.append(f"{_fmt_number(price)}元/小时")
    available = item.attributes.get("available_spaces")
    if type(available) is int:
        parts.append(f"空余{available}个")
    return f"{item.label}（{'，'.join(parts)}）" if parts else item.label


def _search_result(items, *, source: str, degraded: bool = False,
                   detail: str | None = None) -> ToolResult:
    if not items:
        noun = "模拟停车场" if source == "mock" else "停车场"
        return empty_result(source=source, title="停车场", text=f"未找到符合条件的{noun}。",
                            degraded=degraded, detail=detail)
    noun = "模拟停车场" if source == "mock" else "停车场"
    text = "、".join(_line(item) for item in items)
    return result(source=source, title="停车场", text=f"找到 {len(items)} 个{noun}：{text}。",
                  items=items, degraded=degraded, detail=detail)


def _mock_search(args: ParkingQuery, reason: str | None) -> ToolResult:
    city = normalize_city(args.city) if args.city else None
    area = args.area.strip() if args.area else None
    selected: list[PlaceItem] = []
    for row in fixture_items("parking"):
        if city is not None and normalize_city(str(row.get("city", ""))) != city:
            continue
        if area is not None and not _matches(row, area):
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
    return _search_result(shown, source="mock", degraded=reason is not None, detail=reason)


async def _parking_search(settings: Settings, amap: Amap, args: ParkingQuery) -> ToolResult:
    async def real() -> ToolResult:
        keywords = f"停车场 {args.area}" if args.area else "停车场"
        try:
            pois = await amap.text_search(keywords, city=args.city, limit=10)
        except ToolFailure as exc:
            if str(exc) != "amap_no_results":
                raise
            return empty_result(source="real", title="停车场", text="高德地图未找到符合条件的停车场。")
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
                provenance=Provenance(kind="real", provider="amap",
                                      unknowns=('price_cny', 'available_spaces', 'total_spaces', 'open_24h')),
            )
            for poi in pois
        ]
        ordered = sorted_items(items, args.sort_by)
        result = _search_result(limited(ordered, args.limit), source="real")
        if args.sort_by == "price":
            return result.model_copy(update={"text": result.text + " 高德未返回小时停车费，未按价格排序。"})
        return result

    return await with_amap(settings, amap, real, lambda reason: _mock_search(args, reason))


def _readable(key: str, value: object) -> str:
    if key == "distance_m":
        return fmt_distance(int(value))  # type: ignore[arg-type]
    if key == "price_cny":
        return f"{_fmt_number(value)}元/小时"
    if key == "rating":
        return f"{_fmt_number(value)}分"
    if key in {"total_spaces", "available_spaces"}:
        return f"{value}个"
    if key == "open_24h":
        return "是" if value else "否"
    return str(value)


def _detail_text(label: str, attributes: dict, address: str | None, provider: str,
                 source: Source) -> str:
    parts: list[str] = []
    if address:
        parts.append(f"地址：{address}")
    for key, value in attributes.items():
        if key == ATTRIBUTE_DOMAIN or key == "address" or value is None:
            continue
        parts.append(f"{DETAIL_LABELS.get(key, key)}：{_readable(key, value)}")
    body = "；".join(parts) if parts else "暂无更多信息"
    provenance = PROVENANCE.get(str(source), str(source))
    return f"{label}详情：{body}。数据来源：{provenance}，提供方：{provider}。"


def _fixture_detail(row: dict) -> ToolResult:
    label = str(row["label"])
    text = _detail_text(
        label, _fixture_attributes(row), str(row.get("address") or "") or None, PROVIDER, "mock",
    )
    return result(source="mock", title=f"{label}详情", text=text)


async def _parking_detail(context: ToolContext, args: ParkingDetail,
                          settings: Settings) -> ToolResult:
    if context.ui_target is None:
        if settings.mode == Mode.LIVE:
            # Never rebuild supposedly "real" provider data from a bare identifier.
            raise ToolFailure("ui_target_missing")
        if args.lot_id is None:
            raise ToolFailure("ui_target_missing")
        row = next((row for row in fixture_items("parking")
                    if str(row.get("id")) == args.lot_id), None)
        if row is None:
            raise ToolFailure("lot_not_found")
        return _fixture_detail(row)
    item = require_target(context, domain=DOMAIN, kinds=("poi",))
    address = item.address if isinstance(item, PlaceItem) else None
    text = _detail_text(item.label, item.attributes, address, item.provider, item.source)
    return result(source=item.source, title=f"{item.label}详情", text=text)


def register(registry: Registry, settings: Settings, amap: Amap) -> None:
    """Register the parking search and parking lot detail tools."""

    async def search(context: ToolContext, args: ParkingQuery) -> ToolResult:
        return await _parking_search(settings, amap, args)

    async def detail(context: ToolContext, args: ParkingDetail) -> ToolResult:
        return await _parking_detail(context, args, settings)

    registry.register(Tool(
        "parking_search", Domain.PARKING,
        "Find parking lots by city, area keyword, price or distance. Live mode reports only real "
        "AMap fields and never invents free-space counts; mock elsewhere.",
        ParkingQuery, search,
    ))
    registry.register(Tool(
        "parking_detail", Domain.PARKING,
        "Show readable details for the interface-selected parking lot target. Mock mode may "
        "resolve a local lot ID; live mode requires a verified interface target.",
        ParkingDetail, detail,
    ))
