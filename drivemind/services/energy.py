"""Energy domain tools (DSH S3/S4): charging stations and fuel stations.

Live mode uses AMap POI search with the server-side Web key and only exposes
fields the provider really returned (never invented charger availability, fuel
price or queue state). Development and contest modes answer from the
self-authored ``energy.json`` / ``fuel.json`` fixtures and are labelled
``source="mock"``; they never use the network. Details are rendered from an
already-verified UI target; a bare station ID is only resolvable against the
local fixture. No tool mutates the simulated vehicle or performs a purchase.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import Field

from drivemind.config import Settings
from drivemind.contracts import Domain, Mode, PlaceItem, Provenance, Source, ToolResult, Wire
from drivemind.contracts_v4 import ChargingCandidate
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
from .fixtures import fixture_items, normalize_city, resolve_query_city

PROVIDER = "fixture-energy"
FUEL_PROVIDER = "fixture-fuel"
DOMAIN = Domain.ENERGY.value
FIXTURE_FIELDS = ("id", "label", "address", "tags")
PROVENANCE = {"mock": "模拟数据", "real": "高德地图实时数据", "cache": "缓存数据", "simulator": "模拟器数据"}
DETAIL_LABELS = {
    "city": "城市",
    "distance_m": "距离",
    "price_cny": "电价",
    "rating": "评分",
    "fast_chargers": "快充桩",
    "slow_chargers": "慢充桩",
    "available_chargers": "可用充电桩",
    "connector_types": "充电接口",
    "hours": "营业时间",
    "tags": "标签",
    "typecode": "类型编码",
}
CONNECTOR_NAMES = {"fast": "快充", "slow": "慢充"}
# Deterministic simulated observation time keeps repeat mock runs byte-stable.
SIMULATED_OBSERVED_AT = datetime(2026, 12, 13, 0, 0, tzinfo=UTC)
LIVE_CHARGING_UNKNOWNS = (
    "price_cny", "available_chargers", "fast_chargers", "slow_chargers",
    "charging_power_kw", "connector_types", "hours",
)


def _provenance(source: Source, *, observed_at: datetime | None = None,
                valid_for: timedelta = timedelta(minutes=10),
                unknowns: tuple[str, ...] = (), degraded: bool = False) -> Provenance:
    if source == "mock":
        return Provenance(kind="simulated", provider=PROVIDER, observed_at=observed_at,
                          valid_until=(observed_at + valid_for) if observed_at else None,
                          unknowns=unknowns, degraded=degraded)
    if source == "real":
        return Provenance(kind="real", provider="amap", observed_at=observed_at,
                          valid_until=(observed_at + valid_for) if observed_at else None,
                          unknowns=unknowns, degraded=degraded)
    if source == "cache":
        return Provenance(kind="cached", provider="amap", observed_at=observed_at,
                          valid_until=(observed_at + valid_for) if observed_at else None,
                          unknowns=unknowns, degraded=degraded)
    return Provenance(kind="simulated", provider=PROVIDER, observed_at=observed_at,
                      unknowns=unknowns, degraded=degraded)


def charging_candidate_from_place(
    item: PlaceItem,
    *,
    added_energy_kwh: float | None = None,
    charge_s: int | None = None,
    detour_m: int | None = None,
    connector: str | None = None,
    power_kw: float | None = None,
    observed_at: datetime | None = None,
) -> ChargingCandidate:
    """Adapt a station POI to ChargingCandidate without inventing provider data.

    Mock fields stay simulated; real AMap results keep availability/ports/power/
    tariff/connector unknown, and generic AMap cost is never used as a tariff.
    """
    observed = observed_at or datetime.now(UTC)
    attributes = item.attributes
    if item.source == "mock":
        availability = "available" if int(attributes.get("available_chargers") or 0) > 0 else "unknown"
        ports = attributes.get("available_chargers")
        price = attributes.get("price_cny")
        tariff = float(price) if type(price) in (int, float) and price >= 0 else None
        connector_value = connector
        provenance = _provenance("mock", observed_at=observed_at or SIMULATED_OBSERVED_AT)
        assumptions = ("simulated_station_state",)
    else:
        availability = "unknown"
        ports = None
        tariff = None
        connector_value = None
        provenance = _provenance("real", observed_at=observed,
                                 unknowns=("availability", "available_ports", "power_kw",
                                           "tariff_cny_per_kwh", "connector"))
        assumptions = ("provider_does_not_return_charging_state",)
    estimated_cost = (added_energy_kwh * tariff
                      if added_energy_kwh is not None and tariff is not None else None)
    return ChargingCandidate(
        station_id=item.id, availability=availability, provenance=provenance,
        available_ports=ports if type(ports) is int else None,
        power_kw=power_kw if item.source == "mock" and power_kw is not None else None,
        tariff_cny_per_kwh=tariff, connector=connector_value,
        detour_m=detour_m, added_energy_kwh=added_energy_kwh, charge_s=charge_s,
        estimated_cost_cny=estimated_cost, assumptions=assumptions,
    )


class EnergyQuery(Wire):
    city: str | None = Field(default=None, min_length=1, max_length=30)
    near: str | None = Field(default=None, min_length=1, max_length=40)
    connector: Literal["fast", "slow", "any"] = "any"
    min_available: int | None = Field(default=None, ge=0, le=100, strict=True)
    sort_by: Literal["distance", "price", "rating"] | None = None
    limit: int = Field(default=5, ge=1, le=10, strict=True)


class EnergyDetail(Wire):
    station_id: str | None = Field(default=None, min_length=1, max_length=64)


class FuelQuery(Wire):
    city: str | None = Field(default=None, min_length=1, max_length=30)
    near: str | None = Field(default=None, min_length=1, max_length=40)
    sort_by: Literal["distance", "price", "rating"] | None = None
    limit: int = Field(default=5, ge=1, le=10, strict=True)


class FuelDetail(Wire):
    station_id: str | None = Field(default=None, min_length=1, max_length=64)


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
    """Nearby filter: the query must appear as a whole in one searchable field."""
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
        "rating": row.get("rating"),
        "fast_chargers": row.get("fast_chargers"),
        "slow_chargers": row.get("slow_chargers"),
        "available_chargers": row.get("available_chargers"),
        "connector_types": _joiner(row.get("connector_types")),
        "hours": row.get("hours"),
        "tags": _joiner(row.get("tags")),
    }


def _amap_attributes(poi: Poi) -> dict[str, object]:
    """Only the fields the provider actually returned; availability is unknown."""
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
        parts.append(f"{_fmt_number(price)}元/度")
    available = item.attributes.get("available_chargers")
    if type(available) is int:
        parts.append(f"可用{available}个")
    return f"{item.label}（{'，'.join(parts)}）" if parts else item.label


def _search_result(items, *, source: str, degraded: bool = False, detail: str | None = None,
                   suffix: str = "") -> ToolResult:
    if not items:
        noun = "模拟充电站" if source == "mock" else "充电站"
        return empty_result(source=source, title="充电站", text=f"未找到符合条件的{noun}。",
                            degraded=degraded, detail=detail)
    noun = "模拟充电站" if source == "mock" else "充电站"
    text = "、".join(_line(item) for item in items)
    return result(source=source, title="充电站", text=f"找到 {len(items)} 个{noun}：{text}。{suffix}",
                  items=items, degraded=degraded, detail=detail)


def _mock_charging(args: EnergyQuery, reason: str | None) -> ToolResult:
    # Mock/contest only: resolve general landmarks / nearby hints to a fixture
    # city explicitly; live AMap search below never uses this resolver.
    resolution = resolve_query_city(args.city, args.near)
    if resolution.conflict:
        return empty_result(source="mock", title="充电站", degraded=reason is not None,
                            detail=resolution.note or "city_landmark_conflict",
                            text=f"{resolution.note} 未返回可能不相关的地点。")
    city = resolution.city
    near = args.near.strip() if args.near else None

    def collect(use_near: bool) -> list[PlaceItem]:
        rows: list[PlaceItem] = []
        for row in fixture_items("energy"):
            if city is not None and normalize_city(str(row.get("city", ""))) != normalize_city(city):
                continue
            if use_near and near is not None and not _matches(row, near):
                continue
            if args.connector == "fast" and int(row.get("fast_chargers") or 0) < 1:
                continue
            if args.connector == "slow" and int(row.get("slow_chargers") or 0) < 1:
                continue
            if args.min_available is not None and int(row.get("available_chargers") or 0) < args.min_available:
                continue
            rows.append(place_item(
                item_id=stable_id(row["id"]),
                label=str(row["label"]),
                source="mock",
                provider=PROVIDER,
                domain=DOMAIN,
                longitude=float(row["longitude"]),
                latitude=float(row["latitude"]),
                address=str(row.get("address") or "") or None,
                attributes=_fixture_attributes(row),
                provenance=_provenance("mock", observed_at=SIMULATED_OBSERVED_AT),
            ))
        return rows

    selected = collect(use_near=not resolution.skip_near_filter)
    if not selected and near is not None and resolution.origin in {"landmark", "current_location"}:
        selected = collect(use_near=False)
    ordered = sorted_items(selected, args.sort_by)
    shown = limited(ordered, args.limit)
    return _search_result(shown, source="mock", degraded=reason is not None, detail=reason,
                          suffix=resolution.note or "")


async def _energy_charging(settings: Settings, amap: Amap, args: EnergyQuery) -> ToolResult:
    async def real() -> ToolResult:
        keywords = f"充电站 {args.near}" if args.near else "充电站"
        try:
            pois = await amap.text_search(keywords, city=args.city, limit=10)
        except ToolFailure as exc:
            if str(exc) != "amap_no_results":
                raise
            return empty_result(source="real", title="充电站", text="高德地图未找到符合条件的充电站。")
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
                provenance=_provenance("real", observed_at=datetime.now(UTC),
                                       unknowns=LIVE_CHARGING_UNKNOWNS),
            )
            for poi in pois
        ]
        ordered = sorted_items(items, args.sort_by)
        shown = limited(ordered, args.limit)
        notes = []
        if args.sort_by == "price":
            notes.append("高德未返回每千瓦时充电价格，未按价格排序。")
        if args.connector != "any":
            notes.append("高德未返回充电类型，未按类型过滤。")
        if args.min_available is not None:
            notes.append("高德未返回可用充电桩数量，未按可用数过滤。")
        return _search_result(shown, source="real", suffix="".join(notes))

    return await with_amap(settings, amap, real, lambda reason: _mock_charging(args, reason))


def _connector_text(value: str) -> str:
    return "、".join(CONNECTOR_NAMES.get(part, part) for part in value.split("、") if part)


def _readable(key: str, value: object) -> str:
    if key == "distance_m":
        return fmt_distance(int(value))  # type: ignore[arg-type]
    if key == "price_cny":
        return f"{_fmt_number(value)}元/度"
    if key == "rating":
        return f"{_fmt_number(value)}分"
    if key in {"fast_chargers", "slow_chargers", "available_chargers"}:
        return f"{value}个"
    if key == "connector_types":
        return _connector_text(str(value))
    if isinstance(value, bool):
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


async def _energy_station_detail(context: ToolContext, args: EnergyDetail,
                                 settings: Settings) -> ToolResult:
    if context.ui_target is None:
        if settings.mode == Mode.LIVE:
            # Never rebuild supposedly "real" provider data from a bare identifier.
            raise ToolFailure("ui_target_missing")
        if args.station_id is None:
            raise ToolFailure("ui_target_missing")
        row = next((row for row in fixture_items("energy")
                    if str(row.get("id")) == args.station_id), None)
        if row is None:
            raise ToolFailure("station_not_found")
        return _fixture_detail(row)
    item = require_target(context, domain=DOMAIN, kinds=("poi",))
    address = item.address if isinstance(item, PlaceItem) else None
    text = _detail_text(item.label, item.attributes, address, item.provider, item.source)
    return result(source=item.source, title=f"{item.label}详情", text=text)


# ---------------------------------------------------------------- fuel stations

FUEL_NOTE = "高德未返回实时油价与枪位状态，均按未知处理。"
FUEL_DETAIL_LABELS = {
    "city": "城市",
    "distance_m": "距离",
    "price_cny": "92号汽油参考价",
    "rating": "评分",
    "fuel_types": "油品种类",
    "hours": "营业时间",
    "tags": "标签",
    "typecode": "类型编码",
}


def _fuel_rows() -> tuple[dict, ...]:
    return fixture_items("fuel")


def _fuel_fixture_attributes(row: dict) -> dict[str, object]:
    return {
        "category": "fuel",
        "city": row.get("city"),
        "distance_m": row.get("distance_m"),
        "price_cny": row.get("price_cny"),
        "rating": row.get("rating"),
        "fuel_types": _joiner(row.get("fuel_types")),
        "hours": row.get("hours"),
        "tags": _joiner(row.get("tags")),
    }


def _fuel_item(row: dict) -> PlaceItem:
    return place_item(
        item_id=stable_id(row["id"]),
        label=str(row["label"]),
        source="mock",
        provider=FUEL_PROVIDER,
        domain=DOMAIN,
        longitude=float(row["longitude"]),
        latitude=float(row["latitude"]),
        address=str(row.get("address") or "") or None,
        attributes=_fuel_fixture_attributes(row),
        provenance=_provenance("mock", observed_at=SIMULATED_OBSERVED_AT),
    )


def _amap_fuel_attributes(poi: Poi) -> dict[str, object]:
    """Only fields AMap really returned; category is our own query classification."""
    attributes: dict[str, object] = {"category": "fuel"}
    if poi.distance_m is not None:
        attributes["distance_m"] = poi.distance_m
    if poi.rating is not None:
        attributes["rating"] = poi.rating
    if poi.typecode:
        attributes["typecode"] = poi.typecode
    return attributes


def _amap_fuel_item(poi: Poi) -> PlaceItem:
    return place_item(
        item_id=stable_id("amap", poi.id),
        label=poi.name,
        source="real",
        provider="amap",
        domain=DOMAIN,
        longitude=poi.location.longitude,
        latitude=poi.location.latitude,
        crs=poi.location.crs,
        address=poi.address,
        attributes=_amap_fuel_attributes(poi),
        provenance=_provenance("real", observed_at=datetime.now(UTC),
                               unknowns=("price_cny", "fuel_types", "hours")),
    )


def _fuel_line(item: PlaceItem) -> str:
    parts: list[str] = []
    distance = item.attributes.get("distance_m")
    if type(distance) in (int, float):
        parts.append(fmt_distance(int(distance)))
    price = item.attributes.get("price_cny")
    if type(price) in (int, float):
        parts.append(f"92号约{_fmt_number(price)}元/升")
    fuel_types = item.attributes.get("fuel_types")
    if isinstance(fuel_types, str) and fuel_types:
        parts.append(fuel_types)
    return f"{item.label}（{'，'.join(parts)}）" if parts else item.label


def _fuel_summary(items: list[PlaceItem], *, source: str, degraded: bool = False,
                  detail: str | None = None, notes: str = "") -> ToolResult:
    if not items:
        noun = "模拟加油站" if source == "mock" else "加油站"
        return empty_result(source=source, title="加油站", text=f"未找到符合条件的{noun}。",
                            degraded=degraded, detail=detail)
    noun = "模拟加油站" if source == "mock" else "加油站（高德地图实时数据）"
    text = "、".join(_fuel_line(item) for item in items)
    suffix = notes or ("" if source == "mock" else FUEL_NOTE)
    return result(source=source, title="加油站", text=f"找到 {len(items)} 个{noun}：{text}。{suffix}",
                  items=items, degraded=degraded, detail=detail)


def _mock_fuel(args: FuelQuery, reason: str | None) -> ToolResult:
    # Mock/contest only: resolve a general landmark/nearby hint to its fixture
    # city and use city-level rows; the self-authored data has no real POI/street
    # labels, so the near hint is not a required substring for known landmarks.
    resolution = resolve_query_city(args.city, args.near)
    if resolution.conflict:
        return empty_result(source="mock", title="加油站", degraded=reason is not None,
                            detail=resolution.note or "city_landmark_conflict",
                            text=f"{resolution.note} 未返回可能不相关的地点。")
    city = resolution.city
    near = args.near.strip() if args.near else None

    def collect(use_near: bool) -> list[PlaceItem]:
        rows: list[PlaceItem] = []
        for row in _fuel_rows():
            if city is not None and normalize_city(str(row.get("city", ""))) != normalize_city(city):
                continue
            if use_near and near is not None and not _matches(row, near):
                continue
            rows.append(_fuel_item(row))
        return rows

    selected = collect(use_near=not resolution.skip_near_filter)
    if not selected and near is not None and resolution.origin in {"landmark", "current_location"}:
        selected = collect(use_near=False)
    ordered = sorted_items(selected, args.sort_by)
    shown = limited(ordered, args.limit)
    return _fuel_summary(shown, source="mock", degraded=reason is not None, detail=reason,
                         notes=resolution.note or "")


async def _energy_fuel_search(settings: Settings, amap: Amap, args: FuelQuery) -> ToolResult:
    async def real() -> ToolResult:
        keywords = f"加油站 {args.near}" if args.near else "加油站"
        try:
            pois = await amap.text_search(keywords, city=args.city, limit=10)
        except ToolFailure as exc:
            if str(exc) != "amap_no_results":
                raise
            return empty_result(source="real", title="加油站", text="高德地图未找到符合条件的加油站。")
        items = [_amap_fuel_item(poi) for poi in pois]
        ordered = sorted_items(items, args.sort_by)
        shown = limited(ordered, args.limit)
        return _fuel_summary(shown, source="real")

    return await with_amap(settings, amap, real, lambda reason: _mock_fuel(args, reason))


def _fuel_detail_text(label: str, attributes: dict, address: str | None, provider: str,
                      source: Source) -> str:
    parts: list[str] = []
    if address:
        parts.append(f"地址：{address}")
    for key, value in attributes.items():
        if key in {ATTRIBUTE_DOMAIN, "category", "address"} or value is None:
            continue
        if key == "distance_m":
            rendered = fmt_distance(int(value))  # type: ignore[arg-type]
        elif key == "price_cny":
            rendered = f"92号约{_fmt_number(value)}元/升"
        elif key == "rating":
            rendered = f"{_fmt_number(value)}分"
        else:
            rendered = str(value)
        parts.append(f"{FUEL_DETAIL_LABELS.get(key, key)}：{rendered}")
    body = "；".join(parts) if parts else "暂无更多信息"
    provenance = PROVENANCE.get(str(source), str(source))
    suffix = "" if source == "mock" else FUEL_NOTE
    return f"{label}详情：{body}。数据来源：{provenance}，提供方：{provider}。{suffix}"


def _fixture_fuel_detail(row: dict) -> ToolResult:
    label = str(row["label"])
    text = _fuel_detail_text(label, _fuel_fixture_attributes(row),
                             str(row.get("address") or "") or None, FUEL_PROVIDER, "mock")
    return result(source="mock", title=f"{label}详情", text=text)


async def _fuel_detail(context: ToolContext, args: FuelDetail, settings: Settings) -> ToolResult:
    if context.ui_target is not None:
        item = require_target(context, domain=DOMAIN, kinds=("poi",))
        if item.attributes.get("category") != "fuel":
            raise ToolFailure("ui_target_invalid")
        address = item.address if isinstance(item, PlaceItem) else None
        text = _fuel_detail_text(item.label, item.attributes, address, item.provider, item.source)
        return result(source=item.source, title=f"{item.label}详情", text=text)
    if settings.mode == Mode.LIVE:
        raise ToolFailure("ui_target_missing")
    if args.station_id is None:
        raise ToolFailure("ui_target_missing")
    row = next((row for row in _fuel_rows() if str(row.get("id")) == args.station_id), None)
    if row is None:
        raise ToolFailure("station_not_found")
    return _fixture_fuel_detail(row)


def register(registry: Registry, settings: Settings, amap: Amap) -> None:
    """Register the charging and fuel station search/detail tools."""

    async def charging(context: ToolContext, args: EnergyQuery) -> ToolResult:
        return await _energy_charging(settings, amap, args)

    async def detail(context: ToolContext, args: EnergyDetail) -> ToolResult:
        return await _energy_station_detail(context, args, settings)

    async def fuel_search(context: ToolContext, args: FuelQuery) -> ToolResult:
        del context  # read-only tool: no vehicle change is staged
        return await _energy_fuel_search(settings, amap, args)

    async def fuel_detail(context: ToolContext, args: FuelDetail) -> ToolResult:
        return await _fuel_detail(context, args, settings)

    registry.register(Tool(
        "energy_charging", Domain.ENERGY,
        "Find EV charging stations by city, nearby keyword, connector type, price, rating or "
        "availability. Live mode reports only real AMap fields; mock elsewhere.",
        EnergyQuery, charging,
    ))
    registry.register(Tool(
        "energy_station_detail", Domain.ENERGY,
        "Show readable details for the interface-selected charging station target. Mock mode may "
        "resolve a local station ID; live mode requires a verified interface target.",
        EnergyDetail, detail,
    ))
    registry.register(Tool(
        "energy_fuel_search", Domain.ENERGY,
        "Find petrol/gas stations by city, nearby keyword, distance, fuel price or rating. Live "
        "mode uses real AMap POI data and keeps unreturned fuel prices unknown; mock elsewhere.",
        FuelQuery, fuel_search,
    ))
    registry.register(Tool(
        "energy_fuel_detail", Domain.ENERGY,
        "Show readable details for the interface-selected fuel station target. Mock mode may "
        "resolve a local fuel station ID; live mode requires a verified interface target.",
        FuelDetail, fuel_detail,
    ))

