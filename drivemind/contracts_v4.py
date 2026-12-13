"""F1 additive public contracts. V3 Vehicle and business items remain canonical."""
from typing import Annotated, Literal
from urllib.parse import urlsplit
from uuid import UUID

from pydantic import AwareDatetime, Field, StrictBool, model_validator

from .contracts import ControlField, Identifier, Location, Operation, Outcome, Provenance, ResultView, RouteItem, TurnConfirmation, Usage, Vehicle, Wire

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


Predicate = Annotated[EnergyCondition | MotionCondition | TimeCondition, Field(discriminator="kind")]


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


class ScenarioRule(Wire):
    rule_id: UUID
    session_id: UUID
    owner: Actor
    all_of: tuple[Predicate, ...] = Field(min_length=1, max_length=3)
    action: Annotated[SetTemperature | AdjustTemperature, Field(discriminator="kind")]
    enabled: StrictBool = True
    cooldown_s: int = Field(default=60, strict=True, ge=1, le=86400)
    expires_at: AwareDatetime
    authorization: Literal["confirm_each"] = "confirm_each"

    @model_validator(mode="after")
    def unique(self):
        if len({c.kind for c in self.all_of}) != len(self.all_of):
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
    action: SetTemperature
    expires_at: AwareDatetime


class Notification(Wire):
    notification_id: UUID
    task_id: UUID
    priority: Literal["low", "normal", "urgent"]
    text: str = Field(min_length=1, max_length=160)
    expires_at: AwareDatetime
    suppress_until: AwareDatetime | None = None


TaskState = Literal["draft", "pending", "active", "triggered", "running", "completed",
                    "failed", "paused", "cancelled", "expired"]


class TaskRecord(Wire):
    task_id: UUID
    rule: ScenarioRule
    state: TaskState
    version: Revision
    updated_at: AwareDatetime
    confirmation: ActionConfirmation | None = None
    notification: Notification | None = None
    reason: Identifier | None = None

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


class JourneyStop(Wire):
    place_id: Identifier
    location: Position
    dwell_s: Revision
    charging: Literal["available", "unavailable", "unknown"] | None = None
    arrive_by: AwareDatetime | None = None
    charging_provenance: Provenance | None = None

    @model_validator(mode="after")
    def charging_evidence(self):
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

    @property
    def feasible(self) -> bool:
        return not (self.violations or self.unknowns) and self.remaining_pct is not None and self.estimated_kwh is not None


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

    @model_validator(mode="after")
    def check_selection(self):
        if self.energy and (self.energy.vehicle_revision, self.energy.telemetry_sequence, self.energy.reserve_pct) != (
            self.vehicle_revision, self.telemetry_sequence, self.reserve_pct
        ):
            raise ValueError("Energy estimate must match journey basis")
        routes = {c.route.id: c for c in self.candidates}
        if self.depart_at >= self.arrive_by or len(routes) != len(self.candidates):
            raise ValueError("Invalid journey window or duplicate route")
        if self.selected_id is not None:
            c = routes.get(self.selected_id)
            if not c or not c.feasible or c.remaining_pct < self.reserve_pct:
                raise ValueError("Unverified route or insufficient reserve")
            if any(s.charging is not None and (
                s.charging != "available" or s.charging_provenance.valid_until <= self.depart_at
            ) for s in c.via):
                raise ValueError("Selected charging stop requires valid availability at departure")
            stops = iter(s.place_id for s in c.via)
            seconds = c.route.duration_s + sum(s.dwell_s for s in c.via)
            if any(place not in stops for place in self.required_stops) or seconds > (self.arrive_by - self.depart_at).total_seconds():
                raise ValueError("Required order or deadline violated")
        return self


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


class CockpitSnapshot(Wire):
    session_id: UUID
    cursor: Revision
    mode: Literal["dev", "live", "contest"]
    vehicle: Vehicle
    telemetry: ScenarioEvent | None
    view: ResultView | None
    journey: JourneyPlan | None = None
    journey_stale: bool = False
    tasks: tuple[TaskRecord, ...]
    confirmations: tuple[TurnConfirmation, ...]
    services: ServiceStatus


class CockpitAccess(Wire):
    token: str
    snapshot: CockpitSnapshot
    policies: tuple[ActionPolicy, ...]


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
