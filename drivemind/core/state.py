"""In-memory simulator and session state, accessed under the session lock."""

import asyncio
from collections import deque
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import TYPE_CHECKING, get_args
from time import monotonic
from uuid import UUID

from drivemind.contracts import ControlField, Domain, Operation, ResultView, ToolResult, TurnResult, Vehicle, ViewEntry
from drivemind.contracts_v4 import BusinessFact, JourneyEdit, JourneyPlan, ServiceStatus, SnapshotChange
from .memory import MEMORY_LIMIT, MemoryTurn
from .navigation_state import NavigationState

if TYPE_CHECKING:
    from .confirmations import Review
    from .preferences import Preferences
    from drivemind.contracts_v4 import TurnDecisionReceipt

CONTROL_FIELDS = get_args(ControlField)

@dataclass
class Session:
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    vehicle: Vehicle = field(default_factory=Vehicle)
    operations: deque[Operation] = field(default_factory=lambda: deque(maxlen=100))
    view: ResultView | None = None
    revision: int = 0
    recent: deque[MemoryTurn] = field(default_factory=lambda: deque(maxlen=MEMORY_LIMIT))
    view_domains: dict[str, Domain] = field(default_factory=dict)
    reversals: deque[tuple[Operation, Operation, bool]] = field(default_factory=lambda: deque(maxlen=100))

    last_activity: float = field(default_factory=monotonic)
    managed: bool = False
    session_id: UUID | None = None
    receipts: dict[UUID, tuple[bytes, TurnResult]] = field(default_factory=dict, repr=False)

    cursor: int = 0
    changes: deque[SnapshotChange] = field(default_factory=lambda: deque(maxlen=64))
    services: ServiceStatus | None = None
    journey: JourneyPlan | None = None
    journey_stale: bool = False
    restored_journey: bool = False
    journey_edit: JourneyEdit | None = None
    # The latest live navigation candidate set.  Unlike ``view`` this survives
    # unrelated cards and is the deterministic basis for route follow-ups.
    navigation: NavigationState | None = None
    # Bounded tombstones plus a monotonic lifecycle epoch.  Even after a very
    # old tombstone is evicted, a plan built before cancellation still fails the
    # epoch check in ScenarioHub.set_journey.
    journey_epoch: int = 0
    cancelled_journeys: deque[UUID] = field(default_factory=lambda: deque(maxlen=64))
    cancel_receipts: dict[UUID, tuple[bytes, object]] = field(default_factory=dict, repr=False)
    journey_turn_lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)
    journey_turn_receipts: dict[UUID, tuple[bytes, object]] = field(default_factory=dict, repr=False)
    simulation_lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)
    preferences: dict[str, "Preferences"] = field(default_factory=dict)
    business_facts: dict[str, BusinessFact] = field(default_factory=dict)
    weather: dict[str, tuple[datetime, ToolResult]] = field(default_factory=dict)

    pending: dict[UUID, "Review"] = field(default_factory=dict, repr=False)
    decisions: dict[UUID, tuple[bytes, "TurnDecisionReceipt"]] = field(default_factory=dict, repr=False)

    def changed(self, kind):
        self.cursor += 1
        self.changes.append(SnapshotChange(cursor=self.cursor, kind=kind))

    def draft(self) -> "Session":
        return replace(self, operations=self.operations.copy(), recent=self.recent.copy(),
                       reversals=self.reversals.copy(), view_domains=self.view_domains.copy(),
                       pending=self.pending.copy(), weather=self.weather.copy(),
                       cancelled_journeys=deque(self.cancelled_journeys, maxlen=64),
                       journey_epoch=self.journey_epoch,
                       navigation=self.navigation)

    def commit(self, draft: "Session") -> None:
        if draft.lock is not self.lock or not self.lock.locked():
            raise RuntimeError("Session transaction requires the original lock")
        self.vehicle, self.operations, self.recent = draft.vehicle, draft.operations, draft.recent
        self.view, self.view_domains = draft.view, draft.view_domains
        self.reversals, self.revision = draft.reversals, draft.revision
        self.pending, self.journey_edit = draft.pending, draft.journey_edit
        self.journey_epoch = draft.journey_epoch
        self.cancelled_journeys = draft.cancelled_journeys
        self.journey_epoch = draft.journey_epoch
        self.weather = draft.weather
        self.navigation = draft.navigation


@dataclass
class ToolContext:
    session: Session
    turn_id: UUID
    step_id: str
    tool: str
    speaker: str
    ui_target: ViewEntry | None = None
    _pending: Operation | None = field(default=None, init=False)

    _reversal: tuple[Operation, bool] | None = field(default=None, init=False)

    @property
    def vehicle(self) -> Vehicle:
        return self.session.vehicle

    def update_vehicle(self, **changes) -> Operation:
        if self._pending is not None:
            raise ValueError("A tool can stage one vehicle change.")
        before = self.vehicle
        after = Vehicle.model_validate({**before.model_dump(), **changes, "revision": before.revision + 1})
        operation = Operation(turn_id=self.turn_id, step_id=self.step_id, tool=self.tool,
                              speaker=self.speaker, before=before, after=after)
        self._pending = operation
        return operation

    def restore_vehicle(self, original: Operation, redo: bool, **changes) -> None:
        self.update_vehicle(**changes)
        self._reversal = (original, redo)

    def commit_to(self, target: Session, fields: tuple[str, ...]) -> None:
        """Publish only a validated staged change, never the tool's working copy."""
        if bool(fields) != (self._pending is not None):
            raise ValueError("Tool violated its write policy")
        if self._pending is not None:
            before, after = self._pending.before, self._pending.after
            if before != target.vehicle or after.revision != before.revision + 1:
                raise ValueError("Stale vehicle")
            if any(before.control_value(field) != after.control_value(field)
                   for field in CONTROL_FIELDS if field not in fields):
                raise ValueError("Out-of-scope change")
            target.vehicle = self._pending.after
            target.operations.append(self._pending)
            if self._reversal is not None:
                original, redo = self._reversal
                target.reversals.append((self._pending, original, redo))
