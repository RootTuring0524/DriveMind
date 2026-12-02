from collections import OrderedDict
from time import monotonic
from uuid import UUID

from contracts.v2.usage import TurnUsage


class MemoryUsageLedger:
    """Bounded, process-local accounting. Exact request evidence is opt-in for synthetic tests only."""

    def __init__(self, *, retain_synthetic_payloads: bool = False, capacity: int = 256, ttl_seconds: int = 900) -> None:
        self._retain_payloads = retain_synthetic_payloads
        self._capacity = capacity
        self._ttl = ttl_seconds
        self._turns: OrderedDict[UUID, tuple[float, TurnUsage]] = OrderedDict()

    def record(self, usage: TurnUsage) -> None:
        if not self._retain_payloads:
            attempts = []
            for attempt in usage.attempts:
                messages = tuple(message.model_copy(update={
                    "content": "[redacted]" if message.content is not None else None,
                    "tool_calls": tuple(call.model_copy(update={"arguments": "[redacted]"}) for call in message.tool_calls),
                }) for message in attempt.messages)
                attempts.append(attempt.model_copy(update={"messages": messages}))
            usage = usage.model_copy(update={"attempts": tuple(attempts)})
        self._prune()
        self._turns[usage.request_id] = (monotonic(), usage)
        self._turns.move_to_end(usage.request_id)
        while len(self._turns) > self._capacity:
            self._turns.popitem(last=False)

    async def read_turn(self, request_id: UUID) -> TurnUsage:
        self._prune()
        return self._turns[request_id][1]

    def _prune(self) -> None:
        cutoff = monotonic() - self._ttl
        while self._turns and next(iter(self._turns.values()))[0] < cutoff:
            self._turns.popitem(last=False)
