"""Dining domain tools (DSH S3/S4).

Live mode searches real AMap restaurant POIs with the server-side Web key and
only exposes fields the provider really returned (never invented price, rating
or distance). Development and contest modes answer from the self-authored
``dining.json`` fixture and are labelled ``source="mock"``; they never use the
network. A failed live search degrades to labelled mock data with a safe reason.

Details are rendered from an already-verified UI target. A bare restaurant ID is
only resolvable against the local fixture, so live mode requires an interface
target rather than reconstructing supposedly "real" provider data. No tool
performs a reservation, order or payment and none mutates the simulated vehicle.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from drivemind.config import Settings
from drivemind.contracts import Domain, Mode, PlaceItem, ToolResult, Wire
from drivemind.core.registry import Registry, Tool, ToolFailure
from drivemind.core.state import ToolContext

from .amap import Amap, Poi, with_amap
from .common import (
    empty_result, fmt_distance, limited, place_item, require_target, result, sorted_items, stable_id,
)
from .fixtures import fixture_items, normalize_city, resolve_query_city

DOMAIN = Domain.DINING.value
SOURCE = "mock"
PROVIDER = "fixture-dining"
REAL_PROVIDER = "amap"
REAL_NOTE = "未由高德返回的字段按未知处理。"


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
    if args.max_price is not None and int(row["price_cny"]) > args.max_price:
        return False
    if args.min_rating is not None and float(row["rating"]) < args.min_rating:
        return False
    return True


def _to_item(row: dict) -> PlaceItem:
    return place_item(
        item_id=str(row["id"]),
        label=str(row["label"]),
        source=SOURCE,
        provider=PROVIDER,
        domain=DOMAIN,
        kind="dining",
        longitude=float(row["longitude"]),
        latitude=float(row["latitude"]),
        address=str(row.get("address") or "") or None,
        attributes={
            "city": _city(row),
            "cuisine": str(row.get("cuisine") or ""),
            "price_cny": int(row["price_cny"]),
            "rating": float(row["rating"]),
            "distance_m": int(row["distance_m"]),
            "open_hours": str(row.get("open_hours") or ""),
            "tags": ",".join(str(tag) for tag in _tags(row)),
        },
    )


def _summary_text(rows: list[dict], note: str | None = None) -> str:
    parts = [
        f"{row['label']}（{_city(row)}·{row['cuisine']}，人均{int(row['price_cny'])}元，"
        f"评分{float(row['rating']):.1f}）"
        for row in rows
    ]
    suffix = f"（{note}）" if note else ""
    return f"为你找到{len(rows)}家模拟餐厅：" + "；".join(parts) + f"。{suffix}以上为自造模拟数据。"


def _mock_search(args: DiningQuery, reason: str | None) -> ToolResult:
    # Mock/contest only: resolve a general landmark or nearby/current hint to a
    # fixture city. Live search below keeps provider arguments untouched.
    resolution = resolve_query_city(args.city, args.keywords, args.cuisine)
    if resolution.conflict:
        return empty_result(source=SOURCE, title="模拟餐厅", degraded=reason is not None,
                            detail=resolution.note or "city_landmark_conflict",
                            text=f"{resolution.note} 未返回可能不相关的地点。")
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
        return empty_result(
            source=SOURCE, title="模拟餐厅", degraded=reason is not None, detail=reason,
            text=f"没有找到符合条件的模拟餐厅，请调整城市、菜系、价格或评分条件。{note}",
        )
    items = sorted_items([_to_item(row) for row in rows], args.sort_by)
    selected = limited(items, args.limit)
    by_id = {stable_id(str(row["id"])): row for row in rows}
    ordered_rows = [by_id[item.id] for item in selected if item.id in by_id]
    return result(source=SOURCE, title="模拟餐厅", text=_summary_text(ordered_rows, resolution.note),
                  items=selected, degraded=reason is not None, detail=reason)


# ---------------------------------------------------------------- live data

def _amap_keywords(args: DiningQuery) -> str:
    parts = ["餐厅"]
    if args.cuisine:
        parts.append(args.cuisine.strip())
    if args.keywords:
        parts.append(args.keywords.strip())
    return " ".join(parts)


def _amap_item(poi: Poi) -> PlaceItem:
    """Only fields the provider returned. ``cost`` is AMap's average spend."""
    attributes: dict[str, object] = {}
    if poi.distance_m is not None:
        attributes["distance_m"] = poi.distance_m
    if poi.rating is not None:
        attributes["rating"] = poi.rating
    if poi.cost is not None:
        attributes["price_cny"] = poi.cost
    if poi.typecode:
        attributes["typecode"] = poi.typecode
    return place_item(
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


def _filter_real(items: list[PlaceItem], args: DiningQuery) -> tuple[list[PlaceItem], list[str]]:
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
        notes.append("高德未返回部分餐厅的人均消费，这些结果未按价格过滤。")
    if rating_unknown:
        notes.append("高德未返回部分餐厅的评分，这些结果未按评分过滤。")
    return kept, notes


def _real_line(item: PlaceItem) -> str:
    parts: list[str] = []
    price = item.attributes.get("price_cny")
    if type(price) in (int, float):
        parts.append(f"人均约{int(round(price))}元")
    rating = item.attributes.get("rating")
    if type(rating) in (int, float):
        parts.append(f"评分{float(rating):.1f}")
    distance = item.attributes.get("distance_m")
    if type(distance) in (int, float):
        parts.append(f"距你约{fmt_distance(int(distance))}")
    return f"{item.label}（{'，'.join(parts)}）" if parts else item.label


def _real_summary(items: list[PlaceItem], notes: list[str]) -> str:
    if not items:
        return "高德返回的餐厅都不满足当前城市、菜系、价格或评分条件（缺失字段按未知处理）。"
    text = "、".join(_real_line(item) for item in items)
    tail = REAL_NOTE + "".join(notes)
    return f"为你找到{len(items)}家餐厅（高德地图实时数据）：{text}。{tail}"


async def _real_search(amap: Amap, args: DiningQuery) -> ToolResult:
    try:
        pois = await amap.text_search(_amap_keywords(args), city=args.city, limit=10)
    except ToolFailure as exc:
        if str(exc) != "amap_no_results":
            raise
        return empty_result(source="real", title="餐厅", text="高德地图未找到符合条件的餐厅。")
    items = [_amap_item(poi) for poi in pois]
    filtered, notes = _filter_real(items, args)
    ordered = sorted_items(filtered, args.sort_by)
    shown = limited(ordered, args.limit)
    if not shown:
        return empty_result(source="real", title="餐厅", text=_real_summary([], notes))
    return result(source="real", title="餐厅", text=_real_summary(shown, notes), items=shown)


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
    if price is not None:
        parts.append(f"人均约{int(round(float(price)))}元")
    rating = attributes.get("rating")
    if rating is not None:
        parts.append(f"评分{float(rating):.1f}")
    distance = attributes.get("distance_m")
    if distance is not None:
        parts.append(f"距你约{fmt_distance(int(distance))}")
    hours = attributes.get("open_hours")
    if hours:
        parts.append(f"营业时间{hours}")
    provenance = "高德地图实时数据" if item.source == "real" else "自造模拟数据"
    return "；".join(parts) + f"。数据来源：{provenance}；仅提供地点信息，不提供真实预订或交易。"


def _find(restaurant_id: str) -> dict | None:
    return next((row for row in _rows() if str(row["id"]) == restaurant_id), None)


async def _dining_detail(context: ToolContext, args: DiningDetail, settings: Settings) -> ToolResult:
    if context.ui_target is not None:
        item = require_target(context, domain=DOMAIN, kinds=("dining",))
        return result(source=item.source, title=f"{item.label}详情", text=_detail_text(item), items=[item])
    if settings.mode == Mode.LIVE:
        # A bare real POI identifier cannot be re-read without its provider data.
        raise ToolFailure("ui_target_missing")
    if args.restaurant_id:
        row = _find(args.restaurant_id)
        if row is None:
            raise ToolFailure("restaurant_not_found")
        item = _to_item(row)
        return result(source=SOURCE, title="餐厅详情", text=_detail_text(item), items=[item])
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
