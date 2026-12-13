"""One-shot tasks with isolated simulation and server-owned observations. Timer ticks use only the last trusted observation."""
import asyncio
import logging
from collections import deque
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
from time import perf_counter
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from drivemind.contracts import Mode, Plan, Step, Usage
from drivemind.contracts_v4 import (
    ActionConfirmation, AdjustTemperature, CockpitAccess, CockpitSnapshot, EnergyCondition, ExecutionTrace, JourneyPlan, MotionCondition,
    Notification, ScenarioAccess, ScenarioEvent, ScenarioRule, ScenarioSnapshot, SetTemperature,
    SnapshotUpdate, TaskCheckpoint, TaskCommand, TaskRecord, TaskState, TimeCondition,
    JourneyCondition, SpeechHealthCondition, TaskCompletedCondition, WeatherObservedCondition,
)
from .confirmations import current_reviews, discard_inactive
from .ledger import Ledger
from .state import Session
from .rule_changes import RuleChange
from .rule_language import preview_rule
from .preferences import PreferenceCommand, Preferences

if TYPE_CHECKING:
    from .runtime import Runtime

FRESH = timedelta(seconds=60)
LOG = logging.getLogger(__name__)
TRANSITIONS = {
    "draft": {"active", "paused"},
    "active": {"triggered", "paused", "cancelled", "expired"},
    "triggered": {"pending", "failed"},
    "pending": {"running", "cancelled", "expired", "paused", "active"},
    "running": {"completed", "failed"},
    "paused": {"active", "cancelled", "expired"},
}


class ScenarioError(Exception):
    def __init__(self, code: str, status: int = 409):
        self.code, self.status = code, status
        super().__init__(code)


def transition(task: TaskRecord, state: TaskState, now: datetime, **changes) -> TaskRecord:
    if state not in TRANSITIONS.get(task.state, ()):
        raise ScenarioError("invalid_transition")
    data = dict(task, state=state, version=task.version + 1, updated_at=now,
                confirmation=None, notification=None, reason=None)
    return TaskRecord.model_validate(data | changes)


def evaluate(rule: ScenarioRule, event: ScenarioEvent, now: datetime, matches=None) -> str | None:
    data = event.telemetry
    expiry = data.observed_at + FRESH
    provenance = data.provenance
    if provenance and provenance.valid_until:
        expiry = min(expiry, provenance.valid_until)
    if (data.source not in {"simulator", "real"} or not data.observed_at <= now < expiry
            or (provenance and provenance.degraded)):
        return "stale_telemetry"
    if data.motion is None or data.speed_kmh is None:
        return "motion_unknown"
    if data.motion != "parked" or data.speed_kmh != 0:
        return "not_parked"
    for predicate in rule.all_of:
        if isinstance(predicate, EnergyCondition):
            if data.soc_pct is None:
                return "energy_unknown"
            if data.soc_pct >= predicate.threshold_pct:
                return "condition_false"
        elif isinstance(predicate, MotionCondition):
            if data.motion != predicate.equals:
                return "condition_false"
        elif isinstance(predicate, TimeCondition):
            if not predicate.start <= now < predicate.end:
                return "outside_window"
        elif matches is not None:
            if reason := matches(predicate):
                return reason
        else:
            return "unsupported_condition"
    return None


@dataclass
class Book:
    token_hash: bytes
    tasks: dict[UUID, TaskRecord] = field(default_factory=dict)
    seen: dict[UUID, bytes] = field(default_factory=dict)
    latest: ScenarioEvent | None = None
    traces: deque[ExecutionTrace] = field(default_factory=lambda: deque(maxlen=32))

    def snapshot(self, sid, session):
        return ScenarioSnapshot(session_id=sid, vehicle=session.vehicle, latest=self.latest,
                                tasks=tuple(self.tasks.values()), traces=tuple(self.traces))

    def expire(self, session, now):
        for key, task in self.tasks.items():
            if "expired" not in TRANSITIONS.get(task.state, ()):
                continue
            c = task.confirmation
            window_ended = any(isinstance(predicate, TimeCondition) and now >= predicate.end
                               for predicate in task.rule.all_of)
            if window_ended or now >= task.rule.expires_at or (c and now >= c.expires_at):
                self.tasks[key] = transition(task, "expired", now, reason="deadline")
            elif c and (session.vehicle.revision != c.vehicle_revision or not self.latest
                        or c.sequence != self.latest.sequence or c.event_id != self.latest.event_id):
                self.tasks[key] = transition(task, "expired", now, reason="stale_state")


class ScenarioHub:
    def __init__(self, runtime: "Runtime"):
        self.runtime = runtime
        self.books: dict[UUID, Book] = {}
        self.process_id = uuid4()
        self.clock = lambda: datetime.now(UTC)
        path = runtime.settings.ledger_path
        self.journal = Ledger(path.with_name(path.name + ".tasks.jsonl"), runtime.redactor)

    def open(self) -> ScenarioAccess:
        if self.runtime.settings.mode != Mode.DEV:
            raise ScenarioError("simulation_disabled", 403)
        token, sid, session, book, policies = self._create_session()
        return ScenarioAccess(token=token, snapshot=book.snapshot(sid, session), policies=policies)

    def open_cockpit(self) -> CockpitAccess:
        token, sid, session, book, policies = self._create_session()
        return CockpitAccess(token=token, snapshot=self._cockpit(sid, session, book), policies=policies)

    def _create_session(self):
        if len(self.books) >= 128 or len(self.runtime.sessions) >= 512:
            raise ScenarioError("session_limit", 429)
        sid, token = uuid4(), token_urlsafe(32)
        session = self.runtime.sessions[sid] = Session(managed=True, session_id=sid)
        book = self.books[sid] = Book(sha256(token.encode()).digest())
        session.services = self.runtime.services
        registry = self.runtime.registry
        return token, sid, session, book, tuple(registry.get(n).policy for n in registry.names())

    def _journey_stale(self, session, latest):
        if session.journey is None:
            return False
        return not self._journey_basis_current(session, latest, session.journey)

    def _journey_basis_current(self, session, latest, plan):
        if latest is None or latest.vehicle_revision != session.vehicle.revision:
            return False
        data = latest.telemetry
        now = self.clock()
        if not data.observed_at <= now < data.observed_at + FRESH:
            return False
        if data.provenance and (data.provenance.degraded or (
                data.provenance.valid_until and now >= data.provenance.valid_until)):
            return False
        return (plan.vehicle_revision, plan.telemetry_sequence) == (session.vehicle.revision, latest.sequence)

    def _cockpit(self, sid, session, book):
        journey = session.journey
        stale = self._journey_stale(session, book.latest)
        return CockpitSnapshot(session_id=sid, cursor=session.cursor, mode=self.runtime.settings.mode,
                               vehicle=session.vehicle, telemetry=book.latest, view=session.view, journey=journey, journey_stale=stale,
                               tasks=tuple(book.tasks.values()),
                               confirmations=current_reviews(session, self.clock()),
                               services=self.runtime.services)

    async def set_journey(self, plan: JourneyPlan):
        """Publish an algorithm result to the shared session without changing vehicle controls."""
        session = self.runtime.sessions.get(plan.session_id)
        if session is None or plan.session_id not in self.books:
            raise ScenarioError("access_denied", 403)
        plan = JourneyPlan.model_validate(plan.model_dump())
        async with session.lock:
            latest = self.books[plan.session_id].latest
            if not self._journey_basis_current(session, latest, plan):
                raise ScenarioError("stale_state")
            if plan.energy:
                for field, value in (("capacity_kwh", plan.energy.capacity_kwh),
                                     ("initial_soc_pct", plan.energy.initial_soc_pct),
                                     ("consumption_kwh_per_100km", plan.energy.consumption_kwh_per_100km)):
                    observed = "soc_pct" if field == "initial_soc_pct" else field
                    if value is not None and getattr(latest.telemetry, observed) != value:
                        raise ScenarioError("energy_basis_mismatch")
            if session.journey != plan:
                session.journey = plan
                session.journey_stale = False
                session.changed("journey")

    async def updates(self, sid: UUID, token: str, after: int | None) -> SnapshotUpdate:
        self.authorize(sid, token)
        session = self.runtime.sessions[sid]
        async with session.lock:
            book = self._expire(sid, session, self.books[sid])
            stale = self._journey_stale(session, book.latest)
            if stale != session.journey_stale:
                session.journey_stale = stale
                session.changed("journey")
            before = len(session.pending)
            discard_inactive(session, self.clock())
            if len(session.pending) != before:
                session.changed("confirmation")
            if session.services != self.runtime.services:
                session.services = self.runtime.services
                session.changed("services")
            reset = after is None or after > session.cursor or after < session.cursor - len(session.changes)
            changes = tuple(row for row in session.changes if not reset and row.cursor > after)
            snapshot = self._cockpit(sid, session, book) if reset or changes else None
            return SnapshotUpdate(cursor=session.cursor, reset=reset, changes=changes, snapshot=snapshot)

    def _expire(self, sid, session, original):
        book = replace(original, tasks=original.tasks.copy())
        book.expire(session, self.clock())
        if original.tasks != book.tasks:
            self.publish(sid, session, book, "expiry")
            return book
        return original

    def parked(self, session: Session) -> bool:
        book = self.books.get(session.session_id)
        latest = book.latest if book else None
        if latest is None or latest.vehicle_revision != session.vehicle.revision:
            return False
        data = latest.telemetry
        now = self.clock()
        provenance = data.provenance
        return (data.motion == "parked" and data.speed_kmh == 0
                and data.observed_at <= now < data.observed_at + FRESH
                and not (provenance and (provenance.degraded
                         or (provenance.valid_until and now >= provenance.valid_until))))

    def authorize(self, sid: UUID, token: str) -> Book:
        book = self.books.get(sid)
        if not book or not compare_digest(book.token_hash, sha256(token.encode()).digest()):
            raise ScenarioError("access_denied", 403)
        return book

    async def preferences(self, sid, token, speaker, command: PreferenceCommand | None = None):
        self.authorize(sid, token)
        session = self.runtime.sessions[sid]
        async with session.lock:
            if command:
                if command.operation == "save":
                    session.preferences[speaker] = command.values
                else:
                    session.preferences.pop(speaker, None)
            return session.preferences.get(speaker, Preferences())

    def preview(self, sid, token, query, speaker):
        self.authorize(sid, token)
        rule = preview_rule(query, sid, speaker, self.clock())
        if rule is None:
            raise ScenarioError("rule_preview_unsupported", 422)
        return rule

    async def dispatch(self, sid: UUID, token: str,
                       message: ScenarioRule | ScenarioEvent | TaskCommand | RuleChange | None = None):
        self.authorize(sid, token)
        if isinstance(message, ScenarioEvent) and self.runtime.settings.mode != Mode.DEV:
            raise ScenarioError("simulation_disabled", 403)
        return await self._dispatch(sid, message, trusted=False)

    async def observe(self, event: ScenarioEvent):
        """Internal source boundary. HTTP clients cannot claim a trusted observation."""
        if self.runtime.settings.mode != Mode.LIVE or event.telemetry.source != "real":
            raise ScenarioError("source_denied", 403)
        if event.session_id not in self.books:
            raise ScenarioError("access_denied", 403)
        return await self._dispatch(event.session_id, event, trusted=True)

    async def _dispatch(self, sid, message, *, trusted):
        started = perf_counter()
        session = self.runtime.sessions[sid]
        async with session.lock:
            original = self.books[sid]
            book = replace(original, tasks=original.tasks.copy(), traces=original.traces.copy())
            draft = session.draft()
            now = self.clock()
            book.expire(draft, now)
            if message is None:
                if original.tasks != book.tasks:
                    self.publish(sid, draft, book, "expiry")
                return book.snapshot(sid, draft)
            if message.session_id != sid:
                raise ScenarioError("access_denied", 403)
            if isinstance(message, ScenarioEvent):
                key = message.event_id
            elif isinstance(message, ScenarioRule):
                key = message.rule_id
            else:
                key = message.request_id
            digest = sha256(message.model_dump_json().encode()).digest()
            if key in book.seen:
                if book.seen[key] != digest:
                    raise ScenarioError("id_conflict")
                return book.snapshot(sid, draft)
            # Reserve capacity for one terminal command per task.
            terminal = ((isinstance(message, TaskCommand) and message.decision in {"cancel", "confirm"})
                        or (isinstance(message, RuleChange) and message.action == "delete"))
            if len(book.seen) >= 4096 and not terminal:
                raise ScenarioError("history_limit", 429)

            trace_id = uuid4()
            calls = []
            task_id = None
            denied = None
            try:
                if isinstance(message, ScenarioRule):
                    task = self.register(book, message, now)
                    task_id, code = task.task_id, task.state
                elif isinstance(message, ScenarioEvent):
                    await self.ingest(book, draft, message, now, trace_id, calls, trusted=trusted)
                    code = "evaluated"
                elif isinstance(message, RuleChange):
                    task_id = message.task_id
                    code = self.change_rule(book, message, now)
                else:
                    task_id = message.task_id
                    code = await self.control(book, draft, message, now, trace_id, calls)
            except ScenarioError as exc:
                denied, code = exc, exc.code
            book.expire(draft, self.clock())
            trace = ExecutionTrace(
                trace_id=trace_id, session_id=sid, task_id=task_id,
                event_id=(message.event_id if isinstance(message, ScenarioEvent) else
                          book.latest.event_id if book.latest else None),
                source=("provider" if trusted else "simulator") if isinstance(message, ScenarioEvent) else "user",
                code=code, latency_ms=(perf_counter() - started) * 1000, outcomes=tuple(calls),
                operations=tuple(op for op in draft.operations if op.turn_id == trace_id),
                usage=Usage(input_tokens=0, output_tokens=0),
            )
            if denied:
                self.journal.append({"request_id": str(key), "denied": code,
                                     "trace": trace.model_dump(mode="json")})
                raise denied
            book.traces.append(trace)
            book.seen = {**book.seen, key: digest}
            self.publish(sid, draft, book, key, digest)
            session.commit(draft)
            return book.snapshot(sid, session)

    async def run_clock(self):
        while True:
            await asyncio.sleep(1)
            for sid in tuple(self.books):
                try:
                    await self.tick(sid)
                except OSError:
                    LOG.warning("Unable to write scenario clock checkpoint", exc_info=True)

    async def tick(self, sid: UUID):
        """Evaluate time and fact transitions without creating a telemetry observation."""
        started = perf_counter()
        session = self.runtime.sessions[sid]
        if session.lock.locked():
            return
        async with session.lock:
            original = self.books[sid]
            if not any(task.state in {"active", "pending", "paused"} for task in original.tasks.values()):
                return
            draft = session.draft()
            book = replace(original, tasks=original.tasks.copy(), traces=original.traces.copy())
            now = self.clock()
            book.expire(draft, now)
            trace_id = uuid4()
            calls = []
            if book.latest and book.latest.vehicle_revision == session.vehicle.revision:
                await self.evaluate_tasks(book, draft, book.latest, now, trace_id, calls, timed_only=True)
            if book.tasks == original.tasks:
                return
            book.traces.append(ExecutionTrace(
                trace_id=trace_id, session_id=sid, event_id=book.latest.event_id if book.latest else None,
                source="provider" if book.latest and book.latest.telemetry.source == "real" else "simulator",
                code="clock_evaluated", latency_ms=(perf_counter() - started) * 1000, outcomes=tuple(calls), operations=(),
                usage=Usage(input_tokens=0, output_tokens=0),
            ))
            self.publish(sid, draft, book, trace_id)

    @staticmethod
    def change_rule(book, command: RuleChange, now):
        task = book.tasks.get(command.task_id)
        if task is None:
            raise ScenarioError("task_missing", 404)
        if command.version != task.version:
            raise ScenarioError("version_conflict")
        if command.action == "delete":
            del book.tasks[task.task_id]
            return "deleted"
        rule = command.replacement
        if rule.rule_id != task.rule.rule_id or rule.owner != task.rule.owner:
            raise ScenarioError("rule_identity_conflict")
        if task.state not in {"pending", "active", "paused"}:
            raise ScenarioError("invalid_transition")
        if not now < rule.expires_at <= now + timedelta(days=7):
            raise ScenarioError("invalid_deadline")
        # Editing invalidates a pending confirmation even if the new action happens to match.
        old_notice = task.notification if task.notification and task.notification.suppress_until else None
        book.tasks[task.task_id] = TaskRecord(
            task_id=task.task_id, rule=rule, state="active" if rule.enabled else "paused",
            version=task.version + 1, updated_at=now, notification=old_notice, reason="rule_replaced",
        )
        return "replaced"

    def publish(self, sid, draft, book, request_id, digest=None):
        # Durable evidence before in-memory publication. Never replay a journal as authority.
        session = self.runtime.sessions[sid]
        checkpoint = TaskCheckpoint(
            process_id=self.process_id, session_id=sid, cursor=session.cursor + 1, request_id=request_id,
            digest_sha256=digest.hex() if digest else None, vehicle=draft.vehicle,
            latest=book.latest, tasks=tuple(book.tasks.values()),
            trace=book.traces[-1] if request_id != "expiry" else None,
        )
        self.journal.append(checkpoint.model_dump(mode="json"), durable=True)
        self.books[sid] = book
        session.changed("scenario")

    @staticmethod
    def register(book, rule, now):
        if rule.owner != "driver":
            raise ScenarioError("owner_denied", 403)
        if not now < rule.expires_at <= now + timedelta(days=7):
            raise ScenarioError("invalid_deadline")
        if len(book.tasks) >= 32:
            raise ScenarioError("task_limit", 429)
        task = TaskRecord(task_id=uuid4(), rule=rule, state="draft", version=0, updated_at=now)
        task = transition(task, "active" if rule.enabled else "paused", now)
        book.tasks[task.task_id] = task
        return task

    async def ingest(self, book, session, event, now, trace_id, calls, *, trusted=False):
        data = event.telemetry
        if not trusted and (data.source != "simulator" or (data.position and data.position.source != "simulator")):
            raise ScenarioError("source_denied", 403)
        if event.vehicle_revision != session.vehicle.revision:
            raise ScenarioError("stale_state")
        if book.latest and (event.sequence <= book.latest.sequence
                            or data.observed_at < book.latest.telemetry.observed_at):
            raise ScenarioError("out_of_order")
        if not data.observed_at <= now < data.observed_at + FRESH:
            raise ScenarioError("stale_telemetry")
        book.latest = event
        book.expire(session, now)
        await self.evaluate_tasks(book, session, event, now, trace_id, calls)

    def assess(self, rule, event, now, session, book):
        """Evaluate source-owned facts under the same session lock as proposals and execution."""
        def matches(predicate):
            if isinstance(predicate, WeatherObservedCondition):
                city = predicate.city.strip().removesuffix("市")
                observation = session.weather.get(city)
                if observation is None:
                    return "weather_unknown"
                observed_at, result = observation
                provenance = result.provenance
                if (result.degraded or result.source == "cache" or result.weather in (None, "unknown")
                        or not observed_at <= now < observed_at + FRESH
                        or (result.source == "real" and (not provenance or not provenance.valid_until))
                        or (provenance and (
                            (provenance.observed_at and provenance.observed_at > now)
                            or (provenance.valid_until and provenance.valid_until <= now)))):
                    return "weather_unknown"
                return None if result.weather == predicate.equals else "condition_false"
            if isinstance(predicate, JourneyCondition):
                plan = session.journey
                if not plan or not self._journey_basis_current(session, event, plan):
                    return "journey_unknown"
                return None if plan.plan_id == predicate.plan_id and plan.selected_id else "condition_false"
            if isinstance(predicate, SpeechHealthCondition):
                health = getattr(self.runtime.services, predicate.channel)
                if not health.observed_at or not health.observed_at <= now < health.observed_at + FRESH:
                    return "service_unknown"
                return None if health.state == predicate.equals else "condition_false"
            if isinstance(predicate, TaskCompletedCondition):
                task = book.tasks.get(predicate.task_id)
                if not task:
                    return "task_unknown"
                return None if task.state == "completed" else "condition_false"
            return "unsupported_condition"

        return evaluate(rule, event, now, matches)

    async def evaluate_tasks(self, book, session, event, now, trace_id, calls, *, timed_only=False):
        data = event.telemetry
        reading = None
        for key, task in book.tasks.items():
            if task.state != "active":
                continue
            rule = task.rule
            if timed_only and not any(not isinstance(p, (MotionCondition, EnergyCondition)) for p in rule.all_of):
                continue
            reason = self.assess(rule, event, now, session, book)
            if task.notification and task.notification.suppress_until and now < task.notification.suppress_until:
                reason = "cooldown"
            if reason:
                if timed_only and task.reason == reason:
                    continue
                book.tasks[key] = task.model_copy(update={"reason": reason, "version": task.version + 1,
                                                          "updated_at": now})
                continue
            task = transition(task, "triggered", now)
            action = rule.action
            if isinstance(action, AdjustTemperature):
                if reading is None:
                    plan = Plan(steps=(Step(id="read", tool="vehicle_status", arguments={}),))
                    reading, = await self.runtime.executor.execute(plan, session, trace_id, "driver", None, grant=Plan())
                    calls.append(reading)
                result = reading.result
                if (not result or result.degraded or result.source != "simulator"
                        or result.temperature_c != session.vehicle.temperature_c):
                    book.tasks[key] = transition(task, "failed", now, reason="reading_unavailable")
                    continue
                value = result.temperature_c + action.delta_c
                if not 16 <= value <= 30:
                    book.tasks[key] = transition(task, "failed", now, reason="temperature_out_of_bounds")
                    continue
                action = SetTemperature(kind="set_temperature", value_c=value)
            deadlines = [c.end for c in rule.all_of if isinstance(c, TimeCondition)]
            if data.provenance and data.provenance.valid_until:
                deadlines.append(data.provenance.valid_until)
            expiry = min(rule.expires_at, data.observed_at + FRESH, now + timedelta(seconds=30), *deadlines)
            confirmation = ActionConfirmation(
                confirmation_id=uuid4(), session_id=event.session_id, event_id=event.event_id,
                task_id=key, owner=rule.owner, action=action, sequence=event.sequence,
                vehicle_revision=session.vehicle.revision, expires_at=expiry,
            )
            notice = Notification(notification_id=uuid4(), task_id=key, priority="normal",
                                  text=f"是否将模拟主驾温度设为 {action.value_c}°C？", expires_at=expiry)
            book.tasks[key] = transition(task, "pending", now, confirmation=confirmation, notification=notice)

    async def control(self, book, session, cmd, now, trace_id, calls):
        task = book.tasks.get(cmd.task_id)
        if not task:
            raise ScenarioError("task_missing", 404)
        if task.version != cmd.version:
            raise ScenarioError(task.reason if task.state == "expired" else "version_conflict")
        decision = cmd.decision
        if decision in ("pause", "resume", "cancel"):
            target = {"pause": "paused", "resume": "active", "cancel": "cancelled"}[decision]
            if decision == "resume" and task.state != "paused":
                raise ScenarioError("invalid_transition")
            suppression = task.notification if task.notification and task.notification.suppress_until else None
            new = transition(task, target, now, notification=suppression if target != "cancelled" else None,
                             rule=task.rule.model_copy(update={"enabled": target == "active"}))
        else:
            c = task.confirmation
            if task.state != "pending" or not c or c.confirmation_id != cmd.confirmation_id:
                raise ScenarioError("confirmation_invalid")
            if decision == "reject":
                until = min(task.rule.expires_at, now + timedelta(seconds=task.rule.cooldown_s))
                notice = task.notification.model_copy(update={"suppress_until": until})
                new = transition(task, "active", now, reason="rejected", notification=notice)
            else:
                tool = self.runtime.registry.get("temperature_set")
                if tool is None:
                    raise ScenarioError("tool_unavailable", 503)
                policy = tool.policy
                if c.owner != "driver" or policy.scenario != "confirm_parked" or not task.rule.enabled:
                    raise ScenarioError("permission_denied", 403)
                if reason := self.assess(task.rule, book.latest, now, session, book):
                    raise ScenarioError(reason)
                running = transition(task, "running", now)
                plan = Plan(steps=(Step(id="apply", tool=policy.tool, arguments={"value": c.action.value_c}),))
                # A slow or cancelled handler must not publish a late operation.
                working = session.draft()
                outcome, = await self.runtime.executor.execute(plan, working, trace_id, c.owner, None, grant=plan)
                finished = self.clock()
                if finished >= c.expires_at or self.assess(task.rule, book.latest, finished, session, book):
                    outcome = outcome.model_copy(update={"status": "failed", "code": "deadline", "result": None})
                elif outcome.status == "succeeded":
                    session.commit(working)
                calls.append(outcome)
                if outcome.status == "succeeded":
                    new = transition(running, "completed", finished)
                else:
                    new = transition(running, "failed", finished, reason=outcome.code)
        book.tasks[task.task_id] = new
        return new.state
