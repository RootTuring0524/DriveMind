"""Dev-only, event-driven one-shot tasks. No timer, model or network in the event loop."""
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
    ActionConfirmation, AdjustTemperature, EnergyCondition, ExecutionTrace, MotionCondition,
    Notification, ScenarioAccess, ScenarioEvent, ScenarioRule, ScenarioSnapshot, SetTemperature,
    TaskCommand, TaskRecord, TaskState, TimeCondition,
)
from .ledger import Ledger
from .state import Session

if TYPE_CHECKING:
    from .runtime import Runtime

FRESH = timedelta(seconds=60)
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


def evaluate(rule: ScenarioRule, event: ScenarioEvent, now: datetime) -> str | None:
    data = event.telemetry
    if data.source != "simulator" or not data.observed_at <= now < data.observed_at + FRESH:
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
            if now >= task.rule.expires_at or (c and now >= c.expires_at):
                self.tasks[key] = transition(task, "expired", now, reason="deadline")
            elif c and (session.vehicle.revision != c.vehicle_revision or not self.latest
                        or c.sequence != self.latest.sequence or c.event_id != self.latest.event_id):
                self.tasks[key] = transition(task, "expired", now, reason="stale_state")


class ScenarioHub:
    def __init__(self, runtime: "Runtime"):
        self.runtime = runtime
        self.books: dict[UUID, Book] = {}
        self.clock = lambda: datetime.now(UTC)
        path = runtime.settings.ledger_path
        self.journal = Ledger(path.with_name(path.name + ".tasks.jsonl"), runtime.redactor)

    def open(self) -> ScenarioAccess:
        if self.runtime.settings.mode != Mode.DEV:
            raise ScenarioError("simulation_disabled", 403)
        if len(self.books) >= 128 or len(self.runtime.sessions) >= 512:
            raise ScenarioError("session_limit", 429)
        sid, token = uuid4(), token_urlsafe(32)
        session = self.runtime.sessions[sid] = Session(managed=True)
        book = self.books[sid] = Book(sha256(token.encode()).digest())
        registry = self.runtime.registry
        return ScenarioAccess(token=token, snapshot=book.snapshot(sid, session),
                              policies=tuple(registry.get(n).policy for n in registry.names()))

    def authorize(self, sid: UUID, token: str) -> Book:
        book = self.books.get(sid)
        if not book or not compare_digest(book.token_hash, sha256(token.encode()).digest()):
            raise ScenarioError("access_denied", 403)
        return book

    async def dispatch(self, sid: UUID, token: str, message: ScenarioRule | ScenarioEvent | TaskCommand | None = None):
        started = perf_counter()
        self.authorize(sid, token)
        session = self.runtime.sessions[sid]
        async with session.lock:
            original = self.authorize(sid, token)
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
            terminal = isinstance(message, TaskCommand) and message.decision in {"cancel", "confirm"}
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
                    await self.ingest(book, draft, message, now, trace_id, calls)
                    code = "evaluated"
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
                source="simulator" if isinstance(message, ScenarioEvent) else "user",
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
            self.publish(sid, draft, book, str(key))
            session.commit(draft)
            return book.snapshot(sid, session)

    def publish(self, sid, draft, book, request_id):
        # Durable evidence before in-memory publication. Never replay a journal as authority.
        snapshot = book.snapshot(sid, draft)
        self.journal.append({"request_id": request_id, **snapshot.model_dump(mode="json", exclude={"traces"}),
                             "trace": book.traces[-1].model_dump(mode="json") if request_id != "expiry" else None},
                            durable=True)
        self.books[sid] = book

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

    async def ingest(self, book, session, event, now, trace_id, calls):
        data = event.telemetry
        if data.source != "simulator" or (data.position and data.position.source != "simulator"):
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
        reading = None
        for key, task in book.tasks.items():
            if task.state != "active":
                continue
            rule = task.rule
            reason = evaluate(rule, event, now)
            if task.notification and task.notification.suppress_until and now < task.notification.suppress_until:
                reason = "cooldown"
            if reason:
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
                policy = self.runtime.registry.get("temperature_set").policy
                if c.owner != "driver" or policy.scenario != "confirm_parked" or not task.rule.enabled:
                    raise ScenarioError("permission_denied", 403)
                if reason := evaluate(task.rule, book.latest, now):
                    raise ScenarioError(reason)
                running = transition(task, "running", now)
                plan = Plan(steps=(Step(id="apply", tool=policy.tool, arguments={"value": c.action.value_c}),))
                # A slow or cancelled handler must not publish a late operation.
                working = session.draft()
                outcome, = await self.runtime.executor.execute(plan, working, trace_id, c.owner, None, grant=plan)
                finished = self.clock()
                if finished >= c.expires_at or evaluate(task.rule, book.latest, finished):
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
