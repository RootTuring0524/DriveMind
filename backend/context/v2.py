import asyncio
import re
from collections import OrderedDict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import UUID

from contracts.v2.context import (
    ActorRole, ContextBudget, ContextSnapshot, Fact, Preference, RecentTurn, RememberedEntity,
    RememberedTask, ServerResultSet, UIReference, VehicleTransition, VisibleEntity,
)
from contracts.v2.music import MusicStateResult, Song
from contracts.v2.places import PlaceResolution, ResolvedPlace, RouteOptions
from contracts.v2.results import Place, Playlist, ResultList, Route, Weather
from contracts.v2.schemas import ChatRequest, ChatResponse
from contracts.v2.tools import CATALOG, ToolSucceeded
from contracts.v2.vehicle import VehicleOperation

PREFERENCE = re.compile(r"(?:我喜欢|我偏好|我的偏好是)\s*(.{1,120})[。！!]?$")

# Existing frozen tools with a single state field and a corresponding absolute argument.
RESTORABLE_SETTINGS = {
    "set_driver_temperature": ("driver_temperature_c", "temperature_c"),
    "set_passenger_temperature": ("passenger_temperature_c", "temperature_c"),
    "set_media_playback": ("media_playing", "playing"),
    "set_fan_level": ("fan_level", "level"),
    "set_driver_seat_heating": ("driver_seat_heating_level", "level"),
    "set_ambient_light": ("ambient_light_on", "enabled"),
    "set_media_volume": ("media_volume", "volume"),
    **{name: (spec.switch_field, "enabled") for name, spec in CATALOG.items() if spec.switch_field is not None},
}


@dataclass(frozen=True, slots=True)
class PendingDestination:
    expires_at: datetime
    candidates: tuple[Place | ResolvedPlace, ...]
    selected_id: str | None = None


@dataclass(slots=True)
class SessionWindow:
    session_id: UUID
    last_seen: datetime
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    users: int = 0
    pending_destination: PendingDestination | None = None
    recent_turns: list[RecentTurn] = field(default_factory=list)
    facts: dict[str, Fact] = field(default_factory=dict)
    entities: dict[str, RememberedEntity] = field(default_factory=dict)
    tasks: list[RememberedTask] = field(default_factory=list)
    transitions: list[tuple[ActorRole, VehicleTransition]] = field(default_factory=list)
    preferences: dict[ActorRole, Preference] = field(default_factory=dict)
    views: OrderedDict[UUID, ServerResultSet] = field(default_factory=OrderedDict)

    def capture(self, at: datetime, budget: ContextBudget, *, role: ActorRole | None = None) -> ContextSnapshot:
        visible_turns = {turn.turn_id for turn in self.recent_turns if turn.role == role}
        fields = {
            "recent_turns": tuple(
                turn for turn in self.recent_turns if role is None or turn.turn_id in visible_turns
            ),
            "facts": tuple(
                fact for key, fact in self.facts.items() if role is None or not key.startswith("temperature_reference_")
                or key == f"temperature_reference_{role.value}"
            ),
            "entities": tuple(self.entities.values()),
            "tasks": tuple(task for task in self.tasks if role is None or task.task_id in visible_turns),
            "transitions": tuple(
                item for owner, item in self.transitions if role is None or owner == role
            ),
            "preferences": tuple(item for owner, item in self.preferences.items() if role is None or owner == role),
        }
        limits = {"recent_turns": 30, "facts": 30, "entities": 30, "tasks": 20, "transitions": 20, "preferences": 20}
        # Select recent records over all dimensions without making one long list crowd out dialogue.
        selected = {
            name: sorted(
                (item for item in records if 0 <= (at - item.recorded_at).total_seconds() < budget.ttl_seconds),
                key=lambda item: item.recorded_at,
            )[-limits[name]:]
            for name, records in fields.items()
        }
        flat = [(item.recorded_at, name, index) for name, records in selected.items() for index, item in enumerate(records)]
        kept = {(name, index) for _, name, index in sorted(flat, reverse=True)[:budget.max_records]}
        return ContextSnapshot(
            session_id=self.session_id, captured_at=at, budget=budget,
            **{name: tuple(item for index, item in enumerate(records) if (name, index) in kept)
               for name, records in selected.items()},
        )

    def resolve(self, reference: UIReference, at: datetime) -> VisibleEntity:
        current = self.views.get(reference.view_id)
        if current is None:
            raise ValueError("ui_context_invalid: no server result set for this view")
        return current.resolve(self.session_id, reference, at)

    def register_view(self, view: ServerResultSet) -> None:
        current = self.views.get(view.view_id)
        if view.session_id != self.session_id or (current is not None and view.revision <= current.revision):
            raise ValueError("view does not belong to this session or advance its revision")
        self.views[view.view_id] = view
        self.views.move_to_end(view.view_id)
        while len(self.views) > 8:
            self.views.popitem(last=False)

    def observe(
        self, request: ChatRequest, response: ChatResponse, role: ActorRole,
        operations: tuple[VehicleOperation, ...], at: datetime, *, interrupted: bool = False,
    ) -> None:
        fields = {"session_id": self.session_id, "recorded_at": at}
        self.recent_turns.extend((
            RecentTurn(**fields, role=role, turn_id=request.request_id, text=request.query),
            RecentTurn(**fields, role=ActorRole.ASSISTANT, turn_id=request.request_id, text=response.reply),
        ))
        del self.recent_turns[:-30]
        task_status = {"success": "completed", "clarify": "pending", "failed": "failed", "partial": "failed"}
        self.tasks.append(RememberedTask(
            **fields, task_id=request.request_id, summary=request.query,
            status="failed" if interrupted else task_status[response.status],
        ))
        del self.tasks[:-20]
        if match := PREFERENCE.fullmatch(request.query):
            self.preferences[role] = Preference(
                **fields, role=role, key="stated_preference", value=match[1], source_turn_id=request.request_id,
            )
        self.transitions.extend(
            (role, VehicleTransition(**fields, **operation.model_dump())) for operation in operations
        )
        del self.transitions[:-20]
        report = response.execution
        if report is None:
            return
        targets = set()
        for step, outcome in zip(report.plan.steps, report.outcomes, strict=True):
            if not isinstance(outcome, ToolSucceeded):
                continue
            name = step.call.name
            if name in {"set_driver_temperature", "set_passenger_temperature"}:
                targets.add(name.removeprefix("set_").removesuffix("_temperature"))
            for entity in result_entities(outcome.result):
                self.entities.pop(entity.entity_id, None)
                self.entities[entity.entity_id] = RememberedEntity(**fields, entity=entity)
            if isinstance(outcome.result, Weather):
                self.facts["weather_condition"] = Fact(
                    **fields, key="weather_condition", value=outcome.result.condition, role=ActorRole.SERVICE,
                    source="service", source_id=outcome.result.entity_id, trust="observed",
                )
        while len(self.entities) > 30:
            del self.entities[next(iter(self.entities))]
        if targets:
            key = f"temperature_reference_{role.value}"
            self.facts[key] = Fact(
                **fields, key=key, value=",".join(sorted(targets)),
                role=ActorRole.SERVICE, source="simulator", source_id=str(request.request_id), trust="observed",
            )


def result_entities(result) -> tuple:
    if isinstance(result, ResultList):
        return result.items
    if isinstance(result, PlaceResolution):
        return result.candidates
    if isinstance(result, RouteOptions):
        return result.routes
    if isinstance(result, MusicStateResult):
        track = result.state.current_track
        return (track,) if track else ()
    if isinstance(result, (Place, ResolvedPlace, Route, Weather, Song, Playlist)):
        return (result,)
    return ()


class ContextV2:
    def __init__(self, *, capacity: int = 256, ttl_seconds: int = 1800, max_records: int = 96) -> None:
        if capacity < 1:
            raise ValueError("Context session capacity must be positive.")
        self.budget = ContextBudget(max_records=max_records, ttl_seconds=ttl_seconds)
        self._capacity = capacity
        self._sessions: OrderedDict[UUID, SessionWindow] = OrderedDict()

    @asynccontextmanager
    async def access(self, session_id: UUID) -> AsyncIterator[SessionWindow]:
        now = datetime.now(timezone.utc)
        for key, window in list(self._sessions.items()):
            if not window.users and (now - window.last_seen).total_seconds() >= self.budget.ttl_seconds:
                del self._sessions[key]
        window = self._sessions.get(session_id)
        if window is None:
            if len(self._sessions) >= self._capacity:
                idle = next((key for key, candidate in self._sessions.items() if not candidate.users), None)
                if idle is None:
                    raise BusySessions
                del self._sessions[idle]
            window = self._sessions[session_id] = SessionWindow(session_id, now)
        window.users += 1
        self._sessions.move_to_end(session_id)
        try:
            async with window.lock:
                yield window
        finally:
            window.users -= 1
            window.last_seen = datetime.now(timezone.utc)

    async def read(self, session_id: UUID) -> ContextSnapshot:
        async with self.access(session_id) as window:
            return window.capture(datetime.now(timezone.utc), self.budget)

    async def register_view(self, view: ServerResultSet) -> None:
        async with self.access(view.session_id) as window:
            window.register_view(view)


class BusySessions(Exception):
    pass
