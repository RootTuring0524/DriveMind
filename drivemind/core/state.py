"""In-memory simulator and session state, accessed under the session lock."""

import asyncio
from collections import deque
from dataclasses import dataclass, field
from uuid import UUID

from drivemind.contracts import Operation, ResultView, Vehicle, ViewEntry


@dataclass
class Session:
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    vehicle: Vehicle = field(default_factory=Vehicle)
    operations: deque[Operation] = field(default_factory=lambda: deque(maxlen=100))
    view: ResultView | None = None
    revision: int = 0
    recent: deque[dict] = field(default_factory=lambda: deque(maxlen=6))


@dataclass
class ToolContext:
    session: Session
    turn_id: UUID
    step_id: str
    tool: str
    speaker: str
    ui_target: ViewEntry | None = None
    _pending: Operation | None = field(default=None, init=False)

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

    def commit(self) -> None:
        if self._pending is not None:
            self.session.vehicle = self._pending.after
            self.session.operations.append(self._pending)
