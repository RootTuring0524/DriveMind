"""Trip domain tools (DSH S3/S6 final correction).

In contest/development mode this is a self-authored mock itinerary planner. In
live mode it resolves real AMap POIs and real driving routes, then computes
arrival clocks and stay estimates in code. No provider value is invented: an
unresolved destination/origin produces an explicit failure result, and an
unresolved optional stop is named in the partial result rather than faked.
"""

import hashlib
import math
from datetime import datetime, timedelta, timezone

from pydantic import AwareDatetime, Field, model_validator

from drivemind.config import Settings
from drivemind.contracts import Domain, Mode, PlaceItem, Source, ToolResult, Wire
from drivemind.core.registry import Registry, Tool, ToolFailure
from drivemind.core.state import ToolContext

from .amap import Amap, Poi
from .common import (
    ATTRIBUTE_DOMAIN,
    fmt_distance,
    fmt_duration,
    gcj_location,
    list_item,
    place_item,
    result,
    route_item,
    stable_id,
)
from .fixtures import fixture_items, normalize_city

DOMAIN = Domain.TRIP.value
SOURCE = "mock"
PROVIDER = "fixture-trip"
REAL_PROVIDER = "amap"
# If the caller supplies no departure time, present a clearly-labelled relative
# simulation clock instead of silently pretending the journey starts at 09:00.
SIMULATION_START_MINUTE = 0
TRAVEL_METERS_PER_MINUTE = 400
PRODUCT_TIMEZONE = timezone(timedelta(hours=8))
DESTINATION_DOMAINS = {"navigation", "dining", "energy", "parking"}
DESTINATION_KINDS = {"poi", "dining"}


class TripPlan(Wire):
    """V3-compatible schema kept unchanged for old consumers."""

    destination: str | None = Field(default=None, min_length=1, max_length=40)
    city: str | None = Field(default=None, min_length=1, max_length=30)
    origin: str | None = Field(default=None, min_length=1, max_length=60)
    stops: tuple[str, ...] | None = Field(default=None, max_length=5)
    days: int = Field(default=1, ge=1, le=3, strict=True)

    def start_minute(self) -> tuple[int, bool]:
        return SIMULATION_START_MINUTE, True

    def window_minutes(self) -> int | None:
        return None


class TripPlanV2(TripPlan):
    """V4 additive trip options; same five V3 fields remain optional."""

    depart_at: AwareDatetime | None = None
    arrive_by: AwareDatetime | None = None
    stay_minutes: tuple[int, ...] | None = Field(default=None, max_length=5)

    def start_minute(self) -> tuple[int, bool]:
        if self.depart_at is None:
            return SIMULATION_START_MINUTE, True
        # Contest product clock is fixed to UTC+8, independent of the host TZ.
        local = self.depart_at.astimezone(PRODUCT_TIMEZONE)
        return local.hour * 60 + local.minute, False

    def window_minutes(self) -> int | None:
        if self.depart_at is None or self.arrive_by is None:
            return None
        seconds = (self.arrive_by - self.depart_at).total_seconds()
        return int(seconds // 60) if seconds >= 0 else None

    @model_validator(mode="after")
    def valid_schedule(self):
        if self.depart_at is not None and self.arrive_by is not None and self.arrive_by <= self.depart_at:
            raise ValueError("arrive_by must be later than depart_at")
        if self.stay_minutes is not None and any(value < 0 or value > 600 for value in self.stay_minutes):
            raise ValueError("stay_minutes must be between 0 and 600")
        return self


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


def _build_items(destination: str, stops: list[dict], days: int,
                 start_minute: int = SIMULATION_START_MINUTE) -> tuple[list, list[dict], int, int, int]:
    items: list = []
    records: list[dict] = []
    chunks = _day_chunks(len(stops), days)
    index = 0
    order = 0
    clock = start_minute
    for day, count in enumerate(chunks, start=1):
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
                  total_time: int, days: int, *, start_minute: int = SIMULATION_START_MINUTE,
                  relative_clock: bool = True) -> str:
    lines = []
    for record in records:
        prefix = f"第{record['day']}天 " if days > 1 else ""
        lines.append(
            f"{record['order']}. {prefix}{record['arrive_time']} {record['name']}"
            f"（{record['category']}，停留{record['stay_min']}分钟，行驶{fmt_distance(record['distance_m'])}）"
        )
    departure = _clock(start_minute)
    clock_note = (f"未指定出发时间，按模拟相对时钟 {departure} 显示" if relative_clock
                  else f"从 {departure} 出发")
    return (
        f"为{destination}规划的模拟行程共{len(records)}站，总行驶约{fmt_distance(total_distance)}，"
        f"总停留约{total_stay}分钟，总时长约{total_time}分钟，{clock_note}。行程："
        + "；".join(lines) + "。以上为自造模拟行程数据，不代表真实路况。"
    )


def _stay_minutes(poi: Poi | None) -> int:
    """Deterministic stay estimate; it is an estimate, never provider data."""
    code = (poi.typecode if poi is not None else "") or ""
    if code.startswith("050"):
        return 60
    if code.startswith("110"):
        return 90
    if code.startswith("150"):
        return 20
    return 45


def _arrive_minutes(duration_s: int) -> int:
    return max(1, math.ceil(duration_s / 60))


def _real_place(poi: Poi, *, index: int, source: Source = "real", stay: int | None = None,
                arrive: str | None = None) -> PlaceItem:
    return place_item(
        item_id=stable_id("amap-trip", index, poi.id),
        label=poi.name,
        source=source,
        provider=REAL_PROVIDER,
        domain=DOMAIN,
        longitude=poi.location.longitude,
        latitude=poi.location.latitude,
        crs=poi.location.crs,
        address=poi.address,
        attributes={
            "city": None,
            "distance_m": poi.distance_m,
            "rating": poi.rating,
            "typecode": poi.typecode or None,
            "stay_min_estimate": stay,
            "arrive_time_estimate": arrive,
        },
    )


async def _resolve_poi(amap: Amap, name: str, city: str | None) -> Poi | None:
    try:
        pois = await amap.text_search(name, city=city, limit=1)
    except ToolFailure as exc:
        if str(exc) == "amap_no_results":
            return None
        raise
    return pois[0] if pois else None


async def _real_trip_plan(context: ToolContext, args: TripPlanV2, settings: Settings,
                          amap: Amap) -> ToolResult:
    # A live itinerary must not invent the current position. Require an explicit
    # origin; the planner can ask the user when it is missing.
    origin_text = (args.origin or "").strip()
    if not origin_text:
        raise ToolFailure("trip_origin_required")
    if not amap.configured:
        return result(source="real", title="实时行程", degraded=True,
                      detail="amap_not_configured",
                      text="高德地图未配置，无法生成真实地点与路线行程；请配置真实服务或改用 contest。")

    try:
        origin_poi = await _resolve_poi(amap, origin_text, args.city)
        if origin_poi is None:
            point = await amap.geocode_city(origin_text)
            origin = point.location
        else:
            origin = origin_poi.location
    except ToolFailure as exc:
        return result(source="real", title="实时行程", degraded=True,
                      detail=str(exc),
                      text=f"高德地图未能解析出发地“{origin_text}”（{exc}），未生成行程；请提供明确的出发地/地址。")

    target = context.ui_target
    target_poi: Poi | None = None
    destination_name = (args.destination or "").strip()
    if target is not None and target.item is not None:
        item = target.item
        domain = str(item.attributes.get(ATTRIBUTE_DOMAIN) or "")
        if item.kind not in DESTINATION_KINDS or domain not in DESTINATION_DOMAINS:
            raise ToolFailure("ui_target_invalid")
        destination_name = item.label
    if not destination_name:
        raise ToolFailure("trip_destination_required")
    try:
        target_poi = await _resolve_poi(amap, destination_name, args.city)
    except ToolFailure as exc:
        return result(source="real", title="实时行程", degraded=True, detail=str(exc),
                      text=f"高德地图目的地解析失败（{exc}），未生成行程。")
    if target_poi is None:
        return result(source="real", title="实时行程", degraded=True,
                      detail="amap_destination_not_found",
                      text=f"高德地图未找到目的地“{destination_name}”，未生成行程；请提供明确的地点或城市。")

    stops: list[Poi] = []
    missing: list[str] = []
    for name in args.stops or ():
        wanted = (name or "").strip()
        if not wanted:
            continue
        try:
            poi = await _resolve_poi(amap, wanted, args.city)
        except ToolFailure as exc:
            return result(source="real", title="实时行程", degraded=True, detail=str(exc),
                          text=f"高德地图解析停留点“{wanted}”失败（{exc}），未生成行程。")
        if poi is None:
            missing.append(wanted)
        else:
            stops.append(poi)
    stops.append(target_poi)

    itinerary: list[tuple[Poi, int, int, int, int]] = []
    legs = []
    current = origin
    current_label = origin_poi.name if origin_poi is not None else origin_text
    start_minute, relative_clock = args.start_minute()
    clock = start_minute
    total_distance = 0
    total_duration = 0
    for index, poi in enumerate(stops):
        try:
            drive = await amap.driving(current, poi.location)
        except ToolFailure:
            return result(source="real", title="实时行程", degraded=True,
                          detail="amap_route_unavailable",
                          text=f"高德地图未能返回从{current_label}到{poi.name}的真实路线，未生成行程。")
        travel = _arrive_minutes(drive.duration_s)
        arrive = clock + travel
        if args.stay_minutes and index < len(args.stay_minutes):
            stay = int(args.stay_minutes[index])
        else:
            stay = _stay_minutes(poi)
        itinerary.append((poi, arrive, stay, drive.distance_m, drive.duration_s))
        legs.append((current_label, poi.name, current, poi, drive))
        clock = arrive + stay
        total_distance += drive.distance_m
        total_duration += travel
        current = poi.location
        current_label = poi.name

    window = args.window_minutes()
    if window is not None and clock - start_minute > window:
        return result(
            source="real", title="实时行程", degraded=True, detail="time_window_infeasible",
            text=f"按真实路线与停留需求预计需要{clock - start_minute}分钟，超过用户时间窗{window}分钟；"
                 "未生成虚假行程，请调整出发时间、停留时长或缩减停靠点。",
        )

    items = []
    for index, (poi, arrive, stay, distance_m, duration_s) in enumerate(itinerary, start=1):
        items.append(_real_place(poi, index=index, stay=stay, arrive=_clock(arrive)))
        if index - 1 < len(legs):
            origin_label, destination_label, start_location, end_poi, drive = legs[index - 1]
            items.append(route_item(
                item_id=stable_id("amap-trip-route", index, destination_label),
                label=f"{origin_label}→{destination_label}",
                source="real",
                provider=REAL_PROVIDER,
                domain=DOMAIN,
                points=drive.points,
                distance_m=drive.distance_m,
                duration_s=drive.duration_s,
                attributes={
                    "leg": index,
                    "origin": origin_label,
                    "destination": destination_label,
                    "distance_m": drive.distance_m,
                    "duration_s": drive.duration_s,
                },
            ))

    lines = []
    for index, (poi, arrive, stay, _, _) in enumerate(itinerary, start=1):
        lines.append(f"{index}. {_clock(arrive)} {poi.name}（停留约{stay}分钟）")
    partial = f"未找到这些停留点：{'、'.join(missing)}；未纳入行程。" if missing else ""
    text = (
        f"基于高德地图真实地点与真实驾车路线的行程：从{origin_poi.name if origin_poi is not None else origin_text}出发，"
        f"共{len(itinerary)}站，总驾车约{fmt_distance(total_distance)}、{fmt_duration(total_duration * 60)}。"
        f"到站时刻与停留时长为代码估算，非实时交通承诺；行程：" + "；".join(lines) + "。" + partial
    )
    return result(source="real", title="实时行程", text=text, items=items, degraded=bool(missing),
                  detail="partial_stop_not_found" if missing else None)


async def trip_plan(context: ToolContext, args: TripPlanV2, settings: Settings,
                    amap: Amap) -> ToolResult:
    """Build an itinerary: real AMap in live mode, deterministic mock otherwise."""
    if settings.mode == Mode.LIVE:
        return await _real_trip_plan(context, args, settings, amap)
    destination, known = _resolve(context, args)
    if args.stops:
        stops = _apply_stops(args.stops, destination, known)
    else:
        stops = known
    if not stops:
        raise ToolFailure("trip_destination_required")
    if args.stay_minutes:
        for index, stay in enumerate(args.stay_minutes):
            if index < len(stops):
                stops[index] = dict(stops[index], stay_min=stay)
    start_minute, relative_clock = args.start_minute()
    items, records, total_distance, total_stay, total_time = _build_items(
        destination, stops, args.days, start_minute)
    window = args.window_minutes()
    if window is not None and total_time > window:
        return result(
            source=SOURCE, title="模拟行程", degraded=True, detail="time_window_infeasible",
            text=f"按当前模拟行驶与停留需求预计需要{total_time}分钟，超过用户时间窗{window}分钟；"
                 "未生成完整行程，请调整出发时间、停留时长或缩减停靠点。",
        )
    text = _summary_text(destination, records, total_distance, total_stay, total_time, args.days,
                         start_minute=start_minute, relative_clock=relative_clock)
    return result(source=SOURCE, title="模拟行程", text=text, items=items)


def register(registry: Registry, settings: Settings, amap: Amap) -> None:
    """Register trip planning; live uses real AMap POIs/routes, else mock."""

    async def plan(context: ToolContext, args: TripPlanV2) -> ToolResult:
        return await trip_plan(context, args, settings, amap)

    registry.register(Tool(
        "trip_plan", Domain.TRIP,
        "Plan an ordered itinerary. Live mode resolves real AMap places and driving routes and "
        "computes estimated arrival/stay times; contest/dev use labelled mock data.",
        TripPlanV2, plan,
    ))
