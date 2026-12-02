import asyncio
from uuid import uuid4

import pytest

from backend.context.session_memory import SessionMemory, SessionsBusy


def test_memory_is_bounded_and_eviction_does_not_reuse_another_sessions_value():
    async def exercise():
        memory = SessionMemory(capacity=2)
        oldest, newer, newest = uuid4(), uuid4(), uuid4()
        async with memory.access(oldest) as session:
            memory.remember(session, frozenset({"driver"}))
        async with memory.access(newer) as session:
            memory.remember(session, frozenset({"passenger"}))
        async with memory.access(newest) as session:
            assert not session.targets
        async with memory.access(newer) as session:
            assert session.targets == {"passenger"}
        async with memory.access(oldest) as session:
            assert not session.targets

    asyncio.run(exercise())


def test_waiting_requests_share_the_active_session_lock_and_cannot_be_evicted():
    async def exercise():
        memory = SessionMemory(capacity=1)
        key = uuid4()
        waiting = asyncio.Event()

        async def waiter():
            waiting.set()
            async with memory.access(key) as session:
                return session.targets

        async with memory.access(key) as session:
            task = asyncio.create_task(waiter())
            await waiting.wait()
            assert not task.done()
            with pytest.raises(SessionsBusy):
                async with memory.access(uuid4()):
                    pytest.fail("a live entry must not be evicted")
            memory.remember(session, frozenset({"driver"}))
        assert await task == {"driver"}
        async with memory.access(uuid4()) as session:
            assert session.targets == frozenset()

    asyncio.run(exercise())
