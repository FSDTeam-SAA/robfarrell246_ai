"""Coalesce duplicate in-flight work by key; persistent idempotency does not belong here."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Generic, TypeVar

T = TypeVar("T")


class InflightRegistry(Generic[T]):
    """Run one coroutine per key; concurrent callers with the same key share its result."""

    def __init__(self) -> None:
        self._tasks: dict[str, asyncio.Task[T]] = {}

    def is_running(self, key: str) -> bool:
        """Return whether work for this key is currently in flight."""
        return key in self._tasks

    async def run(self, key: str, factory: Callable[[], Awaitable[T]]) -> T:
        """Await the in-flight task for `key`, starting it only if none exists."""
        task = self._tasks.get(key)
        if task is None:
            task = asyncio.ensure_future(factory())
            self._tasks[key] = task
            task.add_done_callback(lambda _: self._tasks.pop(key, None))
        return await asyncio.shield(task)
