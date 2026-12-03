"""Turn explicit navigation requests and trusted place choices into read-only plans."""
from dataclasses import dataclass
from datetime import datetime, timedelta
import re
from uuid import uuid4

from backend.agent.clause_split import split_clauses
from backend.context.v2 import PendingDestination
from backend.services.maps import usable_device
from contracts.v2.context import ContextSnapshot, VisibleEntity
from contracts.v2.core import ErrorCode, ErrorDetail
from contracts.v2.places import (
    AddressQuery, CurrentLocation, LocationSelector, ManualOrigin, PlaceReference, PlaceResolution, PoiQuery,
)
from contracts.v2.results import Place, Route, RouteOptions
from contracts.v2.schemas import ChatRequest, ChatResponse
from contracts.v2.tools import ExecutionPlan, ToolSucceeded

_DESTINATION = re.compile(r"(?:请)?(?:我想|我要|帮我|带我)?(?:导航到|规划(?:一条)?(?:去|到)|去|前往)\s*([^，,。！？!?；;]{1,100}?)(?:的路线)?")
_ORDINAL = re.compile(r"(?:选(?:择)?|去|就)?\s*第?\s*(10|[1-9]|[一二三四五六七八九十])\s*(?:个|项)")
_START = re.compile(r"(?:我)?从\s*([^，,。！？!?；;]{1,100}?)\s*出发")
_GATE = re.compile(r"(?:请|我想|我要|帮我)?(?:查|去|走|找|换成)?\s*([东西南北]{1,2}门|正门|大门|哪个门|有哪些门)")
_CONFIRM = frozenset({"选择这个地点", "就去这里", "就去那里", "继续规划", "开始规划"})
_DETAILS = frozenset({"路线详情", "详细路线", "具体怎么走", "怎么走", "经过哪些路", "路线怎么走"})
_MORE = frozenset({"还有别的路线吗", "还有其他路线吗", "换条路线", "再找一条路线"})
_STATIONS = re.compile(
    r"(?:请|帮我)?(?:查一下|查询|查找|看看|查|找)?\s*"
    r"(?:(?P<area>[^，,。！？!?；;]{1,100}?)?(?:附近|周边)的?)?"
    r"(?:哪里有|哪儿有)?(?P<types>充电站和加油站|加油站和充电站|充电站加油站|加油站充电站|充电站|加油站)"
    r"(?:都)?(?:在哪(?:儿|里)?|有哪些|在哪里可以找到)?"
)


@dataclass(frozen=True, slots=True)
class RouteTurn:
    plan: ExecutionPlan | None = None
    origin: LocationSelector | None = None
    search: str | None = None
    selected: str | None = None
    clarification: str | None = None
    details: str | None = None


def _call(name: str, arguments: dict) -> ExecutionPlan:
    return ExecutionPlan.model_validate({"steps": [{
        "call": {"name": name, "call_id": uuid4(), "arguments": arguments},
    }]})


def plan_route(origin: LocationSelector, entity_id: str, *, more: bool = False) -> ExecutionPlan:
    return _call("plan_route", {
        "origin": origin.model_dump(), "destination": PlaceReference(kind="place_ref", entity_id=entity_id).model_dump(),
        "max_routes": 3 if more else 1,
    })


def _route_or_origin(entity_id: str, origin: LocationSelector | None, *, more: bool = False) -> RouteTurn:
    if origin is None:
        return RouteTurn(selected=entity_id, clarification="已确定目的地。请告诉我从什么地址出发，或使用当前定位后说「继续规划」。")
    return RouteTurn(plan=plan_route(origin, entity_id, more=more), selected=entity_id)


def _route_details(snapshot: ContextSnapshot, selected: VisibleEntity | None) -> RouteTurn | None:
    route = next((item.entity for item in reversed(snapshot.entities)
                  if isinstance(item.entity, Route) and (selected is None or item.entity.entity_id == selected.entity_id)), None)
    if route is None:
        return None
    summary = f"最近一条路线约 {route.distance_m / 1000:.2f} 公里，预计 {(route.duration_s + 59) // 60} 分钟。"
    instructions = list(dict.fromkeys(
        step.instruction or step.road_name for step in route.segments if step.instruction or step.road_name
    ))
    if instructions:
        return RouteTurn(details=summary + "接下来依次经过：" + "；".join(instructions[:6]) + "。")
    return RouteTurn(details=summary + "地图服务本次没有提供逐段指引。")


def prepare_route(
    request: ChatRequest, snapshot: ContextSnapshot, selected: VisibleEntity | None,
    pending: PendingDestination | None, now: datetime,
) -> RouteTurn | None:
    text = re.sub(r"[。！？!?]+$", "", request.query.strip())
    if request.input_source == "edited_transcript":
        phrases = [phrase.strip() for phrase in re.split(r"[，,。！？!?]+", text) if phrase.strip()]
        if phrases and len(set(phrases)) == 1:
            text = phrases[0]
        text = re.sub(r"^((?:请)?(?:我想|我要|帮我|带我)?(?:导航到|去|前往))\s*[，,、]\s*", r"\1", text)
    # A compound request must reach the common planner as a whole.
    # Clause splitting is only a veto, never authorization or semantic execution.
    if len(split_clauses(text)) > 1:
        return None
    if text in _DETAILS:
        return _route_details(snapshot, selected)
    origin = ManualOrigin(kind="manual_origin") if request.location and request.location.manual_origin else (
        CurrentLocation(kind="current_location") if usable_device(request.location, now) else None
    )
    if match := _STATIONS.fullmatch(text):
        if match["area"] and match["area"].strip() not in {"我", "我们", "当前位置", "这里", "我这里"}:
            origin = AddressQuery(kind="address", text=match["area"].strip())
        if origin is None:
            return RouteTurn(clarification="请使用当前定位，或告诉我在哪个城市、地址附近找充电站或加油站。")
        categories = [category for label, category in (("充电站", "charging"), ("加油站", "fuel")) if label in match["types"]]
        return RouteTurn(plan=ExecutionPlan.model_validate({"steps": [{
            "call": {"name": "find_energy_stations", "call_id": uuid4(), "arguments": {
                "location": origin.model_dump(), "category": category, "sort": "distance", "limit": 3,
            }},
        } for category in categories]}))
    if pending is not None and pending.expires_at <= now:
        pending = None
    if selected is not None and text in _CONFIRM | {"查看这个地点的入口"}:
        candidate = next((p for p in pending.candidates if p.entity_id == selected.entity_id), None) if pending else None
        if text == "查看这个地点的入口":
            return _search(f"{candidate.name} 门", None, anchor=candidate.entity_id) if candidate else None
        station = next((x.entity for x in snapshot.entities
                        if isinstance(x.entity, Place) and x.entity.entity_id == selected.entity_id), None)
        place = candidate or station
        if place is not None:
            return _route_or_origin(place.entity_id, origin)
    if pending is not None:
        chosen = next((p for p in pending.candidates if p.entity_id == pending.selected_id), None)
        if chosen is not None and (match := _START.fullmatch(text)):
            return _route_or_origin(chosen.entity_id, AddressQuery(kind="address", text=match[1]))
        if chosen is not None and (text in _CONFIRM or text in _MORE):
            return _route_or_origin(chosen.entity_id, origin, more=text in _MORE)
        if match := _ORDINAL.fullmatch(text):
            ordinal = int(match[1]) if match[1].isascii() else "一二三四五六七八九十".index(match[1]) + 1
            if ordinal <= len(pending.candidates):
                return _route_or_origin(pending.candidates[ordinal - 1].entity_id, origin)
            return RouteTurn(clarification="这个编号不在候选地点里，请选择列表中显示的编号。")
        choice = text.removeprefix("选择").removeprefix("选").removeprefix("去").strip()
        if 2 <= len(choice) <= 80:
            matches = [p for p in pending.candidates if choice == p.name]
            if not matches and (len(choice) >= 3 or _GATE.fullmatch(choice)):
                matches = [p for p in pending.candidates if choice in p.name]
            if len(matches) == 1:
                return _route_or_origin(matches[0].entity_id, origin)
            if len(matches) > 1:
                return RouteTurn(clarification="这个名称对应多个地点，请说完整名称或选一个候选编号。")
        if match := _GATE.fullmatch(text):
            if chosen is None:
                return RouteTurn(clarification="请先选校区或具体地点，我再查它的入口。")
            qualifier = match[1] if match[1] not in {"哪个门", "有哪些门"} else "门"
            query = f"{chosen.name} {qualifier}"
            return _search(query, origin if qualifier != "门" else None, anchor=chosen.entity_id)
    if match := _DESTINATION.fullmatch(text):
        target = match[1].strip()
        if target and target not in {"哪里", "哪儿", "哪里玩", "哪儿玩", "这里", "那里", "哪"}:
            return _search(target, origin)
    return None


def _search(text: str, origin: LocationSelector | None, *, anchor: str | None = None) -> RouteTurn:
    query = PoiQuery(kind="poi", text=text)
    return RouteTurn(plan=_call("resolve_place", {"query": query.model_dump()}), origin=origin, search=text, selected=anchor)


def route_result(
    turn: RouteTurn, response: ChatResponse, previous: PendingDestination | None, now: datetime,
    snapshot: ContextSnapshot,
) -> tuple[ChatResponse, PendingDestination | None]:
    outcomes = response.execution.outcomes if response.execution is not None else ()
    resolved = next((o.result for o in outcomes
                     if isinstance(o, ToolSucceeded) and isinstance(o.result, PlaceResolution)), None)
    has_route = any(isinstance(o, ToolSucceeded) and isinstance(o.result, RouteOptions) for o in outcomes)
    if resolved is not None and turn.search:
        if resolved.candidates:
            selected_id = resolved.candidates[0].entity_id if len(resolved.candidates) == 1 else None
            previous = PendingDestination(now + timedelta(minutes=5), resolved.candidates, selected_id)
        elif turn.selected:
            if previous is not None:
                previous = PendingDestination(previous.expires_at, previous.candidates, turn.selected)
            return response.model_copy(update={
                "reply": "高德没有返回能确认的入口。可以提供校门全名或地址，也可以说「继续规划」前往已选地点。",
            }), previous
        else:
            previous = None
        if resolved.status == "ambiguous" and response.status == "clarify":
            names = "；".join(f"{i}。{p.name}" for i, p in enumerate(resolved.candidates[:4], 1))
            reply = (
                f"“{turn.search}”有 {len(resolved.candidates)} 个候选。"
                f"你要去哪个校区、入口或具体地点？{names}。也可以在地图旁选择。"
            )
            return response.model_copy(update={
                "reply": reply, "error": ErrorDetail(code=ErrorCode.CLARIFICATION_REQUIRED, message="请选择目的地。"),
            }), previous
        if resolved.status == "resolved" and not has_route and response.status == "success":
            return response.model_copy(update={
                "reply": f"找到了{resolved.candidates[0].name}。请告诉我从什么地址出发，或使用当前定位后说「继续规划」。",
            }), previous
    if turn.selected:
        if previous is not None and any(p.entity_id == turn.selected for p in previous.candidates):
            previous = PendingDestination(previous.expires_at, previous.candidates, turn.selected)
        else:
            station = next((item.entity for item in snapshot.entities if isinstance(item.entity, Place)
                            and item.entity.entity_id == turn.selected), None)
            if station is not None:
                previous = PendingDestination(item_valid_until(snapshot, station.entity_id, now), (station,), station.entity_id)
    return response, previous


def item_valid_until(snapshot: ContextSnapshot, entity_id: str, now: datetime) -> datetime:
    recorded = next((item.recorded_at for item in snapshot.entities if item.entity.entity_id == entity_id), now)
    return min(recorded, now) + timedelta(minutes=5)
