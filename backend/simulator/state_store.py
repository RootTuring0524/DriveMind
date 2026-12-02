import asyncio
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from backend.simulator.vehicle import next_timestamp
from contracts.schemas import VehicleState, WebSocketEvent

Transition = Callable[[VehicleState], VehicleState | None]


class Simulator:
    def __init__(self, *, testing: bool = False) -> None:
        self._state = VehicleState()
        self._lock = asyncio.Lock()
        self._subscribers: set[asyncio.Queue[WebSocketEvent]] = set()
        self._testing = testing

    async def read(self) -> VehicleState:
        async with self._lock:
            return self._state

    def _publish(self, state: VehicleState) -> None:
        event = WebSocketEvent(state=state)
        self._state = state
        for queue in self._subscribers:
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(event)

    async def _transaction(self, transition: Transition) -> None:
        """Evaluate and publish under one lock. The composition root gives this to DriveGuard."""
        async with self._lock:
            candidate = transition(self._state)
            if candidate is not None:
                self._publish(candidate)

    @asynccontextmanager
    async def subscribe(self) -> AsyncIterator[asyncio.Queue[WebSocketEvent]]:
        queue: asyncio.Queue[WebSocketEvent] = asyncio.Queue(maxsize=1)
        async with self._lock:
            queue.put_nowait(WebSocketEvent(state=self._state))
            self._subscribers.add(queue)
        try:
            yield queue
        finally:
            async with self._lock:
                self._subscribers.discard(queue)

    async def reset_for_test(self, scenario: VehicleState) -> None:
        if not self._testing:
            raise PermissionError("Test scenarios require an explicitly configured test simulator.")
        async with self._lock:
            self._publish(VehicleState.model_validate({
                **scenario.model_dump(), "version": self._state.version + 1, "timestamp": next_timestamp(self._state),
            }))
