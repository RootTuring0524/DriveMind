"""Trip domain tools (DSH S3). Self-authored mock itinerary planning.

The planner is code-computed: start time, travel minutes, arrival clock and
per-stop distances are derived deterministically from the fixture or from a
stable SHA-256 estimate for custom stopping points. No network call is made.
"""

import hashlib

from pydantic import Field

from drivemind.config import Settings
from drivemind.contracts import Domain, ToolResult, Wire
from drivemind.core.registry import Registry, Tool, ToolFailure
from drivemind.core.state import ToolContext

from .amap import Amap
from .common import ATTRIBUTE_DOMAIN, fmt_distance, list_item, result, stable_id
from .fixtures import fixture_items, normalize_city

DOMAIN = Domain.TRIP.value
SOURCE = "mock"
PROVIDER = "fixture-trip"
START_MINUTE = 9 * 60
TRAVEL_METERS_PER_MINUTE = 400
DESTINATION_DOMAINS = {"navigation", "dining", "energy", "parking"}
DESTINATION_KINDS = {"poi", "dining"}


class TripPlan(Wire):
    destination: str | None = Field(default=None, min_length=1, max_length=40)
    city: str | None = Field(default=None, min_length=1, max_length=30)
    stops: tuple[str, ...] | None = Field(default=None, max_length=5)
    days: int = Field(default=1, ge=1, le=3, strict=True)


def _templates() -> tuple[dict, ...]:
    return fixture_items("trip")


def _template_stops(template: dict) -> list[dict]:
    return [
        {
            "name": str(stop["name"]),
            "category": str(stop["category"]),
            "stay_min": int(stop["stay_min"]),
            "distance_m": int(stop["distance_m"]),
        }
        for stop in template.get("stops", ())
    ]


def _template_for(destination: str | None) -> dict | None:
    wanted = (destination or "").strip()
    if not wanted:
        return None
    for template in _templates():
        names = [str(template["destination"])]
        names.extend(str(alias) for alias in template.get("aliases", ()))
        if wanted in names:
            return template
    return None


def _template_for_city(city: str | None) -> dict | None:
    wanted = normalize_city(city)
    for template in _templates():
        if normalize_city(str(template.get("city") or "")) == wanted:
            return template
    return None


def _custom_stop(name: str, destination: str, index: int) -> dict:
    """Stable estimate for a user-supplied stop name unknown to the fixture."""
    digest = hashlib.sha256(f"{destination}:{name}:{index}".encode("utf-8")).digest()
    return {
        "name": name,
        "category": "自定义",
        "stay_min": 30 + digest[0] % 41,
        "distance_m": 400 + int.from_bytes(digest[1:3], "big") % 2600,
    }


def _default_stops(destination: str) -> list[dict]:
    return [
        _custom_stop(f"{destination}主入口", destination, 1),
        _custom_stop(f"{destination}观景区", destination, 2),
        _custom_stop(f"{destination}休息站", destination, 3),
    ]


def _resolve(context: ToolContext, args: TripPlan) -> tuple[str, list[dict]]:
    target = context.ui_target
    if target is not None and target.item is not None:
        item = target.item
        domain = str(item.attributes.get(ATTRIBUTE_DOMAIN) or "")
        if item.kind not in DESTINATION_KINDS or domain not in DESTINATION_DOMAINS:
            raise ToolFailure("ui_target_invalid")
        template = _template_for(item.label)
        if template is not None:
            return str(template["destination"]), _template_stops(template)
        return item.label, _default_stops(item.label)
    if args.destination:
        template = _template_for(args.destination)
        if template is not None:
            return str(template["destination"]), _template_stops(template)
        destination = args.destination.strip()
        return destination, _default_stops(destination)
    if args.city:
        template = _template_for_city(args.city)
        if template is not None:
            return str(template["destination"]), _template_stops(template)
    raise ToolFailure("trip_destination_required")


def _apply_stops(names: tuple[str, ...], destination: str, known: list[dict]) -> list[dict]:
    by_name = {stop["name"]: stop for stop in known}
    stops: list[dict] = []
    for index, name in enumerate(names, start=1):
        wanted = name.strip()
        if not wanted:
            continue
        stops.append(dict(by_name.get(wanted)) if wanted in by_name
                     else _custom_stop(wanted, destination, index))
    return stops


def _day_chunks(total: int, days: int) -> list[int]:
    """Split the ordered stop list into contiguous days as evenly as possible."""
    base, extra = divmod(total, days)
    return [base + (1 if index < extra else 0) for index in range(days)]


def _clock(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def _travel_min(distance_m: int) -> int:
    return max(2, int(round(distance_m / TRAVEL_METERS_PER_MINUTE)))


def _build_items(destination: str, stops: list[dict], days: int) -> tuple[list, list[dict], int, int, int]:
    items: list = []
    records: list[dict] = []
    chunks = _day_chunks(len(stops), days)
    index = 0
    order = 0
    for day, count in enumerate(chunks, start=1):
        clock = START_MINUTE
        for _ in range(count):
            stop = stops[index]
            clock += _travel_min(stop["distance_m"])
            order += 1
            record = {
                "order": order,
                "day": day,
                "arrive_time": _clock(clock),
                "stay_min": stop["stay_min"],
                "distance_m": stop["distance_m"],
                "category": stop["category"],
                "name": stop["name"],
            }
            records.append(record)
            items.append(list_item(
                item_id=stable_id("trip", stable_id(destination), day, order),
                label=stop["name"],
                source=SOURCE,
                provider=PROVIDER,
                domain=DOMAIN,
                attributes={
                    "order": record["order"],
                    "day": record["day"],
                    "arrive_time": record["arrive_time"],
                    "stay_min": record["stay_min"],
                    "distance_m": record["distance_m"],
                    "category": record["category"],
                    "simulated": True,
                },
            ))
            clock += stop["stay_min"]
            index += 1
    total_distance = sum(stop["distance_m"] for stop in stops)
    total_stay = sum(stop["stay_min"] for stop in stops)
    total_time = sum(_travel_min(stop["distance_m"]) + stop["stay_min"] for stop in stops)
    return items, records, total_distance, total_stay, total_time


def _summary_text(destination: str, records: list[dict], total_distance: int, total_stay: int,
                  total_time: int, days: int) -> str:
    lines = []
    for record in records:
        prefix = f"第{record['day']}天 " if days > 1 else ""
        lines.append(
            f"{record['order']}. {prefix}{record['arrive_time']} {record['name']}"
            f"（{record['category']}，停留{record['stay_min']}分钟，行驶{fmt_distance(record['distance_m'])}）"
        )
    return (
        f"为{destination}规划的模拟行程共{len(records)}站，总行驶约{fmt_distance(total_distance)}，"
        f"总停留约{total_stay}分钟，总时长约{total_time}分钟，每天从09:00开始。行程："
        + "；".join(lines) + "。以上为自造模拟行程数据，不代表真实路况。"
    )


async def trip_plan(context: ToolContext, args: TripPlan) -> ToolResult:
    """Build an ordered mock itinerary with code-computed clocks and distances."""
    destination, known = _resolve(context, args)
    if args.stops:
        stops = _apply_stops(args.stops, destination, known)
    else:
        stops = known
    if not stops:
        raise ToolFailure("trip_destination_required")
    items, records, total_distance, total_stay, total_time = _build_items(destination, stops, args.days)
    text = _summary_text(destination, records, total_distance, total_stay, total_time, args.days)
    return result(source=SOURCE, title="模拟行程", text=text, items=items)


def register(registry: Registry, settings: Settings, amap: Amap) -> None:
    """Register trip tools. Mock-only: ``amap`` is accepted but never used."""
    del settings, amap
    registry.register(Tool(
        "trip_plan", Domain.TRIP,
        "Plan an ordered mock itinerary with simulated arrival times and distances.",
        TripPlan, trip_plan,
    ))
