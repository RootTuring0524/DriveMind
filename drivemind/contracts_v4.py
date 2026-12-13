"""F1 additive public contracts. V3 Vehicle and business items remain canonical."""
from datetime import UTC, timedelta
from math import isclose
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import AwareDatetime, Field, StrictBool, model_validator

from .contracts import ControlField, Identifier, Location, Operation, Outcome, PlaceItem, Plan, Provenance, Step, ResultView, RouteItem, TurnConfirmation, Usage, Vehicle, Wire

Revision = Annotated[int, Field(strict=True, ge=0, le=9007199254740991)]
Percent = Annotated[float, Field(strict=True, ge=0, le=100)]
Energy = Annotated[float, Field(strict=True, ge=0, le=10000)]
Actor = Literal["driver", "passenger"]
Motion = Literal["parked", "driving"]


class Position(Wire):
    point: Location
    source: Literal["simulator", "manual", "browser"]
    observed_at: AwareDatetime
    accuracy_m: Annotated[float, Field(strict=True, ge=0, allow_inf_nan=False)] | None = None


class VehicleTelemetry(Wire):
    observed_at: AwareDatetime
    source: Literal["simulator", "real", "mock", "cache"]
    soc_pct: Percent | None = None
    capacity_kwh: Annotated[Energy, Field(gt=0)] | None = None
    consumption_kwh_per_100km: Annotated[Energy, Field(gt=0)] | None = None
    motion: Motion | None = None
    speed_kmh: Annotated[float, Field(strict=True, ge=0, le=500)] | None = None
    position: Position | None = None
    provenance: Provenance | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def consistent(self):
        if self.motion == "parked" and self.speed_kmh not in (None, 0):
            raise ValueError("Parked telemetry cannot report motion")
        if self.position and self.position.observed_at > self.observed_at:
            raise ValueError("Position postdates telemetry")
        legacy = {"real": "real", "mock": "simulated", "simulator": "simulated", "cache": "cached"}
        if self.provenance:
            if (self.provenance.kind != legacy[self.source]
                    or self.provenance.observed_at != self.observed_at):
                raise ValueError("Telemetry provenance contradicts source or timestamp")
            if any(getattr(self, name, None) is not None for name in self.provenance.unknowns):
                raise ValueError("An unknown observation cannot have a value")
        return self


class ScenarioEvent(Wire):
    event_id: UUID
    session_id: UUID
    kind: Literal["telemetry"]
    vehicle_revision: Revision
    sequence: Annotated[int, Field(strict=True, ge=1, le=9007199254740991)]
    telemetry: VehicleTelemetry


class EnergyCondition(Wire):
    kind: Literal["soc_below"]
    threshold_pct: Percent


class MotionCondition(Wire):
    kind: Literal["motion"]
    equals: Motion


class TimeCondition(Wire):
    kind: Literal["time_window"]
    start: AwareDatetime
    end: AwareDatetime

    @model_validator(mode="after")
    def ordered(self):
        if self.start >= self.end:
            raise ValueError("Empty window")
        return self


class WeatherObservedCondition(Wire):
    kind: Literal["weather_observed"]
    city: str = Field(min_length=1, max_length=30)
    equals: Literal["rain", "clear", "cloudy", "snow"]


class JourneyCondition(Wire):
    kind: Literal["journey_ready"]
    plan_id: UUID


class TaskCompletedCondition(Wire):
    kind: Literal["task_completed"]
    task_id: UUID


class TaskFailedCondition(Wire):
    kind: Literal["task_failed"]
    task_id: UUID


class EnergyReserveCondition(Wire):
    kind: Literal["energy_reserve_below"]
    threshold_pct: Percent


class RouteReachabilityCondition(Wire):
    kind: Literal["route_reachability"]
    plan_id: UUID
    equals: Literal["verified", "infeasible", "charging_required"]


class BusinessFact(Wire):
    session_id: UUID
    fact_id: UUID
    sequence: Annotated[Revision, Field(gt=0)]
    kind: Literal["navigation", "parking", "energy"]
    state: Literal["near_destination", "arrived", "active", "available", "unavailable", "charge_required", "sufficient"]
    provenance: Provenance
    vehicle_revision: Revision
    telemetry_sequence: Revision
    journey_id: UUID | None = None

    @model_validator(mode="after")
    def evidence(self):
        states = {"navigation": {"active", "near_destination", "arrived"},
                  "parking": {"available", "unavailable"}, "energy": {"charge_required", "sufficient"}}
        p = self.provenance
        if (self.state not in states[self.kind] or p.kind not in {"real", "simulated", "estimated"}
                or p.provider is None or p.observed_at is None or p.valid_until is None
                or p.degraded or p.unknowns):
            raise ValueError("A business fact requires fresh, sourced evidence for its domain")
        if self.kind == "navigation" and self.journey_id is None:
            raise ValueError("Navigation evidence needs a journey")
        return self


class BusinessCondition(Wire):
    kind: Literal["business_fact"]
    domain: Literal["navigation", "parking", "energy"]
    equals: Literal["near_destination", "arrived", "active", "available", "unavailable", "charge_required", "sufficient"]


class SpeechHealthCondition(Wire):
    kind: Literal["speech_health"]
    channel: Literal["speech_input", "speech_output"]
    equals: Literal["ready", "degraded", "unavailable"]


Predicate = Annotated[
    EnergyCondition | MotionCondition | TimeCondition | WeatherObservedCondition |
    JourneyCondition | TaskCompletedCondition | TaskFailedCondition | EnergyReserveCondition |
    RouteReachabilityCondition | SpeechHealthCondition | BusinessCondition,
    Field(discriminator="kind"),
]


class SetTemperature(Wire):
    kind: Literal["set_temperature"]
    value_c: Annotated[int, Field(strict=True, ge=16, le=30)]


class AdjustTemperature(Wire):
    kind: Literal["adjust_temperature"]
    delta_c: Annotated[int, Field(strict=True, ge=-14, le=14)]

    @model_validator(mode="after")
    def nonzero(self):
        if not self.delta_c:
            raise ValueError("Zero adjustment")
        return self


class ReminderAction(Wire):
    kind: Literal["remind"]
    text: str = Field(min_length=1, max_length=120)
    priority: Literal["low", "normal"] = "normal"
    repeat: bool = Field(default=False, strict=True, exclude_if=lambda value: not value)


class ScenarioSteps(Wire):
    kind: Literal["steps"]
    steps: tuple[Step, ...] = Field(min_length=1, max_length=4)

    @model_validator(mode="after")
    def ordered(self):
        Plan(steps=self.steps)
        return self


class FollowOnTask(Wire):
    kind: Literal["follow_on"]
    all_of: tuple[Predicate, ...] = Field(min_length=1, max_length=3)
    action: Annotated[SetTemperature | ReminderAction | ScenarioSteps, Field(discriminator="kind")]
    expires_at: AwareDatetime


ScenarioAction = Annotated[SetTemperature | AdjustTemperature | ReminderAction | ScenarioSteps | FollowOnTask,
                           Field(discriminator="kind")]


class ScenarioRule(Wire):
    rule_id: UUID
    session_id: UUID
    owner: Actor
    all_of: tuple[Predicate, ...] = Field(min_length=1, max_length=3)
    action: ScenarioAction
    enabled: StrictBool = True
    cooldown_s: int = Field(default=60, strict=True, ge=1, le=86400)
    expires_at: AwareDatetime
    authorization: Literal["confirm_each"] = "confirm_each"

    @model_validator(mode="after")
    def unique(self):
        if len({(c.kind, getattr(c, "domain", None)) for c in self.all_of}) != len(self.all_of):
            raise ValueError("Duplicate predicate")
        return self


class ActionPolicy(Wire):
    tool: Identifier
    risk: Literal["read", "simulated_write"]
    permission: Literal["read", "explicit_request"]
    scenario: Literal["deny", "confirm_parked"] = "deny"
    fields: tuple[ControlField, ...] = ()


class ActionConfirmation(Wire):
    confirmation_id: UUID
    session_id: UUID
    task_id: UUID
    owner: Actor
    event_id: UUID
    sequence: Revision
    vehicle_revision: Revision
    action: Annotated[SetTemperature | ScenarioSteps, Field(discriminator="kind")]
    expires_at: AwareDatetime


class Notification(Wire):
    notification_id: UUID
    task_id: UUID
    priority: Literal["low", "normal", "urgent"]
    text: str = Field(min_length=1, max_length=160)
    expires_at: AwareDatetime
    suppress_until: AwareDatetime | None = None
    created_at: AwareDatetime | None = Field(default=None, exclude_if=lambda value: value is None)
    read_at: AwareDatetime | None = Field(default=None, exclude_if=lambda value: value is None)
    dismissed_at: AwareDatetime | None = Field(default=None, exclude_if=lambda value: value is None)
    evidence_event_id: UUID | None = Field(default=None, exclude_if=lambda value: value is None)


TaskState = Literal["draft", "pending", "active", "triggered", "running", "completed",
                    "failed", "paused", "cancelled", "expired"]


class TaskRecovery(Wire):
    source_session: UUID
    previous_state: TaskState
    recovered_at: AwareDatetime
    requirements: tuple[Literal["resume", "fresh_facts", "confirm_write"], ...]


class TaskRecord(Wire):
    task_id: UUID
    rule: ScenarioRule
    state: TaskState
    version: Revision
    updated_at: AwareDatetime
    confirmation: ActionConfirmation | None = None
    notification: Notification | None = None
    reason: Identifier | None = None
    recovery: TaskRecovery | None = Field(default=None, exclude_if=lambda value: value is None)
    latched: bool = Field(default=False, exclude_if=lambda value: not value)

    @model_validator(mode="after")
    def bound(self):
        c = self.confirmation
        if (self.state == "pending") != (c is not None):
            raise ValueError("Only pending tasks hold confirmations")
        if c and (c.task_id != self.task_id or c.session_id != self.rule.session_id
                  or c.owner != self.rule.owner or c.expires_at > self.rule.expires_at):
            raise ValueError("Mismatched confirmation")
        if self.notification and self.notification.task_id != self.task_id:
            raise ValueError("Mismatched notification")
        return self


class TaskCommand(Wire):
    session_id: UUID
    task_id: UUID
    version: Revision
    request_id: UUID
    decision: Literal["confirm", "reject", "pause", "resume", "cancel"]
    confirmation_id: UUID | None = None

    @model_validator(mode="after")
    def decision_token(self):
        if (self.decision in ("confirm", "reject")) != (self.confirmation_id is not None):
            raise ValueError("Confirmation ID required only for confirm/reject")
        return self


class EnergyEstimate(Wire):
    vehicle_revision: Revision
    telemetry_sequence: Revision
    provenance: Provenance
    capacity_kwh: Annotated[Energy, Field(gt=0)] | None = None
    consumption_kwh_per_100km: Annotated[Energy, Field(gt=0)] | None = None
    initial_soc_pct: Percent | None = None
    reserve_pct: Percent
    usable_range_km: float | None = Field(default=None, ge=0, allow_inf_nan=False, strict=True)
    assumptions: tuple[Identifier, ...] = Field(default=(), max_length=16)

    @model_validator(mode="after")
    def justified(self):
        if self.provenance.kind not in {"estimated", "unavailable"}:
            raise ValueError("Energy estimate needs estimated or unavailable provenance")
        if self.usable_range_km is not None:
            if (self.provenance.kind != "estimated" or self.provenance.unknowns
                    or None in (self.capacity_kwh, self.consumption_kwh_per_100km, self.initial_soc_pct)
                    or not self.assumptions):
                raise ValueError("Range requires complete inputs and assumptions")
            maximum = self.capacity_kwh * max(0, self.initial_soc_pct - self.reserve_pct) / self.consumption_kwh_per_100km
            if self.usable_range_km > maximum + 1e-6:
                raise ValueError("Range exceeds available energy above reserve")
        return self


class UnknownRef(Wire):
    code: Identifier
    field: Identifier
    provider: Identifier | None = None
    stop_id: Identifier | None = None
    leg_id: Identifier | None = None


class ChargingCandidate(Wire):
    station_id: Identifier
    availability: Literal["available", "unavailable", "unknown"]
    provenance: Provenance
    available_ports: Revision | None = None
    power_kw: float | None = Field(default=None, gt=0, le=2000, strict=True)
    tariff_cny_per_kwh: float | None = Field(default=None, ge=0, allow_inf_nan=False, strict=True)
    connector: Identifier | None = None
    detour_m: Revision | None = None
    added_energy_kwh: Annotated[Energy, Field(gt=0)] | None = None
    charge_s: Annotated[Revision, Field(gt=0)] | None = None
    estimated_cost_cny: float | None = Field(default=None, ge=0, allow_inf_nan=False, strict=True)
    assumptions: tuple[Identifier, ...] = Field(default=(), max_length=16)

    @model_validator(mode="after")
    def consistent(self):
        if self.available_ports == 0 and self.availability == "available":
            raise ValueError("No ports available")
        if self.added_energy_kwh is not None and self.charge_s is not None and self.power_kw is not None:
            if self.added_energy_kwh > self.power_kw * self.charge_s / 3600 + 1e-6:
                raise ValueError("Charging energy exceeds the available power budget")
        if self.estimated_cost_cny is not None and (self.tariff_cny_per_kwh is None or self.added_energy_kwh is None):
            raise ValueError("Estimated cost requires tariff and energy")
        return self

    def usable_at(self, arrival, departure) -> bool:
        provenance = self.provenance
        return bool(
            self.availability == "available"
            and self.available_ports is not None and self.available_ports > 0
            and None not in (self.power_kw, self.tariff_cny_per_kwh, self.added_energy_kwh, self.charge_s)
            and self.connector and self.assumptions and not provenance.degraded and not provenance.unknowns
            and provenance.kind in {"real", "simulated"}
            and provenance.observed_at is not None and provenance.observed_at <= arrival
            and provenance.valid_until is not None and departure <= provenance.valid_until
        )


class JourneyLeg(Wire):
    leg_id: Identifier
    # Null endpoints are the plan origin/destination, or the associated stop instance.
    from_stop_id: Identifier | None = None
    to_stop_id: Identifier | None = None
    route: RouteItem
    depart_at: AwareDatetime | None = None
    arrive_at: AwareDatetime | None = None
    departure_soc_pct: Percent | None = None
    arrival_soc_pct: Percent | None = None
    estimated_kwh: Energy | None = None
    assumptions: tuple[Identifier, ...] = Field(default=(), max_length=16)


class JourneyStop(Wire):
    place_id: Identifier
    location: Position
    dwell_s: Revision
    charging: Literal["available", "unavailable", "unknown"] | None = None
    arrive_by: AwareDatetime | None = None
    charging_provenance: Provenance | None = None
    stop_id: Identifier | None = None
    required: StrictBool | None = None
    depart_by: AwareDatetime | None = None
    charge: ChargingCandidate | None = None

    @model_validator(mode="after")
    def charging_evidence(self):
        if self.arrive_by and self.depart_by and self.arrive_by > self.depart_by:
            raise ValueError("Stop arrival deadline follows departure deadline")
        if self.charge is not None and self.charging not in (None, self.charge.availability):
            raise ValueError("Conflicting charging availability")
        if self.charging in {"available", "unavailable"}:
            if (not self.charging_provenance or self.charging_provenance.kind not in {"real", "simulated"}
                    or self.charging_provenance.degraded or self.charging_provenance.unknowns
                    or self.charging_provenance.valid_until is None):
                raise ValueError("Charging status requires dated, usable evidence")
        return self


class JourneyCandidate(Wire):
    route: RouteItem
    via: tuple[JourneyStop, ...] = Field(max_length=12)
    estimated_kwh: Energy | None = None
    remaining_pct: Percent | None = None
    violations: tuple[Identifier, ...] = Field(max_length=16)
    unknowns: tuple[Identifier, ...] = Field(max_length=16)

    legs: tuple[JourneyLeg, ...] = Field(default=(), max_length=13)
    status: Literal["verified", "conditional", "unknown", "infeasible"] | None = None
    unknown_details: tuple[UnknownRef, ...] = Field(default=(), max_length=32)
    explanation: str | None = Field(default=None, max_length=2000)

    @property
    def feasible(self) -> bool:
        return (self.status in (None, "verified") and not (self.violations or self.unknowns or self.unknown_details)
                and self.remaining_pct is not None and self.estimated_kwh is not None
                and (not self.via or bool(self.legs)))


class JourneyPlan(Wire):
    plan_id: UUID
    session_id: UUID
    vehicle_revision: Revision
    telemetry_sequence: Revision
    depart_at: AwareDatetime
    arrive_by: AwareDatetime
    reserve_pct: Percent
    required_stops: tuple[Identifier, ...] = Field(max_length=12)
    candidates: tuple[JourneyCandidate, ...] = Field(max_length=8)
    selected_id: Identifier | None = None
    energy: EnergyEstimate | None = None
    # Monotonic session lifecycle generation.  Cancelling a journey advances the
    # session epoch so a late plan created before cancellation can never publish,
    # even after the bounded cancelled-id tombstone is evicted.  Optional for old
    # clients/plans; None is interpreted as generation 0 by the runtime.
    lifecycle_epoch: Revision | None = None

    stops: tuple[JourneyStop, ...] = Field(default=(), max_length=12)
    stop_order: Literal["fixed", "flexible"] = "fixed"
    earliest_depart_at: AwareDatetime | None = None
    latest_depart_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def check_selection(self):
        if self.energy and (self.energy.vehicle_revision, self.energy.telemetry_sequence, self.energy.reserve_pct) != (
            self.vehicle_revision, self.telemetry_sequence, self.reserve_pct
        ):
            raise ValueError("Energy estimate must match journey basis")
        routes = {c.route.id: c for c in self.candidates}
        if (self.depart_at >= self.arrive_by or len(routes) != len(self.candidates)
                or (self.earliest_depart_at and self.depart_at < self.earliest_depart_at)
                or (self.latest_depart_at and self.depart_at > self.latest_depart_at)):
            raise ValueError("Invalid journey window or duplicate route")
        declared = {s.stop_id: s for s in self.stops}
        required = set(self.required_stops)
        if len(required) != len(self.required_stops):
            raise ValueError("Required stops must be unique")
        if self.stops and (None in declared or len(declared) != len(self.stops)
                           or any(s.required is None for s in self.stops)
                           or required != {s.stop_id for s in self.stops if s.required}):
            raise ValueError("Declare unique stop instances and consistent required flags")
        for stop in self.stops:
            self._check_stop_window(stop)
        for candidate in self.candidates:
            for stop in candidate.via:
                self._check_stop_window(stop)
            if candidate.status == "verified" or self.selected_id == candidate.route.id:
                self._verify_candidate(candidate, declared)
        if self.selected_id is not None and self.selected_id not in routes:
            raise ValueError("Selected route does not exist")
        return self

    def _check_stop_window(self, stop: JourneyStop):
        if any(t is not None and t < self.depart_at for t in (stop.arrive_by, stop.depart_by)):
            raise ValueError("Stop deadline precedes journey departure")

    def _verify_candidate(self, candidate: JourneyCandidate, declared: dict):
        if not candidate.feasible or candidate.remaining_pct + 1e-6 < self.reserve_pct:
            raise ValueError("Unverified route or insufficient reserve")
        via = candidate.via
        identifiers = [stop.stop_id if declared else stop.place_id for stop in via]
        if len(set(identifiers)) != len(identifiers):
            raise ValueError("Duplicate stop instance")
        if declared and any(declared.get(stop.stop_id) != stop for stop in via):
            raise ValueError("Route stop must match its declaration")
        required = set(self.required_stops)
        visited = tuple(stop_id for stop_id in identifiers if stop_id in required)
        if set(visited) != required or (self.stop_order == "fixed" and visited != self.required_stops):
            raise ValueError("Required stop or order violated")
        if candidate.legs:
            self._verify_legs(candidate, identifiers)
        elif via or declared or candidate.status == "verified":
            raise ValueError("Segment evidence required for stops or verified status")
        elif candidate.route.duration_s > (self.arrive_by.astimezone(UTC) - self.depart_at.astimezone(UTC)).total_seconds():
            raise ValueError("Journey deadline violated")

    def _verify_legs(self, candidate: JourneyCandidate, identifiers: list):
        legs = candidate.legs
        waypoints = [None, *identifiers, None]
        if (len({leg.leg_id for leg in legs}) != len(legs)
                or [(leg.from_stop_id, leg.to_stop_id) for leg in legs] != list(zip(waypoints, waypoints[1:]))):
            raise ValueError("Segments must follow unique stop instances in route order")
        energy = self.energy
        if (energy is None or energy.capacity_kwh is None or energy.initial_soc_pct is None
                or energy.provenance.kind != "estimated" or energy.provenance.degraded or energy.provenance.unknowns):
            raise ValueError("Verified segments require an energy basis")

        clock = self.depart_at.astimezone(UTC)
        soc = energy.initial_soc_pct
        used = 0.0

        def advance(seconds: int):
            nonlocal clock
            if seconds > (self.arrive_by.astimezone(UTC) - clock).total_seconds():
                raise ValueError("Journey deadline violated")
            clock += timedelta(seconds=seconds)

        for index, leg in enumerate(legs):
            if None in (leg.departure_soc_pct, leg.arrival_soc_pct, leg.estimated_kwh) or not leg.assumptions:
                raise ValueError("Incomplete segment energy evidence")
            expected = soc - 100 * leg.estimated_kwh / energy.capacity_kwh
            if (not isclose(leg.departure_soc_pct, soc, abs_tol=1e-6)
                    or not isclose(leg.arrival_soc_pct, expected, abs_tol=1e-6)
                    or leg.arrival_soc_pct + 1e-6 < self.reserve_pct):
                raise ValueError("Segment is inconsistent or fails arrival reserve before charging")
            soc = leg.arrival_soc_pct
            used += leg.estimated_kwh
            if leg.route.provenance:
                provenance = leg.route.provenance
                if (provenance.degraded or provenance.unknowns
                        or (provenance.valid_until and clock >= provenance.valid_until)):
                    raise ValueError("Unusable segment route evidence")
            if leg.depart_at is not None and leg.depart_at != clock:
                raise ValueError("Segment departure does not match the schedule")
            advance(leg.route.duration_s)
            if leg.arrive_at is not None and leg.arrive_at != clock:
                raise ValueError("Segment arrival does not match the schedule")
            if index == len(candidate.via):
                continue
            stop = candidate.via[index]
            if stop.arrive_by is not None and clock > stop.arrive_by:
                raise ValueError("Stop arrival deadline violated")
            arrival = clock
            if stop.charge or stop.charging:
                charge = stop.charge
                if not charge or charge.charge_s is None:
                    raise ValueError("Missing charging evidence")
                advance(charge.charge_s)
                if not charge.usable_at(arrival, clock):
                    raise ValueError("Charging availability, tariff or power is unverified at stop")
                soc += 100 * charge.added_energy_kwh / energy.capacity_kwh
                if soc > 100 + 1e-6:
                    raise ValueError("Charging exceeds battery capacity")
            advance(stop.dwell_s)
            if stop.depart_by is not None and clock > stop.depart_by:
                raise ValueError("Stop departure deadline violated")
        if (clock > self.arrive_by
                or sum(leg.route.duration_s for leg in legs) != candidate.route.duration_s
                or sum(leg.route.distance_m for leg in legs) != candidate.route.distance_m
                or not isclose(used, candidate.estimated_kwh, abs_tol=1e-6)
                or not isclose(soc, candidate.remaining_pct, abs_tol=1e-6)):
            raise ValueError("Journey time, route totals or energy do not match verified segments")


class ProviderConfig(Wire):
    provider: Identifier
    protocol: Literal["deepseek", "openai_chat"]
    base_url: str = Field(pattern=r"^https://[a-zA-Z0-9.-]+(:[0-9]+)?(/[a-zA-Z0-9_-]+)*$", max_length=256)
    model_id: str = Field(pattern=r"^[a-zA-Z0-9._/-]{1,128}$")
    key_ref: str = Field(pattern=r"^(DEEPSEEK_API_KEY|DRIVEMIND_MODEL_[A-Z0-9_]+_KEY)$", max_length=96)
    json_object: StrictBool = True
    thinking: StrictBool | None = None
    timeout_s: float = Field(strict=True, gt=0, le=600)
    max_tokens: int = Field(default=750, strict=True, ge=1, le=8192)

    @model_validator(mode="after")
    def isolate(self):
        url = urlsplit(self.base_url)
        if not url.hostname or url.port == 0:
            raise ValueError("Invalid provider host")
        if self.protocol == "deepseek":
            if (self.provider, self.base_url, self.key_ref, self.json_object) != (
                "deepseek", "https://api.deepseek.com", "DEEPSEEK_API_KEY", True
            ):
                raise ValueError("DeepSeek configuration is pinned")
        elif (self.provider.lower() == "deepseek" or self.key_ref == "DEEPSEEK_API_KEY"
              or self.thinking is not None or url.hostname.rstrip(".") == "api.deepseek.com"):
            raise ValueError("Dedicated compatible-provider profile required")
        return self


class ExecutionTrace(Wire):
    trace_id: UUID
    session_id: UUID
    task_id: UUID | None = None
    event_id: UUID | None = None
    source: Literal["simulator", "user", "provider"]
    code: Identifier
    latency_ms: float = Field(ge=0, allow_inf_nan=False)
    outcomes: tuple[Outcome, ...]
    operations: tuple[Operation, ...]
    usage: Usage


class ScenarioSnapshot(Wire):
    session_id: UUID
    vehicle: Vehicle
    latest: ScenarioEvent | None
    tasks: tuple[TaskRecord, ...]
    traces: tuple[ExecutionTrace, ...]


class ScenarioAccess(Wire):
    token: str
    snapshot: ScenarioSnapshot
    policies: tuple[ActionPolicy, ...]


class TurnDecision(Wire):
    session_id: UUID
    confirmation_id: UUID
    request_id: UUID
    decision: Literal["confirm", "reject", "cancel"]


class TurnDecisionReceipt(Wire):
    session_id: UUID
    confirmation_id: UUID
    execution_id: UUID
    status: Literal["completed", "failed", "rejected", "cancelled", "expired", "stale"]
    snapshot_cursor: Revision
    vehicle: Vehicle
    outcomes: tuple[Outcome, ...] = ()
    operations: tuple[Operation, ...] = ()
    confirmation: TurnConfirmation | None = None


class ServiceHealth(Wire):
    state: Literal["unavailable", "unverified", "ready", "degraded"]
    observed_at: AwareDatetime | None = None
    reason: Identifier | None = None


class ServiceStatus(Wire):
    speech_input: ServiceHealth
    speech_output: ServiceHealth


class SnapshotChange(Wire):
    cursor: Revision
    kind: Literal["turn", "confirmation", "scenario", "services", "journey"]


class JourneyEdit(Wire):
    session_id: UUID
    plan_id: UUID
    request_id: UUID
    expected_cursor: Annotated[int, Field(ge=0, le=9007199254740991, strict=True)]
    destination: Location | None = None
    arrive_by: AwareDatetime | None = None
    required_stops: tuple[Identifier, ...] | None = Field(default=None, max_length=12)
    stops: tuple[JourneyStop, ...] | None = Field(default=None, max_length=12)
    destination_query: str | None = Field(default=None, min_length=1, max_length=120)

    @model_validator(mode="after")
    def has_intent(self):
        if (self.destination is not None and self.destination_query is not None) or all(
            value is None for value in (self.destination, self.arrive_by, self.required_stops,
                                        self.stops, self.destination_query)
        ):
            raise ValueError("One or more unambiguous changes are required")
        if self.required_stops is not None and len(set(self.required_stops)) != len(self.required_stops):
            raise ValueError("Duplicate required stop")
        if self.stops is not None and (any(stop.stop_id is None or stop.charge is not None
                                          or stop.charging is not None or stop.charging_provenance is not None
                                          for stop in self.stops)
                                       or len({stop.stop_id for stop in self.stops}) != len(self.stops)):
            raise ValueError("Stop intent needs unique IDs and cannot submit charging facts")
        return self


class JourneyStopIntent(Wire):
    """Client intent for one intermediate stop; coordinates remain server-resolved.

    ``stop_id`` is the instance identity (a place may be visited more than once).
    ``place_id`` is the place identity and may be shared by several instances.
    """

    stop_id: Identifier | None = None
    query: str | None = Field(default=None, min_length=1, max_length=120)
    place_id: Identifier | None = None
    location: Location | None = None
    dwell_s: Revision = 0
    required: StrictBool = True
    arrive_by: AwareDatetime | None = None
    depart_by: AwareDatetime | None = None

    @model_validator(mode="after")
    def has_target(self):
        if self.query is None and self.location is None and self.place_id is None:
            raise ValueError("A stop needs query, place_id or location")
        if self.arrive_by and self.depart_by and self.arrive_by > self.depart_by:
            raise ValueError("Stop arrival deadline follows departure deadline")
        return self


class JourneyPlanRequest(Wire):
    session_id: UUID
    query: str | None = Field(default=None, min_length=1, max_length=200)
    destination_query: str | None = Field(default=None, min_length=1, max_length=120)
    destination: Location | None = None
    origin_query: str | None = Field(default=None, min_length=1, max_length=120)
    origin: Location | None = None
    city: str | None = Field(default=None, min_length=1, max_length=30)
    depart_at: AwareDatetime
    arrive_by: AwareDatetime
    stops: tuple[JourneyStopIntent, ...] = Field(default=(), max_length=12)
    reserve_pct: Percent = 15.0
    fixed_order: StrictBool = True

    @model_validator(mode="after")
    def has_destination(self):
        if self.query is None and self.destination_query is None and self.destination is None:
            raise ValueError("A journey needs a destination")
        if self.destination is not None and self.destination_query is not None:
            raise ValueError("Use either destination or destination_query")
        if self.depart_at >= self.arrive_by:
            raise ValueError("depart_at must precede arrive_by")
        explicit = [stop.stop_id for stop in self.stops if stop.stop_id is not None]
        if len(set(explicit)) != len(explicit):
            raise ValueError("Duplicate stop instance")
        return self


class JourneyPlanOutcome(Wire):
    status: Literal["planned", "needs_clarification", "unknown", "infeasible", "stale", "conflict"]
    explanation: str
    journey: JourneyPlan | None = None
    candidates: tuple[PlaceItem, ...] = ()
    unknowns: tuple[Identifier, ...] = ()


class JourneyFailure(Wire):
    """Explicit non-success response for journey change/replan endpoints."""

    status: Literal["failed", "conflict", "stale", "cancelled", "needs_clarification",
                    "unknown", "infeasible"]
    explanation: str
    plan_id: UUID | None = None
    journey: JourneyPlan | None = None
    candidates: tuple[PlaceItem, ...] = ()


class JourneyCancelRequest(Wire):
    session_id: UUID
    plan_id: UUID
    request_id: UUID


class JourneyReplanRequest(Wire):
    session_id: UUID
    plan_id: UUID
    request_id: UUID
    expected_cursor: Annotated[int, Field(ge=0, le=9007199254740991, strict=True)]


class SimulationDriveRequest(Wire):
    session_id: UUID
    distance_km: Annotated[float, Field(strict=True, ge=0, le=2000, allow_inf_nan=False)] = 0.0
    duration_s: Annotated[int, Field(strict=True, ge=30, le=86400)] = 600
    destination: Location | None = None
    park: StrictBool = False


class SimulationFaultRequest(Wire):
    session_id: UUID
    action: Literal["inject", "clear"]
    code: Identifier | None = None

    @model_validator(mode="after")
    def code_required(self):
        if self.action == "inject" and self.code is None:
            raise ValueError("Fault injection requires a code")
        return self


class SimulationAnomaly(Wire):
    code: Identifier
    severity: Literal["normal", "urgent"]
    title: str
    message: str
    manual_id: Identifier | None = None
    manual_title: str | None = None
    source: Literal["simulator"]
    observed_at: AwareDatetime
    vehicle_revision: Revision
    telemetry_sequence: Revision


class CockpitSnapshot(Wire):
    session_id: UUID
    cursor: Revision
    mode: Literal["dev", "live", "contest"]
    vehicle: Vehicle
    telemetry: ScenarioEvent | None
    view: ResultView | None
    journey: JourneyPlan | None = None
    journey_stale: bool = False
    journey_edit: JourneyEdit | None = Field(default=None, exclude_if=lambda value: value is None)
    tasks: tuple[TaskRecord, ...]
    confirmations: tuple[TurnConfirmation, ...]
    services: ServiceStatus
    notifications: tuple[Notification, ...] = Field(default=(), exclude_if=lambda value: not value)


class CockpitAccess(Wire):
    token: str
    snapshot: CockpitSnapshot
    policies: tuple[ActionPolicy, ...]


class SimulationOutcome(Wire):
    snapshot: CockpitSnapshot
    anomalies: tuple[SimulationAnomaly, ...] = ()


class SnapshotUpdate(Wire):
    cursor: Revision
    reset: bool
    changes: tuple[SnapshotChange, ...]
    snapshot: CockpitSnapshot | None


class TaskCheckpoint(Wire):
    """Durable pre-publication record for audit and explicitly authorised recovery."""
    schema_version: Literal[1] = 1
    process_id: UUID
    session_id: UUID
    cursor: Revision
    request_id: UUID | Literal["expiry"]
    digest_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    vehicle: Vehicle
    latest: ScenarioEvent | None
    tasks: tuple[TaskRecord, ...]
    trace: ExecutionTrace | None


class TurnCancelRequest(Wire):
    session_id: UUID
    request_id: UUID


class TurnCancelReceipt(Wire):
    request_id: UUID
    state: Literal["cancelling", "cancelled", "partially_completed", "finished"]
    operations: tuple[Operation, ...] = ()
    completed_steps: tuple[Identifier, ...] = ()
    snapshot_cursor: Revision | None = None


class NotificationRead(Wire):
    session_id: UUID
    notification_id: UUID
    operation: Literal["read", "dismiss"] = "read"


class PlannerStatus(Wire):
    provider: Identifier
    model: str
    protocol: Literal["local", "deepseek", "openai_chat", "custom"]
    json_object: bool | None
    thinking: bool | None
    configured: bool
