"""Parking domain tools (DSH S3/S4, F2/F3 W05).

Live mode uses AMap POI search with the server-side Web key; only provider
returned fields are exposed, so real results never claim available spaces, an
opening schedule or a reliable hourly tariff. Development and contest modes
answer from the self-authored ``parking.json`` fixture and are labelled
``source="mock"``. Details are rendered from an already-verified UI target; a
bare lot ID only resolves against the fixture in non-live modes. No tool mutates
the simulated vehicle and no tool performs a reservation or payment.

W05 semantics made explicit here:

* every result and structured item carries ``Provenance``
  (kind/provider/observed_at/valid_until/degraded/unknowns);
* AMap's generic POI ``cost`` is **not** a verified hourly parking tariff.  It is
  never mapped to ``price_cny`` and never rendered as "元/小时";
* AMap text search returns no free-space count, total-space count, opening hours
  or 24h flag, so those fields stay explicit unknowns instead of becoming 0 or
  "open";
* the fixture's spaces/price/24h values are self-authored simulated snapshots,
  not real-time availability, and the text says so;
* results are suggestions only: they state that no reservation is supported and
  never claim a held bay.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import Field

from drivemind.config import Settings
from drivemind.contracts import (
    Domain,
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
LIVE_PROVIDER = "amap"
DOMAIN = Domain.PARKING.value
MOCK_CATALOG_VERSION = "w05-mock-1"
#: Parking POI data is fairly stable; free-space availability is only known from
#: the provider when a live occupancy source exists (AMap text search has none).
PARKING_FRESHNESS = timedelta(minutes=30)
FIXTURE_FIELDS = ("id", "label", "address", "tags")
#: Fields the self-authored mock snapshot does not provide for the real world.
MOCK_UNKNOWNS = (
    "live_provider_data", "live_availability", "live_price", "opening_hours", "reservation",
)
#: Fields AMap text search does not return for parking POIs.
REAL_UNKNOWNS = (
    "price_cny", "available_spaces", "total_spaces", "open_24h", "opening_hours", "reservation",
)
PROVENANCE = {"mock": "模拟数据", "real": "高德地图实时数据", "cache": "缓存数据", "simulator": "模拟器数据"}
LEGACY_KIND = {"real": "real", "mock": "simulated", "simulator": "simulated", "cache": "cached"}
DETAIL_LABELS = {
    "city": "城市",
    "distance_m": "距离",
    "price_cny": "停车费",
    "price_kind": "价格性质",
    "total_spaces": "总车位",
    "available_spaces": "空余车位",
    "availability_kind": "空位数据",
    "rating": "评分",
    "open_24h": "24小时开放",
    "tags": "标签",
    "typecode": "类型编码",
    "catalog_version": "数据目录版本",
}
SEMANTIC_LABELS = {
    "simulated_snapshot": "模拟快照（非实时）",
    "simulated_hourly": "模拟小时价（非实时）",
}
#: Suggestions only: parking tools cannot reserve, hold or pay for a bay.
NO_RESERVATION_NOTE = "仅提供查询建议，不支持预约，也不会保留车位或产生任何费用。"


class ParkingQuery(Wire):
    city: str | None = Field(default=None, min_length=1, max_length=30)
    area: str | None = Field(default=None, min_length=1, max_length=40)
    sort_by: Literal["distance", "price"] | None = None
    limit: int = Field(default=5, ge=1, le=10, strict=True)


class ParkingDetail(Wire):
    lot_id: str | None = Field(default=None, min_length=1, max_length=64)


def _dedupe(values: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(value for value in values if value))


def _provenance(source: Source | str, *, degraded: bool = False,
                unknowns: tuple[str, ...] = ()) -> Provenance:
    observed = datetime.now(UTC)
    text = str(source)
    return Provenance(
        kind=LEGACY_KIND.get(text, "simulated"),
        provider=LIVE_PROVIDER if text == "real" else PROVIDER,
        observed_at=observed,
        valid_until=observed + PARKING_FRESHNESS,
        degraded=degraded,
        unknowns=_dedupe(unknowns),
    )


def _tag_result(value: ToolResult, provenance: Provenance) -> ToolResult:
    return ToolResult.model_validate({**value.model_dump(), "provenance": provenance})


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
        "distance_kind": "provider_place_distance",
        "price_cny": row.get("price_cny"),
        "price_kind": "simulated_hourly",
        "total_spaces": row.get("total_spaces"),
        "available_spaces": row.get("available_spaces"),
        "availability_kind": "simulated_snapshot",
        "rating": row.get("rating"),
        "open_24h": row.get("open_24h"),
        "tags": _joiner(row.get("tags")),
        "catalog_version": MOCK_CATALOG_VERSION,
    }


def _amap_attributes(poi: Poi) -> dict[str, object]:
    """Only the fields the provider actually returned; spaces/tariff are unknown.

    AMap's generic POI ``cost`` has no verified parking-tariff unit, so it is
    deliberately dropped instead of being displayed as "元/小时".
    """
    return {
        "distance_m": poi.distance_m,
        "rating": poi.rating,
        "price_cny": None,  # Generic POI cost has no verified hourly tariff unit.
        "typecode": poi.typecode or None,
    }


def _real_place_item(poi: Poi) -> PlaceItem:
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
        provenance=_provenance("real", unknowns=REAL_UNKNOWNS),
    )


def _fixture_place_item(row: dict, *, degraded: bool = False) -> PlaceItem:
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
        provenance=_provenance("mock", degraded=degraded, unknowns=MOCK_UNKNOWNS),
    )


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


def _search_result(items, *, source: Source, degraded: bool = False,
                   detail: str | None = None, price_note: str = "") -> ToolResult:
    provenance = _provenance(
        source, degraded=degraded,
        unknowns=REAL_UNKNOWNS if source == "real" else MOCK_UNKNOWNS,
    )
    noun = "模拟停车场" if source == "mock" else "停车场"
    if not items:
        value = empty_result(source=source, title="停车场", text=f"未找到符合条件的{noun}。",
                             degraded=degraded, detail=detail)
        return _tag_result(value, provenance)
    text = "、".join(_line(item) for item in items)
    message = f"找到 {len(items)} 个{noun}：{text}。"
    if source == "mock":
        message += "空位、小时价格与24小时营业为自造模拟快照，非实时。"
    else:
        message += "高德未返回空位、营业时间与可靠的小时停车费，相关字段按未知处理。"
    message += NO_RESERVATION_NOTE
    if degraded:
        message += f"实时数据不可用（{detail or 'amap_unavailable'}），已降级展示模拟停车场，可稍后重试。"
    if price_note:
        message += price_note
    value = result(source=source, title="停车场", text=message, items=items,
                   degraded=degraded, detail=detail)
    return _tag_result(value, provenance)


def _mock_search(args: ParkingQuery, reason: str | None) -> ToolResult:
    city = normalize_city(args.city) if args.city else None
    area = args.area.strip() if args.area else None
    selected: list[PlaceItem] = []
    for row in fixture_items("parking"):
        if city is not None and normalize_city(str(row.get("city", ""))) != city:
            continue
        if area is not None and not _matches(row, area):
            continue
        selected.append(_fixture_place_item(row, degraded=reason is not None))
    ordered = sorted_items(selected, args.sort_by)
    shown = limited(ordered, args.limit)
    price_note = "按模拟小时价排序，非实时价格。" if args.sort_by == "price" else ""
    return _search_result(shown, source="mock", degraded=reason is not None, detail=reason,
                          price_note=price_note)


async def _parking_search(settings: Settings, amap: Amap, args: ParkingQuery) -> ToolResult:
    async def real() -> ToolResult:
        keywords = f"停车场 {args.area}" if args.area else "停车场"
        try:
            pois = await amap.text_search(keywords, city=args.city, limit=10)
        except ToolFailure as exc:
            if str(exc) != "amap_no_results":
                raise
            return _search_result((), source="real")
        items = [_real_place_item(poi) for poi in pois]
        ordered = sorted_items(items, args.sort_by)
        price_note = ""
        if args.sort_by == "price":
            price_note = "高德未返回小时停车费，未按价格排序。"
        value = _search_result(limited(ordered, args.limit), source="real", price_note=price_note)
        return value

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
        # "否" does not mean "closed": the data source only failed to mark 24h.
        return "是" if value else "否（仅表示未标注24小时营业，营业时间未知）"
    return SEMANTIC_LABELS.get(str(value), str(value))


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
    text = f"{label}详情：{body}。数据来源：{provenance}，提供方：{provider}。"
    if source == "real":
        text += "高德未返回停车位空余、营业时间与可靠的小时停车费，相关字段按未知处理。"
    else:
        text += "空位、小时价格与24小时营业为自造模拟快照，非实时。"
    return text + NO_RESERVATION_NOTE


def _fixture_detail(row: dict) -> ToolResult:
    label = str(row["label"])
    text = _detail_text(
        label, _fixture_attributes(row), str(row.get("address") or "") or None, PROVIDER, "mock",
    )
    value = result(source="mock", title=f"{label}详情", text=text)
    return _tag_result(value, _provenance("mock", unknowns=MOCK_UNKNOWNS))


def _target_provenance(item) -> Provenance:  # type: ignore[no-untyped-def]
    base = item.provenance
    if base is not None:
        # A detail reflects the same observation; only the result-level degraded
        # flag must stay False (the detail itself is not a degraded fallback).
        return Provenance(
            kind=base.kind, provider=base.provider, observed_at=base.observed_at,
            valid_until=base.valid_until, degraded=False, unknowns=base.unknowns,
        )
    source = str(item.source)
    unknowns = REAL_UNKNOWNS if source == "real" else MOCK_UNKNOWNS
    return _provenance(source, unknowns=unknowns)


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
    value = result(source=item.source, title=f"{item.label}详情", text=text)
    return _tag_result(value, _target_provenance(item))


def register(registry: Registry, settings: Settings, amap: Amap) -> None:
    """Register the parking search and parking lot detail tools."""

    async def search(context: ToolContext, args: ParkingQuery) -> ToolResult:
        return await _parking_search(settings, amap, args)

    async def detail(context: ToolContext, args: ParkingDetail) -> ToolResult:
        return await _parking_detail(context, args, settings)

    registry.register(Tool(
        "parking_search", Domain.PARKING,
        "Find parking lots by city, area keyword, price or distance. Live mode reports only real "
        "AMap fields, keeps free spaces/hours/tariff unknown and never invents availability or a "
        "reservation; mock elsewhere.",
        ParkingQuery, search,
    ))
    registry.register(Tool(
        "parking_detail", Domain.PARKING,
        "Show readable details for the interface-selected parking lot target. Mock mode may "
        "resolve a local lot ID; live mode requires a verified interface target. Suggestions "
        "only; no reservation or payment is performed.",
        ParkingDetail, detail,
    ))
