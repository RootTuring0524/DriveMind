"""Cancellation of asynchronous work, with commit decisions left to its caller."""
import asyncio
from collections.abc import Coroutine
from typing import Any, TypeVar

T = TypeVar("T")


class TurnCancelled(Exception):
    pass


async def until_cancelled(work: Coroutine[Any, Any, T], cancel: asyncio.Event | None) -> T:
    if cancel is None:
        return await work
    if cancel.is_set():
        work.close()
        raise TurnCancelled
    task = asyncio.create_task(work)
    signal = asyncio.create_task(cancel.wait())
    try:
        done, _ = await asyncio.wait((task, signal), return_when=asyncio.FIRST_COMPLETED)
        if task in done:
            return task.result()
        raise TurnCancelled
    finally:
        task.cancel()
        signal.cancel()
        await asyncio.gather(task, signal, return_exceptions=True)
