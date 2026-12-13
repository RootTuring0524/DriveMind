"""Scenario lifecycle, capability-bound sessions and source-checked execution."""
import asyncio
import logging
from collections import deque
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from secrets import compare_digest, token_urlsafe
from time import monotonic, perf_counter
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from pydantic import ValidationError

from drivemind.contracts import Location, Mode, Plan, Step, TurnRequest, TurnResult, Usage
from drivemind.contracts_v4 import (
    ActionConfirmation, AdjustTemperature, BusinessCondition, BusinessFact, CockpitAccess, CockpitSnapshot,
    EnergyCondition, EnergyReserveCondition, ExecutionTrace, FollowOnTask, JourneyCondition, JourneyEdit, JourneyPlan,
    MotionCondition, Notification, ReminderAction, RouteReachabilityCondition, ScenarioAccess, ScenarioEvent,
    ScenarioRule, ScenarioSnapshot, ScenarioSteps, SetTemperature, SnapshotUpdate, SpeechHealthCondition,
    TaskCheckpoint, TaskCommand, TaskCompletedCondition, TaskFailedCondition, TaskRecord, TaskRecovery, TaskState,
    TimeCondition, WeatherObservedCondition,
    SimulationDriveRequest, SimulationFaultRequest, SimulationOutcome, SimulationAnomaly,
)
from .confirmations import current_reviews, discard_inactive
from .journey_change import fulfills
from .ledger import Ledger
from .state import Session
from .rule_changes import RuleChange
from .rule_language import preview_rule
from .preferences import PreferenceCommand, Preferences
from .profile_store import (
    Archive, ArchivedTask, Binding, ConversationSummary, ProfileCapability, ProfileHistory,
    RecoveryError, RecoveryStore,
)

if TYPE_CHECKING:
    from .runtime import Runtime

FRESH = timedelta(seconds=60)
PROFILE_AGE = timedelta(days=180)
SESSION_IDLE_S = 30 * 60
TERMINAL = {"completed", "failed", "cancelled", "expired"}
LOG = logging.getLogger(__name__)
TRANSITIONS = {
    "draft": {"active", "paused"},
    "active": {"triggered", "paused", "cancelled", "expired"},
    "triggered": {"pending", "running", "failed"},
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


def fresh_telemetry(event, now):
    if not event:
        return False
    data = event.telemetry
    provenance = data.provenance
    return (data.source in {"simulator", "real"} and data.observed_at <= now < data.observed_at + FRESH
            and not (provenance and (provenance.degraded or (
                provenance.valid_until and now >= provenance.valid_until))))


def evaluate(rule: ScenarioRule, event: ScenarioEvent | None, now: datetime, matches=None, *, parked=True) -> str | None:
    needs_motion = parked or any(isinstance(c, MotionCondition) for c in rule.all_of)
    needs_telemetry = needs_motion or any(isinstance(c, EnergyCondition) for c in rule.all_of)
    data = event.telemetry if event else None
    if needs_telemetry and not fresh_telemetry(event, now):
        return "stale_telemetry"
    if needs_motion and (data.motion is None or data.speed_kmh is None):
        return "motion_unknown"
    if parked and (data.motion != "parked" or data.speed_kmh != 0):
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
    notifications: deque[Notification] = field(default_factory=lambda: deque(maxlen=64))
    # A dev/contest product session receives one deterministic initial simulator
    # observation so the cockpit has a real (labelled simulator) basis.  The
    # first client event may replace it without looking like a sequence conflict.
    seeded: bool = False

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
        self.profiles: dict[UUID, Binding] = {}
        self.simulators: dict[UUID, object] = {}
        self.clock = lambda: datetime.now(UTC)
        path = runtime.settings.ledger_path
        self.recovery = RecoveryStore(path.with_name(path.name + ".profiles"))
        self.journal = Ledger(path.with_name(path.name + ".tasks.jsonl"), runtime.redactor)

    def open(self) -> ScenarioAccess:
        if self.runtime.settings.mode != Mode.DEV:
            raise ScenarioError("simulation_disabled", 403)
        # The legacy raw session endpoint starts with no observation; product
        # cockpit sessions get the explicit simulator seed in open_cockpit().
        token, sid, session, book, policies = self._create_session(seed_telemetry=False)
        return ScenarioAccess(token=token, snapshot=book.snapshot(sid, session), policies=policies)

    def open_cockpit(self) -> CockpitAccess:
        token, sid, session, book, policies = self._create_session()
        return CockpitAccess(token=token, snapshot=self._cockpit(sid, session, book), policies=policies)

    def _create_session(self, *, seed_telemetry: bool = True):
        if len(self.books) >= 128 or len(self.runtime.sessions) >= 512:
            raise ScenarioError("session_limit", 429)
        sid, token = uuid4(), token_urlsafe(32)
        session = self.runtime.sessions[sid] = Session(managed=True, session_id=sid)
        book = self.books[sid] = Book(sha256(token.encode()).digest())
        session.services = self.runtime.services
        if seed_telemetry and self.runtime.settings.mode != Mode.LIVE:
            # Explicitly simulated observation source, never a real sensor.
            try:
                from drivemind.services.vehicle_sim import SimulatedVehicle
                simulator = SimulatedVehicle(motion="parked", speed_kmh=0)
                self.simulators[sid] = simulator
                book.latest = simulator.as_event(session_id=sid, sequence=1,
                                                 vehicle_revision=session.vehicle.revision,
                                                 now=self.clock())
                book.seeded = True
            except Exception:
                # The product still works without seeded telemetry; every
                # consumer must handle an unknown observation honestly.
                self.books[sid] = Book(sha256(token.encode()).digest())
                book = self.books[sid]
        registry = self.runtime.registry
        return token, sid, session, book, tuple(registry.get(n).policy for n in registry.names())

    def _journey_stale(self, session, latest):
        if session.journey is None:
            return False
        return session.restored_journey or not self._journey_basis_current(session, latest, session.journey)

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
                               vehicle=session.vehicle, telemetry=book.latest, view=session.view, journey=journey, journey_stale=stale, journey_edit=session.journey_edit,
                               tasks=tuple(book.tasks.values()),
                               confirmations=current_reviews(session, self.clock()),
                               services=self.runtime.services, notifications=tuple(book.notifications))

    async def publish_fact(self, fact: BusinessFact):
        """Only assembled domain adapters can publish, with a current telemetry basis."""
        fact = BusinessFact.model_validate(fact.model_dump())
        sid = fact.session_id
        session = self.runtime.sessions.get(sid)
        if session is None or sid not in self.books:
            raise ScenarioError("access_denied", 403)
        async with session.lock:
            latest = self.books[sid].latest
            now = self.clock()
            p = fact.provenance
            if ((self.runtime.settings.mode == Mode.LIVE and p.kind == "simulated")
                    or (self.runtime.settings.mode != Mode.LIVE and p.kind == "real")):
                raise ScenarioError("source_denied", 403)
            if (not fresh_telemetry(latest, now) or fact.vehicle_revision != session.vehicle.revision
                    or latest.vehicle_revision != session.vehicle.revision or fact.telemetry_sequence != latest.sequence
                    or not p.observed_at <= now < p.valid_until or p.observed_at < latest.telemetry.observed_at
                    or (fact.journey_id and (not session.journey or session.restored_journey
                                             or fact.journey_id != session.journey.plan_id))):
                raise ScenarioError("stale_state")
            previous = session.business_facts.get(fact.kind)
            if previous == fact:
                return
            if previous and (previous.sequence >= fact.sequence or previous.fact_id == fact.fact_id):
                raise ScenarioError("out_of_order")
            draft = replace(session, business_facts={**session.business_facts, fact.kind: fact})
            self.persist_draft(sid, draft, business_fact=fact)
            session.business_facts = draft.business_facts
            session.changed("scenario")

    async def _refresh_derived_facts(self, sid: UUID):
        """Publish source-backed facts when a product task consumes them.

        Facts are not stored merely to create cursor noise: the consumer check
        keeps the product path efficient and preserves the bounded snapshot
        contract.  This method never grants a vehicle write.
        """
        if sid not in self.books:
            return
        book = self.books[sid]
        if not any(task.state == "active" and any(
                isinstance(predicate, BusinessCondition) for predicate in task.rule.all_of)
                   for task in book.tasks.values()):
            return
        try:
            from drivemind.services.business_facts import energy_fact, navigation_fact
        except ImportError:
            return
        for builder in (energy_fact, navigation_fact):
            try:
                fact = builder(self, sid)
                if fact is not None:
                    await self.publish_fact(fact)
            except ScenarioError:
                continue
            except Exception:
                LOG.exception("Derived fact publication failed")
                continue

    def _simulator(self, sid: UUID, book: Book):
        from drivemind.services.vehicle_sim import SimulatedVehicle
        latest = book.latest
        simulator = self.simulators.get(sid)
        if not isinstance(simulator, SimulatedVehicle):
            simulator = SimulatedVehicle(motion=None, speed_kmh=None)
            self.simulators[sid] = simulator
        if latest is not None:
            data = latest.telemetry
            if data.soc_pct is not None:
                simulator.soc_pct = data.soc_pct
            if data.capacity_kwh is not None:
                simulator.capacity_kwh = data.capacity_kwh
            if data.consumption_kwh_per_100km is not None:
                simulator.consumption_kwh_per_100km = data.consumption_kwh_per_100km
            if data.motion is not None:
                simulator.motion = data.motion
            if data.speed_kmh is not None:
                simulator.speed_kmh = data.speed_kmh
            if data.position is not None:
                simulator.position = data.position.point
        return simulator

    def _simulation_anomalies(self, sid: UUID, book: Book):
        from drivemind.services.vehicle_diagnostics import anomalies_for
        simulator = self.simulators.get(sid)
        codes = getattr(simulator, "fault_codes", ())
        if book.latest is None:
            return ()
        return tuple(SimulationAnomaly(
            code=item.code, severity=item.severity, title=item.title, message=item.message,
            manual_id=item.manual_id, manual_title=item.manual_title, source=item.source,
            observed_at=item.observed_at, vehicle_revision=item.vehicle_revision,
            telemetry_sequence=item.telemetry_sequence,
        ) for item in anomalies_for(
            book.latest.telemetry, simulated_codes=codes,
            vehicle_revision=self.runtime.sessions[sid].vehicle.revision,
            telemetry_sequence=book.latest.sequence))

    async def simulate_drive(self, command: SimulationDriveRequest, token: str) -> SimulationOutcome:
        if self.runtime.settings.mode == Mode.LIVE:
            raise ScenarioError("simulation_disabled", 403)
        self.authorize(command.session_id, token)
        session = self.runtime.sessions[command.session_id]
        if command.session_id not in self.books:
            raise ScenarioError("access_denied", 403)
        async with session.simulation_lock:
            async with session.lock:
                book = self.books[command.session_id]
                latest = book.latest
                if latest is None:
                    raise ScenarioError("telemetry_unavailable", 422)
                simulator = self._simulator(command.session_id, book)
                if command.park:
                    telemetry = simulator.park()
                else:
                    telemetry = simulator.drive(distance_km=command.distance_km,
                                                duration_s=command.duration_s,
                                                destination=command.destination)
                event = simulator.as_event(
                    session_id=command.session_id, sequence=latest.sequence + 1,
                    vehicle_revision=session.vehicle.revision, now=self.clock())
                # Keep the simulator observation and telemetry event consistent.
                event = event.model_copy(update={"telemetry": telemetry})
            snapshot = await self._dispatch(command.session_id, event, trusted=False)
            anomalies = self._simulation_anomalies(command.session_id, self.books[command.session_id])
            await self._refresh_derived_facts(command.session_id)
            async with session.lock:
                cockpit = self._cockpit(command.session_id, session, self.books[command.session_id])
            return SimulationOutcome(snapshot=cockpit, anomalies=anomalies)

    async def simulate_fault(self, command: SimulationFaultRequest, token: str) -> SimulationOutcome:
        if self.runtime.settings.mode == Mode.LIVE:
            raise ScenarioError("simulation_disabled", 403)
        self.authorize(command.session_id, token)
        session = self.runtime.sessions[command.session_id]
        async with session.simulation_lock:
            async with session.lock:
                book = self.books.get(command.session_id)
                if book is None or book.latest is None:
                    raise ScenarioError("telemetry_unavailable", 422)
                simulator = self._simulator(command.session_id, book)
                if command.action == "inject":
                    simulator.inject_fault(str(command.code))
                else:
                    simulator.clear_fault(str(command.code) if command.code is not None else None)
                snapshot = self._cockpit(command.session_id, session, book)
                anomalies = self._simulation_anomalies(command.session_id, book)
            return SimulationOutcome(snapshot=snapshot, anomalies=anomalies)

    def refresh_simulated_after_turn(self, sid: UUID) -> None:
        """Keep the server-owned simulator observation aligned with a new vehicle revision.

        This is dev/contest-only telemetry refresh.  It preserves the current
        motion/speed/SOC basis and never upgrades simulated data to real.  The
        refresh is marked seeded so proactive priority remains conservative until
        a client/provider observation arrives.
        """
        if self.runtime.settings.mode == Mode.LIVE:
            return
        book = self.books.get(sid)
        session = self.runtime.sessions.get(sid)
        if book is None or session is None or book.latest is None:
            return
        if book.latest.vehicle_revision == session.vehicle.revision:
            return
        if book.latest.telemetry.source != "simulator":
            return
        data = book.latest.telemetry
        now = self.clock()
        if not data.observed_at <= now < data.observed_at + FRESH:
            # Never turn an expired observation into a fresh parked basis just
            # because a cabin write happened.
            return
        provenance = data.provenance
        if provenance and (provenance.degraded
                           or (provenance.valid_until and now >= provenance.valid_until)):
            return
        simulator = self._simulator(sid, book)
        event = simulator.as_event(session_id=sid, sequence=book.latest.sequence,
                                   vehicle_revision=session.vehicle.revision, now=self.clock())
        book.latest = event
        book.seeded = True

    async def journey_turn(self, request: TurnRequest, intent, request_id: UUID | None = None):
        """Normal assistant entry for a *comprehensive* journey request.

        This uses the same ``plan_intent`` service as the form/API entry.  It is
        serialized per session, publishes through ``set_journey`` and returns a
        zero-model TurnResult.  Simple navigation deliberately does not call it.
        """
        session = self.runtime.sessions.get(request.session_id)
        if session is None or request.session_id not in self.books:
            return None
        digest = sha256(request.model_dump_json().encode()).digest()
        async with session.journey_turn_lock:
            if request_id is not None:
                previous = session.journey_turn_receipts.get(request_id)
                if previous is not None:
                    if previous[0] != digest:
                        raise ScenarioError("id_conflict")
                    return previous[1].model_copy(deep=True)
            started = perf_counter()
            epoch = session.journey_epoch
            from drivemind.services.amap import Amap
            from drivemind.services.journey_adapter import (
                plan_intent, resolver_for, route_source_for,
            )
            mode = self.runtime.settings.mode
            amap = Amap(self.runtime.settings)
            result = await plan_intent(
                self, intent, resolver=resolver_for(amap, live=mode == Mode.LIVE),
                route_source=route_source_for(amap, live=mode == Mode.LIVE), publish=False,
                lifecycle_epoch=epoch)
            published = result.plan is not None and result.status in {
                "planned", "unknown", "infeasible",
            }
            failure = None
            if published:
                try:
                    await self.set_journey(result.plan)
                except ScenarioError as exc:
                    failure = str(exc)
                    published = False
            if failure:
                status, error = "failed", failure
                reply = "行程依据已变化，未发布旧计划，请重新提出规划请求。"
            elif result.status == "planned":
                status, error = "success", None
                reply = result.explanation + " 行程已发布，可在行程面板查看；模拟数据不冒充真实预测。"
            elif result.status == "needs_clarification":
                status, error = "clarify", None
                reply = result.explanation
            else:
                status, error = "failed", "journey_unknown"
                reply = result.explanation + " 当前证据不足，未生成可执行路线。"
            turn = TurnResult(
                turn_id=uuid4(), session_id=request.session_id, mode=mode,
                path="fast", status=status, reply=reply, speech=reply,
                vehicle=session.vehicle, outcomes=(), actual_calls=(), operations=(),
                view=session.view, error=error, usage=Usage(input_tokens=0, output_tokens=0),
                latency_ms=(perf_counter() - started) * 1000,
                snapshot_cursor=session.cursor)
            if request_id is not None:
                session.journey_turn_receipts[request_id] = (digest, turn)
                if len(session.journey_turn_receipts) > 32:
                    del session.journey_turn_receipts[next(iter(session.journey_turn_receipts))]
            return turn

    async def set_journey(self, plan: JourneyPlan, *, edit_id: UUID | None = None, resolved: Location | None = None):
        """Publish an algorithm result to the shared session without changing vehicle controls."""
        session = self.runtime.sessions.get(plan.session_id)
        if session is None or plan.session_id not in self.books:
            raise ScenarioError("access_denied", 403)
        if (plan.plan_id in session.cancelled_journeys
                or (plan.lifecycle_epoch or 0) != session.journey_epoch):
            raise ScenarioError("journey_cancelled")
        plan = JourneyPlan.model_validate(plan.model_dump())
        async with session.lock:
            if (plan.plan_id in session.cancelled_journeys
                    or (plan.lifecycle_epoch or 0) != session.journey_epoch):
                raise ScenarioError("journey_cancelled")
            latest = self.books[plan.session_id].latest
            if not self._journey_basis_current(session, latest, plan):
                raise ScenarioError("stale_state")
            if edit_id is not None or session.journey_edit is not None:
                edit = session.journey_edit
                if (not edit or edit_id != edit.request_id or not session.journey
                        or not fulfills(edit, plan, session.journey, resolved)):
                    raise ScenarioError("journey_edit_conflict")
            if plan.energy:
                for field, value in (("capacity_kwh", plan.energy.capacity_kwh),
                                     ("initial_soc_pct", plan.energy.initial_soc_pct),
                                     ("consumption_kwh_per_100km", plan.energy.consumption_kwh_per_100km)):
                    observed = "soc_pct" if field == "initial_soc_pct" else field
                    if value is not None and getattr(latest.telemetry, observed) != value:
                        raise ScenarioError("energy_basis_mismatch")
            if session.journey != plan or session.restored_journey or edit_id is not None:
                draft = replace(session, journey=plan, restored_journey=False)
                self.persist_draft(plan.session_id, draft)
                session.journey = plan
                session.restored_journey = False
                session.journey_edit = None
                session.journey_stale = False
                session.changed("journey")
        await self._refresh_derived_facts(plan.session_id)

    async def cancel_journey(self, command, token: str):
        """Cancel the current journey and suppress all pre-cancel late results.

        Same request_id is idempotent; the bounded tombstone plus the monotonic
        session epoch keeps late plans blocked after old tombstones are evicted.
        """
        self.authorize(command.session_id, token)
        self.authorize_actor(command.session_id, "driver")
        session = self.runtime.sessions.get(command.session_id)
        if session is None:
            raise ScenarioError("access_denied", 403)
        digest = sha256(command.model_dump_json().encode()).digest()
        async with session.lock:
            previous = session.cancel_receipts.get(command.request_id)
            if previous is not None:
                if previous[0] != digest:
                    raise ScenarioError("id_conflict")
                return previous[1]
            if session.journey is None or session.journey.plan_id != command.plan_id:
                raise ScenarioError("journey_stale")
            session.journey = None
            session.restored_journey = False
            session.journey_stale = False
            session.journey_edit = None
            session.journey_epoch += 1
            session.cancelled_journeys.append(command.plan_id)
            session.changed("journey")
            snapshot = self._cockpit(command.session_id, session, self.books[command.session_id])
            session.cancel_receipts[command.request_id] = (digest, snapshot)
            if len(session.cancel_receipts) > 16:
                del session.cancel_receipts[next(iter(session.cancel_receipts))]
            return snapshot

    def stage_journey_edit(self, session, edit):
        if edit == session.journey_edit:
            return
        if session.journey_edit and session.journey_edit.request_id == edit.request_id:
            raise ScenarioError("id_conflict")
        if session.cursor != edit.expected_cursor or not session.journey or session.journey.plan_id != edit.plan_id:
            raise ScenarioError("journey_edit_conflict")
        self.authorize_actor(edit.session_id, "driver")
        session.journey_edit = edit

    async def change_journey(self, edit, token):
        self.authorize(edit.session_id, token)
        session = self.runtime.sessions[edit.session_id]
        async with session.lock:
            previous = session.journey_edit
            self.stage_journey_edit(session, edit)
            if previous != edit:
                session.changed("journey")
            return self._cockpit(edit.session_id, session, self.books[edit.session_id])

    async def updates(self, sid: UUID, token: str, after: int | None) -> SnapshotUpdate:
        self.authorize(sid, token)
        session = self.runtime.sessions[sid]
        async with session.lock:
            book = self._expire(sid, session, self.authorize(sid, token))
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
        self.runtime.sessions[sid].last_activity = monotonic()
        return book

    async def preferences(self, sid, token, speaker, command: PreferenceCommand | None = None):
        self.authorize(sid, token)
        session = self.runtime.sessions[sid]
        self.authorize_actor(sid, speaker)
        async with session.lock:
            if command:
                values = session.preferences.copy()
                if command.operation == "save":
                    values[speaker] = command.values
                else:
                    values.pop(speaker, None)
                self.persist_draft(sid, replace(session, preferences=values), preference=True)
                session.preferences = values
            return session.preferences.get(speaker, Preferences())

    def authorize_actor(self, sid, speaker):
        if (binding := self.profiles.get(sid)) and binding.archive.speaker != speaker:
            raise ScenarioError("actor_denied", 403)

    @staticmethod
    def _recovery_failure(exc):
        status = {"profile_denied": 403, "archive_conflict": 409, "archive_limit": 413,
                  "archive_invalid": 422, "archive_incompatible": 422}.get(str(exc), 503)
        return ScenarioError(str(exc) if isinstance(exc, RecoveryError) else "archive_io_error", status)

    async def enroll(self, sid, speaker, token):
        book = self.authorize(sid, token)
        session = self.runtime.sessions[sid]
        async with session.lock:
            if sid in self.profiles:
                raise ScenarioError("profile_already_bound")
            if session.revision or session.preferences or session.journey or book.tasks or (
                    book.latest and not book.seeded):
                raise ScenarioError("fresh_session_required")
            now = self.clock()
            # Enrollment authorizes future snapshots; prior private content is excluded.
            archive = Archive(source_session=sid, mode=self.runtime.settings.mode, speaker=speaker, saved_at=now)
            try:
                binding = self.recovery.create(archive)
            except (OSError, RecoveryError) as exc:
                raise self._recovery_failure(exc) from exc
            self.profiles[sid] = binding
            return ProfileCapability(recovery_key=binding.key, speaker=speaker)

    def restore(self, key):
        if any(binding.key == key for binding in self.profiles.values()):
            raise ScenarioError("profile_already_bound")
        try:
            binding = self.recovery.load(key)
            archive = binding.archive
            now = self.clock()
            if archive.mode != self.runtime.settings.mode or not now - PROFILE_AGE <= archive.saved_at <= now:
                raise RecoveryError("profile_denied")
            token, sid, session, book, policies = self._create_session(seed_telemetry=False)
            try:
                claimed = self.recovery.save(key, binding.revision, archive)
            except (OSError, RecoveryError):
                self.books.pop(sid)
                self.runtime.sessions.pop(sid)
                raise
        except (OSError, RecoveryError) as exc:
            raise self._recovery_failure(exc) from exc
        self.profiles[sid] = claimed
        self._restore_history(sid, session, book, archive, now)
        return CockpitAccess(token=token, snapshot=self._cockpit(sid, session, book), policies=policies)

    def _restore_history(self, sid, session, book, archive, now):
        if (archive.preferences is not None and archive.preference_saved_at is not None
                and now - PROFILE_AGE <= archive.preference_saved_at <= now):
            session.preferences[archive.speaker] = archive.preferences
        if archive.speaker != "driver":
            return
        book.notifications.extend(archive.notifications)
        if archive.journeys:
            session.journey = archive.journeys[-1].model_copy(update={"session_id": sid})
            session.journey_stale = True
            session.restored_journey = True
        for previous in archive.tasks:
            if previous.rule.owner != archive.speaker:
                continue
            finished = previous.state in TERMINAL
            state = previous.state if finished else "paused"
            requirements = () if finished else ("resume",)
            if not finished and self.needs_confirmation(previous.rule.action):
                requirements += ("fresh_facts", "confirm_write")
            book.tasks[previous.task_id] = TaskRecord(
                task_id=previous.task_id, rule=previous.rule.model_copy(update={"session_id": sid, "enabled": False}),
                state=state, version=previous.version + 1, updated_at=now,
                recovery=TaskRecovery(source_session=previous.rule.session_id, previous_state=previous.state,
                                      recovered_at=now, requirements=requirements),
                reason="safely_restored",
            )

    async def revoke_profile(self, sid, token):
        self.authorize(sid, token)
        session = self.runtime.sessions[sid]
        async with session.lock:
            binding = self.profiles.get(sid)
            if binding is None:
                raise ScenarioError("profile_missing", 404)
            if any(active_sid == sid for active_sid, _ in self.runtime.active_turns):
                raise ScenarioError("session_busy")
            clean = Archive(source_session=sid, mode=binding.archive.mode, speaker=binding.archive.speaker,
                            saved_at=self.clock())
            try:
                self.recovery.save(binding.key, binding.revision, clean, revoked=True)
            except (OSError, RecoveryError) as exc:
                raise self._recovery_failure(exc) from exc
            self.close(sid)

    def history(self, sid, token):
        self.authorize(sid, token)
        binding = self.profiles.get(sid)
        if not binding:
            raise ScenarioError("profile_missing", 404)
        return ProfileHistory(archive=binding.archive)

    def persist_draft(self, sid, session, *, book=None, summary=None, preference=False, business_fact=None, trace=None):
        binding = self.profiles.get(sid)
        if binding is None:
            return
        old = binding.archive
        now = self.clock()
        updates = {"saved_at": now}
        if summary:
            updates["summaries"] = (*old.summaries, ConversationSummary(
                observed_at=now, speaker=old.speaker, query=self.runtime.redactor.text(summary.query)[:220],
                reply=self.runtime.redactor.text(summary.reply)[:140]))[-24:]
        if preference:
            updates["preferences"] = session.preferences.get(old.speaker)
            updates["preference_saved_at"] = now if updates["preferences"] is not None else None
        if old.speaker == "driver":
            if business_fact is not None:
                updates["business_facts"] = (*old.business_facts, business_fact)[-16:]
            if book is not None:
                updates["notifications"] = tuple(book.notifications)
                updates["tasks"] = tuple(ArchivedTask(
                    task_id=t.task_id, rule=t.rule, state=t.state, version=t.version, updated_at=t.updated_at)
                    for t in book.tasks.values())
                if book.latest and not book.seeded and (
                        not old.observations or book.latest != old.observations[-1]):
                    updates["observations"] = (*old.observations, book.latest)[-8:]
                trace = book.traces[-1] if book.traces else None
            if session.journey and not session.restored_journey and (
                    not old.journeys or session.journey != old.journeys[-1]):
                updates["journeys"] = (*old.journeys, session.journey)[-4:]
        if trace and all(trace.trace_id != previous.trace_id for previous in old.traces):
            evidence = ExecutionTrace.model_validate(self.runtime.redactor.data(trace.model_dump(mode="json")))
            updates["traces"] = (*old.traces, evidence)[-32:]
        archive = old.model_copy(update=updates)
        try:
            new = self.recovery.save(binding.key, binding.revision, archive)
        except (OSError, RecoveryError) as exc:
            raise self._recovery_failure(exc) from exc
        self.profiles[sid] = new

    def preview(self, sid, token, query, speaker):
        self.authorize(sid, token)
        self.authorize_actor(sid, speaker)
        rule = preview_rule(query, sid, speaker, self.clock())
        if rule is None:
            raise ScenarioError("rule_preview_unsupported", 422)
        self.validate_action(rule.action)
        return rule

    async def dispatch(self, sid: UUID, token: str,
                       message: ScenarioRule | ScenarioEvent | TaskCommand | RuleChange | None = None):
        self.authorize(sid, token)
        if isinstance(message, (ScenarioRule, TaskCommand, RuleChange)):
            self.authorize_actor(sid, "driver")
        if isinstance(message, ScenarioEvent) and self.runtime.settings.mode != Mode.DEV:
            raise ScenarioError("simulation_disabled", 403)
        result = await self._dispatch(sid, message, trusted=False)
        if isinstance(message, ScenarioEvent):
            await self._refresh_derived_facts(sid)
        return result

    async def observe(self, event: ScenarioEvent):
        """Internal source boundary. HTTP clients cannot claim a trusted observation."""
        if self.runtime.settings.mode != Mode.LIVE or event.telemetry.source != "real":
            raise ScenarioError("source_denied", 403)
        if event.session_id not in self.books:
            raise ScenarioError("access_denied", 403)
        result = await self._dispatch(event.session_id, event, trusted=True)
        await self._refresh_derived_facts(event.session_id)
        return result

    async def _dispatch(self, sid, message, *, trusted):
        started = perf_counter()
        session = self.runtime.sessions[sid]
        async with session.lock:
            original = self.books.get(sid)
            if original is None:
                raise ScenarioError("access_denied", 403)
            book = replace(original, tasks=original.tasks.copy(), traces=original.traces.copy(),
                           notifications=original.notifications.copy())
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
                    self.validate_action(message.action)
                    task = self.register(book, message, now)
                    task_id, code = task.task_id, task.state
                elif isinstance(message, ScenarioEvent):
                    await self.ingest(book, draft, message, now, trace_id, calls, trusted=trusted)
                    code = "evaluated"
                elif isinstance(message, RuleChange):
                    task_id = message.task_id
                    if message.replacement:
                        self.validate_action(message.replacement.action)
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

    def reap_idle(self, now):
        active = {sid for sid, _ in self.runtime.active_turns}
        for sid, session in tuple(self.runtime.sessions.items()):
            if sid not in active and not session.lock.locked() and now - session.last_activity >= SESSION_IDLE_S:
                self.close(sid)

    def close(self, sid):
        self.books.pop(sid, None)
        self.profiles.pop(sid, None)
        self.simulators.pop(sid, None)
        # A queued caller must never execute against a retired session.
        self.runtime.sessions.pop(sid, None)

    async def close_session(self, sid, token):
        self.authorize(sid, token)
        session = self.runtime.sessions[sid]
        async with session.lock:
            if self.runtime.sessions.get(sid) is not session:
                raise ScenarioError("access_denied", 403)
            if any(active_sid == sid for active_sid, _ in self.runtime.active_turns):
                raise ScenarioError("session_busy")
            self.close(sid)

    async def run_clock(self):
        while True:
            await asyncio.sleep(1)
            self.reap_idle(monotonic())
            ids = tuple(self.books)
            for index in range(0, len(ids), 8):
                await asyncio.gather(*(self._safe_tick(sid) for sid in ids[index:index + 8]))

    async def _safe_tick(self, sid):
        try:
            async with asyncio.timeout(min(self.runtime.settings.turn_timeout_s, 5)):
                await self.tick(sid)
        except (OSError, ScenarioError, TimeoutError) as exc:
            LOG.warning("Scenario tick deferred for %s (%s)", sid, type(exc).__name__)
        except Exception:
            LOG.exception("Unexpected scenario timer failure for %s", sid)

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
            book = replace(original, tasks=original.tasks.copy(), traces=original.traces.copy(),
                           notifications=original.notifications.copy())
            now = self.clock()
            book.expire(draft, now)
            trace_id = uuid4()
            calls = []
            event = book.latest if book.latest and book.latest.vehicle_revision == session.vehicle.revision else None
            await self.evaluate_tasks(book, draft, event, now, trace_id, calls, timed_only=True)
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
        if task.recovery and task.state == "paused" and rule.enabled:
            raise ScenarioError("recovery_resume_required")
        if task.state not in {"pending", "active", "paused"}:
            raise ScenarioError("invalid_transition")
        if not now < rule.expires_at <= now + timedelta(days=7):
            raise ScenarioError("invalid_deadline")
        # Editing invalidates a pending confirmation even if the new action happens to match.
        old_notice = task.notification if task.notification and task.notification.suppress_until else None
        book.tasks[task.task_id] = TaskRecord(
            task_id=task.task_id, rule=rule, state="active" if rule.enabled else "paused",
            version=task.version + 1, updated_at=now, notification=old_notice, reason="rule_replaced", recovery=task.recovery,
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
        self.persist_draft(sid, draft, book=book)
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
        if book.latest and book.seeded and event.sequence == book.latest.sequence:
            # Replace the deterministic initial observation with the first real
            # client/provider observation without creating an out-of-order error.
            # The seed is a server-side placeholder, not client evidence; the
            # normal freshness check below still validates the replacement.
            book.seeded = False
        elif book.latest and (event.sequence <= book.latest.sequence
                              or data.observed_at < book.latest.telemetry.observed_at):
            raise ScenarioError("out_of_order")
        book.seeded = False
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
                if not plan or session.restored_journey or not self._journey_basis_current(session, event, plan):
                    return "journey_unknown"
                return None if plan.plan_id == predicate.plan_id and plan.selected_id else "condition_false"
            if isinstance(predicate, BusinessCondition):
                fact = session.business_facts.get(predicate.domain)
                if (not fact or not fresh_telemetry(event, now) or fact.telemetry_sequence != event.sequence
                        or fact.vehicle_revision != session.vehicle.revision
                        or not fact.provenance.observed_at <= now < fact.provenance.valid_until
                        or (fact.journey_id and (not session.journey or session.restored_journey
                                                 or fact.journey_id != session.journey.plan_id))):
                    return "fact_unknown"
                return None if fact.state == predicate.equals else "condition_false"
            if isinstance(predicate, SpeechHealthCondition):
                health = getattr(self.runtime.services, predicate.channel)
                if not health.observed_at or not health.observed_at <= now < health.observed_at + FRESH:
                    return "service_unknown"
                return None if health.state == predicate.equals else "condition_false"
            if isinstance(predicate, (TaskCompletedCondition, TaskFailedCondition)):
                task = book.tasks.get(predicate.task_id)
                if not task:
                    return "task_unknown"
                state = "completed" if isinstance(predicate, TaskCompletedCondition) else "failed"
                return None if task.state == state else "condition_false"
            if isinstance(predicate, (EnergyReserveCondition, RouteReachabilityCondition)):
                plan = session.journey
                if not plan or session.restored_journey or not self._journey_basis_current(session, event, plan):
                    return "journey_unknown"
                if isinstance(predicate, RouteReachabilityCondition):
                    if plan.plan_id != predicate.plan_id:
                        return "condition_false"
                    selected = next((x for x in plan.candidates if x.route.id == plan.selected_id), None)
                    if predicate.equals == "infeasible":
                        matched = bool(plan.candidates) and all(x.status == "infeasible" for x in plan.candidates)
                    elif selected is None:
                        return "journey_unknown"
                    else:
                        matched = predicate.equals == "verified" or any(
                            stop.charge is not None and stop.charge.added_energy_kwh is not None
                            for stop in selected.via)
                    return None if matched else "condition_false"
                energy = plan.energy
                if (not energy or energy.initial_soc_pct is None or not energy.provenance.valid_until
                        or not energy.provenance.observed_at
                        or not energy.provenance.observed_at <= now < energy.provenance.valid_until
                        or energy.provenance.degraded or energy.provenance.unknowns):
                    return "energy_unknown"
                margin = energy.initial_soc_pct - energy.reserve_pct
                return None if margin < predicate.threshold_pct else "condition_false"
            return "unsupported_condition"

        return evaluate(rule, event, now, matches, parked=self.needs_confirmation(rule.action))

    def needs_confirmation(self, action):
        return isinstance(action, (SetTemperature, AdjustTemperature)) or (
            isinstance(action, ScenarioSteps) and any(self.runtime.executor.is_write(step.tool) for step in action.steps))

    def validate_action(self, action):
        if isinstance(action, FollowOnTask):
            if not self.clock() < action.expires_at <= self.clock() + timedelta(days=7):
                raise ScenarioError("invalid_deadline")
            self.validate_action(action.action)
            return
        if not isinstance(action, ScenarioSteps):
            return
        for step in action.steps:
            tool = self.runtime.registry.get(step.tool)
            if not tool:
                raise ScenarioError("tool_unavailable", 422)
            policy = tool.policy
            if policy.fields:
                allowed = policy.scenario == "confirm_parked" and (
                    not tool.write_access or "driver" in tool.write_access.speakers)
            else:
                allowed = tool.scenario_read or step.tool == "vehicle_status"
            if not allowed:
                raise ScenarioError("scenario_tool_denied", 403)
            try:
                tool.parameters.model_validate(step.arguments)
            except ValidationError as exc:
                raise ScenarioError("invalid_arguments", 422) from exc

    async def mark_read(self, sid, token, notification_id, operation):
        self.authorize(sid, token)
        self.authorize_actor(sid, "driver")
        session = self.runtime.sessions[sid]
        async with session.lock:
            book = self.books[sid]
            for index, notice in enumerate(book.notifications):
                if notice.notification_id == notification_id:
                    now = self.clock()
                    changes = {}
                    if notice.read_at is None:
                        changes["read_at"] = now
                    if operation == "dismiss" and notice.dismissed_at is None:
                        changes.update(dismissed_at=now, suppress_until=notice.expires_at)
                    if changes:
                        staged = replace(book, notifications=book.notifications.copy())
                        staged.notifications[index] = notice.model_copy(update=changes)
                        self.persist_draft(sid, session, book=staged)
                        self.books[sid] = staged
                        session.changed("scenario")
                        return staged.notifications[index]
                    return notice
        raise ScenarioError("notification_missing", 404)

    async def run_scenario_steps(self, action, session, trace_id, *, grant=False, budget=None):
        self.validate_action(action)
        plan = Plan(steps=action.steps)
        deadline = asyncio.get_running_loop().time() + min(3, self.runtime.settings.turn_timeout_s)
        if budget is not None:
            deadline = min(deadline, budget)
        return await self.runtime.executor.execute(plan, session, trace_id, "driver", None,
                                                   grant=plan if grant else Plan(), deadline=deadline)

    async def evaluate_tasks(self, book, session, event, now, trace_id, calls, *, timed_only=False):
        readings = []
        loop = asyncio.get_running_loop()
        deadline = loop.time() + min(3, self.runtime.settings.turn_timeout_s)
        for key, task in tuple(book.tasks.items()):
            if loop.time() >= deadline:
                break
            if task.state != "active":
                continue
            rule = task.rule
            if timed_only and not any(not isinstance(p, (MotionCondition, EnergyCondition)) for p in rule.all_of):
                continue
            if timed_only and event is None and (self.needs_confirmation(rule.action) or any(
                    isinstance(p, (MotionCondition, EnergyCondition)) for p in rule.all_of)):
                continue
            try:
                await self.evaluate_task(book, session, event, now, trace_id, calls, readings, deadline, task, timed_only)
            except Exception:
                LOG.exception("Scenario task evaluation failed for %s", key)
                book.tasks[key] = transition(transition(task, "triggered", now), "failed", now, reason="scheduler_error")

    async def evaluate_task(self, book, session, event, now, trace_id, calls, readings, deadline, task, timed_only):
        rule, key = task.rule, task.task_id
        data = event.telemetry if event else None
        reason = self.assess(rule, event, now, session, book)
        if task.notification and task.notification.suppress_until and now < task.notification.suppress_until:
            reason = "cooldown"
        if reason:
            if task.latched and reason in {"condition_false", "outside_window"}:
                task = task.model_copy(update={"latched": False})
            if timed_only and book.tasks[key].latched == task.latched and task.reason == reason:
                return
            book.tasks[key] = task.model_copy(update={"reason": reason, "version": task.version + 1,
                                                      "updated_at": now})
            return
        if task.latched:
            return
        task = transition(task, "triggered", now)
        action = rule.action
        if not self.needs_confirmation(action):
            running = transition(task, "running", now)
            if isinstance(action, ReminderAction):
                expires = min(rule.expires_at, now + timedelta(seconds=rule.cooldown_s))
                text = self.runtime.redactor.text(action.text)
                priority = (action.priority if data and data.motion == "parked"
                            and fresh_telemetry(event, now) and not getattr(book, "seeded", False)
                            else "low")
                recent = next((notice for notice in reversed(book.notifications)
                               if notice.text == text and now < notice.expires_at), None)
                if not recent:
                    book.notifications.append(Notification(
                        notification_id=uuid4(), task_id=key, priority=priority, text=text,
                        expires_at=expires, created_at=now, evidence_event_id=event.event_id if event else None))
                code = "notification_coalesced" if recent else "notified"
                if action.repeat:
                    book.tasks[key] = task.model_copy(update={
                        "state": "active", "latched": True, "version": task.version + 1,
                        "reason": code, "updated_at": now,
                    })
                else:
                    book.tasks[key] = transition(running, "completed", now, reason=code)
            elif isinstance(action, FollowOnTask):
                try:
                    self.validate_action(action)
                    child_rule = ScenarioRule(rule_id=uuid4(), session_id=rule.session_id, owner=rule.owner,
                                              all_of=action.all_of, action=action.action,
                                              expires_at=action.expires_at, enabled=False)
                    self.register(book, child_rule, now)
                except (ScenarioError, ValidationError):
                    book.tasks[key] = transition(running, "failed", now, reason="follow_on_invalid")
                else:
                    book.tasks[key] = transition(running, "completed", now, reason="follow_on_paused")
            else:
                try:
                    outcomes = await self.run_scenario_steps(action, session, trace_id, budget=deadline)
                except ScenarioError as exc:
                    book.tasks[key] = transition(running, "failed", self.clock(), reason=exc.code)
                else:
                    calls.extend(outcomes)
                    ok = all(outcome.status == "succeeded" for outcome in outcomes)
                    book.tasks[key] = transition(running, "completed" if ok else "failed", self.clock(),
                                                 reason=None if ok else "step_failed")
            return
        if isinstance(action, AdjustTemperature):
            if not readings:
                plan = Plan(steps=(Step(id="read", tool="vehicle_status", arguments={}),))
                readings.extend(await self.runtime.executor.execute(plan, session, trace_id, "driver", None,
                                                                    grant=Plan(), deadline=deadline))
                calls.extend(readings)
            result = readings[0].result
            if (not result or result.degraded or result.source != "simulator"
                    or result.temperature_c != session.vehicle.temperature_c):
                book.tasks[key] = transition(task, "failed", now, reason="reading_unavailable")
                return
            value = result.temperature_c + action.delta_c
            if not 16 <= value <= 30:
                book.tasks[key] = transition(task, "failed", now, reason="temperature_out_of_bounds")
                return
            action = SetTemperature(kind="set_temperature", value_c=value)
        deadlines = [c.end for c in rule.all_of if isinstance(c, TimeCondition)]
        if data and data.provenance and data.provenance.valid_until:
            deadlines.append(data.provenance.valid_until)
        expiry = min(rule.expires_at, data.observed_at + FRESH, now + timedelta(seconds=30), *deadlines)
        confirmation = ActionConfirmation(
            confirmation_id=uuid4(), session_id=event.session_id, event_id=event.event_id,
            task_id=key, owner=rule.owner, action=action, sequence=event.sequence,
            vehicle_revision=session.vehicle.revision, expires_at=expiry,
        )
        description = (f"是否将模拟主驾温度设为 {action.value_c}°C？" if isinstance(action, SetTemperature)
                       else "驻车动作待确认，请核对工具、参数和执行顺序。")
        notice = Notification(notification_id=uuid4(), task_id=key, priority="normal",
                              text=description, expires_at=expiry)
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
            if decision == "resume" and task.recovery and self.needs_confirmation(task.rule.action) and (
                    not fresh_telemetry(book.latest, now) or book.latest.vehicle_revision != session.vehicle.revision):
                raise ScenarioError("fresh_facts_required")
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
                if c.owner != "driver" or not task.rule.enabled or not book.latest:
                    raise ScenarioError("permission_denied", 403)
                if reason := self.assess(task.rule, book.latest, now, session, book):
                    raise ScenarioError(reason)
                running = transition(task, "running", now)
                working = session.draft()
                if isinstance(c.action, ScenarioSteps):
                    outcomes = await self.run_scenario_steps(c.action, working, trace_id, grant=True)
                else:
                    tool = self.runtime.registry.get("temperature_set")
                    if tool is None:
                        raise ScenarioError("tool_unavailable", 503)
                    if tool.policy.scenario != "confirm_parked":
                        raise ScenarioError("permission_denied", 403)
                    plan = Plan(steps=(Step(id="apply", tool=tool.name, arguments={"value": c.action.value_c}),))
                    outcomes = await self.runtime.executor.execute(plan, working, trace_id, c.owner, None, grant=plan)
                finished = self.clock()
                invalid = finished >= c.expires_at or self.assess(task.rule, book.latest, finished, session, book)
                ok = not invalid and all(outcome.status == "succeeded" for outcome in outcomes)
                if ok:
                    session.commit(working)
                else:
                    outcomes = tuple(outcome.model_copy(update={
                        "status": "failed", "code": "deadline" if invalid else "rolled_back", "result": None,
                    }) if self.runtime.executor.is_write(outcome.tool) and (
                        invalid or outcome.status == "succeeded") else outcome for outcome in outcomes)
                calls.extend(outcomes)
                code = next((outcome.code for outcome in outcomes if outcome.status != "succeeded"), None)
                new = transition(running, "completed" if ok else "failed", finished,
                                 reason=None if ok else (code or "step_failed"))
        book.tasks[task.task_id] = new
        return new.state
