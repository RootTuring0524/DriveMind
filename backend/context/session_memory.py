import asyncio
from collections import OrderedDict
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from time import monotonic
from uuid import UUID

from backend.context.reference import TemperatureTarget


class SessionsBusy(Exception):
    pass


@dataclass
class Session:
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    users: int = 0
    targets: frozenset[TemperatureTarget] = frozenset()
    remembered_at: float | None = None


class SessionMemory:
    def __init__(
        self, capacity: int = 256, ttl: float = 30 * 60, clock: Callable[[], float] = monotonic,
    ) -> None:
        if capacity < 1 or ttl <= 0:
            raise ValueError("Session capacity and TTL must be positive")
        self._sessions: OrderedDict[UUID, Session] = OrderedDict()
        self._capacity = capacity
        self._ttl = ttl
        self._clock = clock

    @asynccontextmanager
    async def access(self, session_id: UUID) -> AsyncIterator[Session]:
        entry = self._sessions.get(session_id)
        if entry is None:
            if len(self._sessions) == self._capacity:
                idle = next((key for key, value in self._sessions.items() if value.users == 0), None)
                if idle is None:
                    raise SessionsBusy
                del self._sessions[idle]
            entry = self._sessions[session_id] = Session()
        entry.users += 1
        self._sessions.move_to_end(session_id)
        try:
            async with entry.lock:
                if entry.remembered_at is not None and self._clock() - entry.remembered_at >= self._ttl:
                    entry.targets = frozenset()
                    entry.remembered_at = None
                yield entry
        finally:
            entry.users -= 1

    def remember(self, entry: Session, targets: frozenset[TemperatureTarget]) -> None:
        if targets:
            entry.targets = targets
            entry.remembered_at = self._clock()
