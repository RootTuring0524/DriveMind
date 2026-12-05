"""Dining domain tools (DSH S3). Self-authored mock data only.

Restaurant records come from ``data/dining.json`` in every runtime mode. The
AMap adapter is accepted only to keep the shared registration signature and is
never called, so no network request, reservation or payment can happen here.
"""

from typing import Literal

from pydantic import Field

from drivemind.config import Settings
from drivemind.contracts import Domain, ToolResult, Wire
from drivemind.core.registry import Registry, Tool, ToolFailure
from drivemind.core.state import ToolContext

from .amap import Amap
from .common import (
    empty_result, fmt_distance, limited, place_item, require_target, result, sorted_items, stable_id,
)
from .fixtures import fixture_items, normalize_city

DOMAIN = Domain.DINING.value
SOURCE = "mock"
PROVIDER = "fixture-dining"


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


def _to_item(row: dict):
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


def _summary_text(rows: list[dict]) -> str:
    parts = [
        f"{row['label']}（{_city(row)}·{row['cuisine']}，人均{int(row['price_cny'])}元，"
        f"评分{float(row['rating']):.1f}）"
        for row in rows
    ]
    return f"为你找到{len(rows)}家模拟餐厅：" + "；".join(parts) + "。以上为自造模拟数据。"


def _detail_text(item) -> str:
    attributes = item.attributes
    city = str(attributes.get("city") or "")
    cuisine = str(attributes.get("cuisine") or "")
    parts = [f"{item.label}（{city}·{cuisine}）"]
    if item.address:
        parts.append(item.address)
    price = attributes.get("price_cny")
    if price is not None:
        parts.append(f"人均约{int(price)}元")
    rating = attributes.get("rating")
    if rating is not None:
        parts.append(f"评分{float(rating):.1f}")
    distance = attributes.get("distance_m")
    if distance is not None:
        parts.append(f"距你约{fmt_distance(int(distance))}")
    hours = attributes.get("open_hours")
    if hours:
        parts.append(f"营业时间{hours}")
    return "；".join(parts) + "。以上为模拟餐饮数据，不涉及真实预订或支付。"


def _find(restaurant_id: str) -> dict | None:
    return next((row for row in _rows() if str(row["id"]) == restaurant_id), None)


async def dining_search(context: ToolContext, args: DiningQuery) -> ToolResult:
    """Filter and order the mock restaurant catalogue deterministically."""
    del context  # read-only tool: no vehicle change is staged
    rows = [row for row in _rows() if _matches(row, args)]
    if not rows:
        return empty_result(source=SOURCE, title="模拟餐厅",
                            text="没有找到符合条件的模拟餐厅，请调整城市、菜系、价格或评分条件。")
    items = sorted_items([_to_item(row) for row in rows], args.sort_by)
    selected = limited(items, args.limit)
    by_id = {stable_id(str(row["id"])): row for row in rows}
    ordered_rows = [by_id[item.id] for item in selected if item.id in by_id]
    return result(source=SOURCE, title="模拟餐厅", text=_summary_text(ordered_rows), items=selected)


async def dining_detail(context: ToolContext, args: DiningDetail) -> ToolResult:
    """Read a restaurant detail from a validated UI target or an explicit ID."""
    if context.ui_target is not None:
        item = require_target(context, domain=DOMAIN, kinds=("dining",))
        return result(source=SOURCE, title="餐厅详情", text=_detail_text(item), items=[item])
    if args.restaurant_id:
        row = _find(args.restaurant_id)
        if row is None:
            raise ToolFailure("restaurant_not_found")
        item = _to_item(row)
        return result(source=SOURCE, title="餐厅详情", text=_detail_text(item), items=[item])
    raise ToolFailure("ui_target_missing")


def register(registry: Registry, settings: Settings, amap: Amap) -> None:
    """Register dining tools. Mock-only: ``amap`` is accepted but never used."""
    del settings, amap
    for tool in (
        Tool("dining_search", Domain.DINING,
             "Search the self-authored mock restaurant catalogue in a city.",
             DiningQuery, dining_search),
        Tool("dining_detail", Domain.DINING,
             "Show details for a mock restaurant from a UI target or an explicit ID.",
             DiningDetail, dining_detail),
    ):
        registry.register(tool)
