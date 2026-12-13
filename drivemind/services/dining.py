"""Dining domain tools (DSH S3 / F2 W05).

Live mode searches real AMap restaurant POIs with the server-side Web key and
only exposes fields the provider really returned (never invented price, rating
or distance). Development and contest modes answer from the self-authored
``dining.json`` fixture and are labelled ``source="mock"``; they never use the
network. A failed live search degrades to labelled mock data with a safe reason.

W05 provenance/unknown policy
-----------------------------
* Every result and item carries ``Provenance`` (simulated mock catalog or real
  AMap observation) with the observation window and explicit unknowns.
* Live AMap never returns open hours, queue or reservation availability; those
  fields are listed in per-item ``unknowns`` and never invented. Price/rating/
  distance are listed as unknown when the provider omitted them.
* Missing-field filtering semantics: a numeric filter (``max_price`` /
  ``min_rating``) only rejects items whose known value fails; items whose field
  is unknown stay visible but are explicitly flagged (per-item unknowns + text
  note) and sort last. This never turns "unknown" into "0", "free" or "fits".
* ``price_cny`` means AMap's average spend (``price_scope``), not a quote; no
  real reservation, order or payment exists. Mock distance is simulated;
  live distance is provider-reported (not a driving route length).

Details are rendered from an already-verified UI target. A bare restaurant ID is
only resolvable against the local fixture, so live mode requires an interface
target rather than reconstructing supposedly "real" provider data.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import Field

from drivemind.config import Settings
from drivemind.contracts import Domain, Mode, PlaceItem, Provenance, ToolResult, Wire
from drivemind.core.registry import Registry, Tool, ToolFailure
from drivemind.core.state import ToolContext

from .amap import Amap, Poi, with_amap
from .common import (
    empty_result, fmt_distance, limited, place_item, require_target, result, sorted_items, stable_id,
)
from .fixtures import fixture_items, load, normalize_city, resolve_query_city

DOMAIN = Domain.DINING.value
SOURCE = "mock"
PROVIDER = "fixture-dining"
REAL_PROVIDER = "amap"
REAL_NOTE = "未由高德返回的字段按未知处理。"
CATALOG = load("dining").get("catalog", {})
CATALOG_VERSION = str(CATALOG.get("version") or "w05-mock-1")
CATALOG_LICENSE = str(CATALOG.get("license") or "self-authored-mock-no-third-party")
PRICE_SCOPE = str(CATALOG.get("price_scope") or "average_spend_cny")
OBSERVED_AT = datetime.fromisoformat(str(CATALOG.get("observed_at") or "2026-12-13T00:00:00+08:00"))
VALID_UNTIL = datetime.fromisoformat(str(CATALOG.get("valid_until") or "2027-01-12T00:00:00+08:00"))
LIVE_TTL = timedelta(minutes=5)
#: Real-time facts the self-authored mock catalog cannot provide.
MOCK_ITEM_UNKNOWNS = ("current_open_state", "queue_wait_min", "reservation_availability")
#: Live AMap POI data never carries these facts.
LIVE_ITEM_UNKNOWNS = ("open_hours", "queue_wait_min", "reservation_availability")


class DiningQuery(Wire):
    keywords: str | None = Field(default=None, min_length=1, max_length=40)
    cuisine: str | None = Field(default=None, min_length=1, max_length=20)
    city: str | None = Field(default=None, min_length=1, max_length=30)
    max_price: int | None = Field(default=None, ge=1, le=10000, strict=True)
    min_rating: float | None = Field(default=None, ge=0, le=5, strict=True)
    sort_by: Literal["distance", "price", "rating"] | None = None
    limit: int = Field(default=5, ge=1, le=10, strict=True)


class DiningDetail(Wire):
    restaurant_id: str | None = Field(default=None, min_length=1, max_length=64)


def _mock_provenance(*, unknowns: tuple[str, ...] = ("live_provider_data",),
                     degraded: bool = False) -> Provenance:
    return Provenance(kind="simulated", provider=PROVIDER, observed_at=OBSERVED_AT,
                      valid_until=VALID_UNTIL, degraded=degraded, unknowns=unknowns)


def _real_provenance(*, observed_at: datetime, unknowns: tuple[str, ...] = ()) -> Provenance:
    return Provenance(kind="real", provider=REAL_PROVIDER, observed_at=observed_at,
                      valid_until=observed_at + LIVE_TTL, unknowns=unknowns)


def _tag_result(value: ToolResult, provenance: Provenance) -> ToolResult:
    return ToolResult.model_validate({**value.model_dump(), "provenance": provenance})


def _tag_item(item, provenance: Provenance):
    return type(item).model_validate({**item.model_dump(), "provenance": provenance})


# ---------------------------------------------------------------- mock data

def _rows() -> tuple[dict, ...]:
    return fixture_items("dining")


def _city(row: dict) -> str:
    return normalize_city(str(row.get("city") or ""))


def _tags(row: dict) -> list:
    tags = row.get("tags")
    return tags if isinstance(tags, list) else []


def _keywords(row: dict) -> str:
    parts = [
        str(row.get("label") or ""),
        str(row.get("address") or ""),
        str(row.get("cuisine") or ""),
        str(row.get("open_hours") or ""),
        " ".join(str(tag) for tag in _tags(row)),
    ]
    return " ".join(parts)


def _matches(row: dict, args: DiningQuery) -> bool:
    if args.city and _city(row) != normalize_city(args.city):
        return False
    if args.cuisine:
        needle = args.cuisine.strip().casefold()
        cuisine = str(row.get("cuisine") or "").casefold()
        if needle not in cuisine and cuisine not in needle:
            return False
    if args.keywords:
        needle = args.keywords.strip().casefold()
        if needle and needle not in _keywords(row).casefold():
            return False
    price = _row_number(row.get("price_cny"))
    if args.max_price is not None and price is not None and price > args.max_price:
        return False
    rating = _row_number(row.get("rating"))
    if args.min_rating is not None and rating is not None and rating < args.min_rating:
        return False
    return True


def _row_number(value: object) -> float | None:
    if type(value) in (int, float):
        return float(value)
    return None


def _to_item(row: dict) -> PlaceItem:
    attributes: dict[str, object] = {
        "city": _city(row),
        "cuisine": str(row.get("cuisine") or ""),
        "tags": ",".join(str(tag) for tag in _tags(row)),
        # Cross-domain candidate fields for trip/navigation/UI cards.
        "place_id": str(row["id"]),
        "price_scope": PRICE_SCOPE,
        "distance_kind": "simulated",
        "reservation_status": "not_supported",
        "catalog_version": CATALOG_VERSION,
        "license": CATALOG_LICENSE,
    }
    unknowns = list(MOCK_ITEM_UNKNOWNS)
    price = _row_number(row.get("price_cny"))
    if price is None:
        unknowns.append("price_cny")
    else:
        attributes["price_cny"] = int(price)
    rating = _row_number(row.get("rating"))
    if rating is None:
        unknowns.append("rating")
    else:
        attributes["rating"] = rating
    distance = _row_number(row.get("distance_m"))
    if distance is None:
        unknowns.append("distance_m")
    else:
        attributes["distance_m"] = int(distance)
    open_hours = str(row.get("open_hours") or "").strip()
    if open_hours:
        attributes["open_hours"] = open_hours
    else:
        unknowns.append("open_hours")
    item = place_item(
        item_id=str(row["id"]),
        label=str(row["label"]),
        source=SOURCE,
        provider=PROVIDER,
        domain=DOMAIN,
        kind="dining",
        longitude=float(row["longitude"]),
        latitude=float(row["latitude"]),
        address=str(row.get("address") or "") or None,
        attributes=attributes,
    )
    return _tag_item(item, _mock_provenance(unknowns=tuple(unknowns)))


def _summary_text(rows: list[dict], note: str | None = None,
                  notes: tuple[str, ...] = ()) -> str:
    parts = []
    for row in rows:
        price = _row_number(row.get("price_cny"))
        rating = _row_number(row.get("rating"))
        price_text = f"模拟人均{int(price)}元" if price is not None else "人均未知"
        rating_text = f"模拟评分{rating:.1f}" if rating is not None else "评分未知"
        parts.append(f"{row['label']}（{_city(row)}·{row['cuisine']}，{price_text}，{rating_text}）")
    suffix = f"（{note}）" if note else ""
    if notes:
        suffix += "（" + "；".join(notes) + "）"
    return (
        f"为你找到{len(rows)}家模拟餐厅：" + "；".join(parts)
        + f"。{suffix}以上为自造模拟数据（目录版本 {CATALOG_VERSION}）：人均消费为模拟均价，"
          "实时开门状态、排队与真实预约均为未知，不支持真实预订。"
    )


def _unknown_field_notes(rows: list[dict], args: DiningQuery) -> tuple[str, ...]:
    """Document the frozen filtering semantics when fixture fields are missing."""
    notes: list[str] = []
    if args.max_price is not None and any(
            _row_number(row.get("price_cny")) is None for row in rows):
        notes.append("模拟目录中有餐厅缺少人均消费，这些结果未按价格过滤（价格未知，不代表便宜或免费）")
    if args.min_rating is not None and any(
            _row_number(row.get("rating")) is None for row in rows):
        notes.append("模拟目录中有餐厅缺少评分，这些结果未按评分过滤（评分未知）")
    return tuple(notes)


def _mock_search(args: DiningQuery, reason: str | None) -> ToolResult:
    # Mock/contest only: resolve a general landmark or nearby/current hint to a
    # fixture city. Live search below keeps provider arguments untouched.
    resolution = resolve_query_city(args.city, args.keywords, args.cuisine)
    if resolution.conflict:
        value = empty_result(source=SOURCE, title="模拟餐厅", degraded=reason is not None,
                             detail=resolution.note or "city_landmark_conflict",
                             text=f"{resolution.note} 未返回可能不相关的地点。")
        return _tag_result(value, _mock_provenance(degraded=reason is not None))
    target = args
    if resolution.city is not None:
        target = args.model_copy(update={
            "city": resolution.city,
            "keywords": None if resolution.skip_near_filter or resolution.origin in {"landmark", "current_location"}
            else args.keywords,
        })
    rows = [row for row in _rows() if _matches(row, target)]
    if not rows and resolution.origin == "landmark" and args.keywords:
        target = args.model_copy(update={"city": resolution.city, "keywords": None})
        rows = [row for row in _rows() if _matches(row, target)]
    if not rows:
        note = f"（{resolution.note}）" if resolution.note else ""
        value = empty_result(
            source=SOURCE, title="模拟餐厅", degraded=reason is not None, detail=reason,
            text=f"没有找到符合条件的模拟餐厅，请调整城市、菜系、价格或评分条件。{note}"
                 "模拟数据不包含真实实时营业、排队或可预订状态。",
        )
        return _tag_result(value, _mock_provenance(degraded=reason is not None))
    items = sorted_items([_to_item(row) for row in rows], args.sort_by)
    selected = limited(items, args.limit)
    by_id = {stable_id(str(row["id"])): row for row in rows}
    ordered_rows = [by_id[item.id] for item in selected if item.id in by_id]
    notes = _unknown_field_notes(ordered_rows, args)
    text = _summary_text(ordered_rows, resolution.note, notes)
    if reason is not None:
        text += f"（真实数据暂不可用：{reason}，以下为明确标注的模拟数据。）"
    value = result(source=SOURCE, title="模拟餐厅", text=text,
                   items=selected, degraded=reason is not None, detail=reason)
    return _tag_result(value, _mock_provenance(degraded=reason is not None))


# ---------------------------------------------------------------- live data

def _amap_keywords(args: DiningQuery) -> str:
    parts = ["餐厅"]
    if args.cuisine:
        parts.append(args.cuisine.strip())
    if args.keywords:
        parts.append(args.keywords.strip())
    return " ".join(parts)


def _amap_item(poi: Poi, *, observed_at: datetime, requested_city: str | None) -> PlaceItem:
    """Only fields the provider returned. ``cost`` is AMap's average spend."""
    attributes: dict[str, object] = {}
    unknowns: list[str] = list(LIVE_ITEM_UNKNOWNS)
    if poi.distance_m is not None:
        attributes["distance_m"] = poi.distance_m
    else:
        unknowns.append("distance_m")
    if poi.rating is not None:
        attributes["rating"] = poi.rating
    else:
        unknowns.append("rating")
    if poi.cost is not None:
        attributes["price_cny"] = poi.cost
    else:
        unknowns.append("price_cny")
    if poi.typecode:
        attributes["typecode"] = poi.typecode
    if requested_city:
        attributes["city"] = normalize_city(requested_city)
    attributes.update({
        "place_id": stable_id("amap", poi.id),
        "price_scope": PRICE_SCOPE,
        "distance_kind": "provider_reported",
        "reservation_status": "not_supported",
    })
    item = place_item(
        item_id=stable_id("amap", poi.id),
        label=poi.name,
        source="real",
        provider=REAL_PROVIDER,
        domain=DOMAIN,
        kind="dining",
        longitude=poi.location.longitude,
        latitude=poi.location.latitude,
        crs=poi.location.crs,
        address=poi.address,
        attributes=attributes,
    )
    return _tag_item(item, _real_provenance(observed_at=observed_at, unknowns=tuple(unknowns)))


def _filter_real(items: list[PlaceItem], args: DiningQuery) -> tuple[list[PlaceItem], list[str]]:
    """Apply numeric filters only to known values; unknown values stay visible.

    Unknown price/rating never satisfies or fails a numeric filter and is never
    silently turned into a value: such items are kept, flagged through their
    provenance unknowns, and the result text states that the filter was partial.
    """
    notes: list[str] = []
    kept: list[PlaceItem] = []
    price_unknown = False
    rating_unknown = False
    for item in items:
        price = item.attributes.get("price_cny")
        rating = item.attributes.get("rating")
        if args.max_price is not None:
            if type(price) in (int, float):
                if price > args.max_price:
                    continue
            else:
                price_unknown = True
        if args.min_rating is not None:
            if type(rating) in (int, float):
                if rating < args.min_rating:
                    continue
            else:
                rating_unknown = True
        kept.append(item)
    if price_unknown:
        notes.append("高德未返回部分餐厅的人均消费，这些结果未按价格过滤（价格未知，不代表便宜或免费）。")
    if rating_unknown:
        notes.append("高德未返回部分餐厅的评分，这些结果未按评分过滤（评分未知）。")
    return kept, notes


def _real_line(item: PlaceItem) -> str:
    parts: list[str] = []
    price = item.attributes.get("price_cny")
    if type(price) in (int, float):
        parts.append(f"人均约{int(round(price))}元")
    else:
        parts.append("人均消费未知")
    rating = item.attributes.get("rating")
    if type(rating) in (int, float):
        parts.append(f"评分{float(rating):.1f}")
    else:
        parts.append("评分未知")
    distance = item.attributes.get("distance_m")
    if type(distance) in (int, float):
        parts.append(f"距你约{fmt_distance(int(distance))}")
    else:
        parts.append("距离未知")
    return f"{item.label}（{'，'.join(parts)}）"


def _real_summary(items: list[PlaceItem], notes: list[str]) -> str:
    if not items:
        return "高德返回的餐厅都不满足当前城市、菜系、价格或评分条件（缺失字段按未知处理）。"
    text = "、".join(_real_line(item) for item in items)
    tail = (REAL_NOTE + "".join(notes)
            + "开门状态、排队与真实预订均未知，本结果不构成预订。")
    return f"为你找到{len(items)}家餐厅（高德地图实时数据）：{text}。{tail}"


async def _real_search(amap: Amap, args: DiningQuery) -> ToolResult:
    observed_at = datetime.now(UTC)
    try:
        pois = await amap.text_search(_amap_keywords(args), city=args.city, limit=10)
    except ToolFailure as exc:
        if str(exc) != "amap_no_results":
            raise
        value = empty_result(source="real", title="餐厅", text="高德地图未找到符合条件的餐厅。")
        return _tag_result(value, _real_provenance(observed_at=observed_at))
    items = [_amap_item(poi, observed_at=observed_at, requested_city=args.city) for poi in pois]
    filtered, notes = _filter_real(items, args)
    ordered = sorted_items(filtered, args.sort_by)
    shown = limited(ordered, args.limit)
    if not shown:
        value = empty_result(source="real", title="餐厅", text=_real_summary([], notes))
        return _tag_result(value, _real_provenance(observed_at=observed_at))
    value = result(source="real", title="餐厅", text=_real_summary(shown, notes), items=shown)
    return _tag_result(value, _real_provenance(observed_at=observed_at))


# ---------------------------------------------------------------- details

def _detail_text(item) -> str:
    attributes = item.attributes
    city = str(attributes.get("city") or "")
    cuisine = str(attributes.get("cuisine") or "")
    headline = item.label + (f"（{city}·{cuisine}）" if city or cuisine else "")
    parts = [headline]
    if item.address:
        parts.append(item.address)
    price = attributes.get("price_cny")
    if type(price) in (int, float):
        parts.append(f"人均约{int(round(float(price)))}元（平均消费口径）")
    else:
        parts.append("人均消费未知")
    rating = attributes.get("rating")
    if type(rating) in (int, float):
        parts.append(f"评分{float(rating):.1f}")
    else:
        parts.append("评分未知")
    distance = attributes.get("distance_m")
    if type(distance) in (int, float):
        parts.append(f"距你约{fmt_distance(int(distance))}")
    else:
        parts.append("距离未知")
    hours = attributes.get("open_hours")
    if hours:
        parts.append(f"营业时间{hours}")
    else:
        parts.append("实时开门状态未知")
    provenance_text = "自造模拟数据" if item.source == "mock" else "高德地图实时数据"
    version = attributes.get("catalog_version")
    version_text = f"（版本 {version}）" if version else ""
    text = "；".join(parts) + (
        f"。数据来源：{provenance_text}{version_text}；"
        "仅提供地点信息，不提供真实预订或交易。"
    )
    if item.source == "mock":
        text += "模拟数据不支持真实预订，排队与实时开门状态为未知。"
    else:
        text += "高德未返回排队、开门状态与预约能力，未知字段不会臆造。"
    return text


def _detail_provenance(item: PlaceItem) -> Provenance:
    if item.provenance is not None:
        return item.provenance
    if item.source == "real":
        return Provenance(kind="real", provider=REAL_PROVIDER)
    return _mock_provenance(unknowns=MOCK_ITEM_UNKNOWNS)


def _find(restaurant_id: str) -> dict | None:
    return next((row for row in _rows() if str(row["id"]) == restaurant_id), None)


async def _dining_detail(context: ToolContext, args: DiningDetail, settings: Settings) -> ToolResult:
    if context.ui_target is not None:
        item = require_target(context, domain=DOMAIN, kinds=("dining",))
        value = result(source=item.source, title=f"{item.label}详情", text=_detail_text(item), items=[item])
        return _tag_result(value, _detail_provenance(item))
    if settings.mode == Mode.LIVE:
        # A bare real POI identifier cannot be re-read without its provider data.
        raise ToolFailure("ui_target_missing")
    if args.restaurant_id:
        row = _find(args.restaurant_id)
        if row is None:
            raise ToolFailure("restaurant_not_found")
        item = _to_item(row)
        value = result(source=SOURCE, title="餐厅详情", text=_detail_text(item), items=[item])
        return _tag_result(value, _detail_provenance(item))
    raise ToolFailure("ui_target_missing")


def register(registry: Registry, settings: Settings, amap: Amap) -> None:
    """Register the dining search and detail tools."""

    async def search(context: ToolContext, args: DiningQuery) -> ToolResult:
        del context  # read-only tool: no vehicle change is staged
        if settings.mode == Mode.LIVE:
            return await with_amap(settings, amap,
                                   lambda: _real_search(amap, args),
                                   lambda reason: _mock_search(args, reason))
        return _mock_search(args, None)

    async def detail(context: ToolContext, args: DiningDetail) -> ToolResult:
        return await _dining_detail(context, args, settings)

    registry.register(Tool(
        "dining_search", Domain.DINING,
        "Search restaurants by city, cuisine, keyword, average price, rating or distance. Live "
        "mode uses real AMap POI data and labels unknown fields; mock elsewhere.",
        DiningQuery, search,
    ))
    registry.register(Tool(
        "dining_detail", Domain.DINING,
        "Show restaurant details from the verified interface target. Mock mode may resolve a local "
        "restaurant ID; live mode requires an interface target.",
        DiningDetail, detail,
    ))
