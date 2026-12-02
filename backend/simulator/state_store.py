import asyncio
from collections import deque
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from itertools import islice
from typing import Protocol
from uuid import UUID, uuid4

from backend.services.errors import ServiceError
from backend.simulator.vehicle import next_timestamp
from contracts.schemas import VehicleState, WebSocketEvent
from contracts.v2.core import ErrorCode, EvaluationSandbox, RunMode
from contracts.v2.events import VehicleEvent, VehicleSubscribe
from contracts.v2.vehicle import VehicleCursor, VehicleHistory, VehicleInitialState, VehicleOperation, VehicleSnapshot

Transition = Callable[[VehicleState], VehicleState | None]
SnapshotTransition = Callable[[VehicleSnapshot], VehicleSnapshot | None]
LEGACY_FIELDS = frozenset(VehicleState.model_fields) - {"version", "timestamp"}
V2_DEFAULTS = {
    "air_conditioning_on": False,
    "dehumidification_on": False,
    "defog_on": False,
    "window_open_percent": None,
}
HISTORY_CAPACITY = 256
HISTORY_PAGE_LIMIT = 100


class LegacyTransaction(Protocol):
    async def __call__(self, transition: Transition, *, call_id: UUID, tool_id: str) -> None: ...


class Simulator:
    def __init__(self, *, testing: bool = False) -> None:
        initial = VehicleState()
        self._snapshot = self._start_stream(self._legacy_initial(initial), initial.timestamp)
        self._legacy_version = initial.version
        self._lock = asyncio.Lock()
        self._subscribers: set[asyncio.Queue[WebSocketEvent]] = set()
        self._v2_subscribers: set[asyncio.Queue[VehicleEvent]] = set()
        self._history: deque[VehicleOperation] = deque(maxlen=HISTORY_CAPACITY)
        self._testing = testing
        self._execution_scope: tuple[RunMode, UUID | None] | None = None

    @property
    def testing(self) -> bool:
        return self._testing

    def bind_v2_scope(self, mode: RunMode, sandbox: EvaluationSandbox | None) -> None:
        """A simulator instance belongs to one server mode and optional sandbox."""
        scope = (mode, sandbox.sandbox_id if sandbox is not None else None)
        if self._execution_scope is not None and self._execution_scope != scope:
            raise ValueError("A simulator cannot be shared across execution modes or sandboxes")
        self._execution_scope = scope

    @staticmethod
    def _legacy_initial(state: VehicleState) -> VehicleInitialState:
        return VehicleInitialState.model_validate(state.model_dump(include=LEGACY_FIELDS) | V2_DEFAULTS, strict=True)

    @staticmethod
    def _start_stream(initial: VehicleInitialState, timestamp: datetime) -> VehicleSnapshot:
        values = initial.model_dump(include=set(VehicleInitialState.model_fields), warnings="error")
        return VehicleSnapshot.model_validate(
            values | {"stream_id": uuid4(), "version": 0, "timestamp": timestamp}, strict=True,
        )

    @staticmethod
    def _project_v1(snapshot: VehicleSnapshot, version: int) -> VehicleState:
        return VehicleState(
            **snapshot.model_dump(include=LEGACY_FIELDS), version=version, timestamp=snapshot.timestamp,
        )

    async def read(self) -> VehicleState:
        async with self._lock:
            return self._project_v1(self._snapshot, self._legacy_version)

    async def snapshot(self) -> VehicleSnapshot:
        async with self._lock:
            return self._snapshot

    async def history(self, after: VehicleCursor, limit: int) -> VehicleHistory:
        if type(limit) is not int or not 1 <= limit <= HISTORY_PAGE_LIMIT:
            raise ServiceError(ErrorCode.INVALID_ARGUMENTS)
        async with self._lock:
            state = self._snapshot
            if after.stream_id != state.stream_id:
                raise ServiceError(ErrorCode.VEHICLE_STREAM_CHANGED)
            if after.version > state.version:
                raise ServiceError(ErrorCode.INVALID_ARGUMENTS)
            if self._history and after.version < self._history[0].before.version:
                raise ServiceError(ErrorCode.HISTORY_CURSOR_EXPIRED)
            pending = (operation for operation in self._history if operation.after.version > after.version)
            operations = tuple(islice(pending, limit))
            next_after = operations[-1].after.cursor if operations and operations[-1].after.version < state.version else None
            return VehicleHistory(after=after, state=state, operations=operations, next_after=next_after)

    def _publish(self, state: VehicleState) -> None:
        event = WebSocketEvent(state=state)
        for queue in self._subscribers:
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(event)

    def _publish_update(self, snapshot: VehicleSnapshot, event: VehicleEvent) -> None:
        self._publish(self._project_v1(snapshot, self._legacy_version))
        for queue in self._v2_subscribers:
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(event)

    def _commit(self, candidate: VehicleSnapshot, call_id: UUID, tool_id: str) -> None:
        if any(operation.call_id == call_id for operation in self._history):
            raise ServiceError(ErrorCode.TOOL_FAILURE)
        try:
            if type(candidate) is not VehicleSnapshot:
                raise ValueError("candidate snapshot has an invalid type")
            candidate = VehicleSnapshot.model_validate(candidate.model_dump(warnings="error"), strict=True)
            if candidate.timestamp.utcoffset() != timedelta(0):
                raise ValueError("candidate snapshot requires UTC")
            operation = VehicleOperation(call_id=call_id, tool_id=tool_id, before=self._snapshot, after=candidate)
            event = VehicleEvent(type="vehicle_state", reason="update", timestamp=candidate.timestamp, state=candidate)
        except (TypeError, ValueError):
            raise ServiceError(ErrorCode.TOOL_FAILURE) from None

        self._snapshot = candidate
        self._legacy_version += 1
        self._history.append(operation)
        try:
            self._publish_update(candidate, event)
        except Exception:
            # The state is authoritative even if local notification fails after commit.
            raise ServiceError(ErrorCode.WRITE_OUTCOME_UNKNOWN) from None

    async def _transaction(self, transition: Transition, *, call_id: UUID, tool_id: str) -> None:
        """Legacy DriveGuard transaction. Convert its accepted write into the v2 stream."""
        async with self._lock:
            candidate = transition(self._project_v1(self._snapshot, self._legacy_version))
            if candidate is not None:
                if candidate.version != self._legacy_version + 1:
                    raise ServiceError(ErrorCode.TOOL_FAILURE)
                self._commit(
                    self._snapshot.model_copy(update=candidate.model_dump(include=LEGACY_FIELDS) | {
                        "version": self._snapshot.version + 1, "timestamp": candidate.timestamp,
                    }),
                    call_id, tool_id,
                )

    async def _transaction_v2(self, transition: SnapshotTransition, *, call_id: UUID, tool_id: str) -> None:
        """Evaluate and commit under one lock. Only DriveGuard receives this port."""
        async with self._lock:
            candidate = transition(self._snapshot.model_copy())
            if candidate is not None:
                self._commit(candidate, call_id, tool_id)

    @asynccontextmanager
    async def subscribe(self) -> AsyncIterator[asyncio.Queue[WebSocketEvent]]:
        queue: asyncio.Queue[WebSocketEvent] = asyncio.Queue(maxsize=1)
        async with self._lock:
            queue.put_nowait(WebSocketEvent(state=self._project_v1(self._snapshot, self._legacy_version)))
            self._subscribers.add(queue)
        try:
            yield queue
        finally:
            async with self._lock:
                self._subscribers.discard(queue)

    @asynccontextmanager
    async def subscribe_v2(self, subscription: VehicleSubscribe | None = None) -> AsyncIterator[asyncio.Queue[VehicleEvent]]:
        queue: asyncio.Queue[VehicleEvent] = asyncio.Queue(maxsize=1)
        async with self._lock:
            reason = "reconnect" if subscription is not None and subscription.after is not None else "initial"
            queue.put_nowait(VehicleEvent(
                type="vehicle_state", reason=reason, timestamp=next_timestamp(self._snapshot), state=self._snapshot,
            ))
            self._v2_subscribers.add(queue)
        try:
            yield queue
        finally:
            async with self._lock:
                self._v2_subscribers.discard(queue)

    def _reset_stream(self, initial: VehicleInitialState) -> VehicleSnapshot:
        snapshot = self._start_stream(initial, next_timestamp(self._snapshot))
        event = VehicleEvent(type="vehicle_state", reason="reconnect", timestamp=snapshot.timestamp, state=snapshot)
        self._snapshot = snapshot
        self._legacy_version += 1
        self._history.clear()
        self._publish_update(snapshot, event)
        return snapshot

    async def reset_for_test(self, scenario: VehicleState) -> None:
        if not self._testing:
            raise PermissionError("Test scenarios require an explicitly configured test simulator.")
        async with self._lock:
            self._reset_stream(self._legacy_initial(scenario))

    async def reset_v2_for_test(self, initial: VehicleInitialState) -> VehicleSnapshot:
        if not self._testing:
            raise ServiceError(ErrorCode.PERMISSION_DENIED)
        if type(initial) is not VehicleInitialState:
            raise ServiceError(ErrorCode.INVALID_ARGUMENTS)
        try:
            initial = VehicleInitialState.model_validate(initial.model_dump(warnings="error"), strict=True)
        except (TypeError, ValueError):
            raise ServiceError(ErrorCode.INVALID_ARGUMENTS) from None
        async with self._lock:
            return self._reset_stream(initial)
