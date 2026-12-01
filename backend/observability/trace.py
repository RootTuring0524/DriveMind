from collections import deque
from uuid import UUID

from contracts.schemas import TraceEvent


class TraceBuffer:
    def __init__(self) -> None:
        self._events: deque[TraceEvent] = deque(maxlen=300)

    def record(self, event: TraceEvent) -> None:
        self._events.append(event)

    def for_session(self, session_id: UUID) -> list[TraceEvent]:
        return [event for event in self._events if event.session_id == session_id]
