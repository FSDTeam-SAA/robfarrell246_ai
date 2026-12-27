"""Async retry with exponential backoff and jitter; provider-specific policy belongs elsewhere."""

import asyncio
import random
from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")


def backoff_delay(attempt: int, base: float = 0.5, cap: float = 30.0) -> float:
    """Return the full-jitter delay before retry number `attempt` (1-based)."""
    return random.uniform(0, min(cap, base * (2 ** (attempt - 1))))


async def retry_async(
    operation: Callable[[], Awaitable[T]],
    *,
    attempts: int,
    is_retryable: Callable[[Exception], bool],
    base_delay: float = 0.5,
    max_delay: float = 30.0,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> T:
    """Run `operation`, retrying retryable failures up to `attempts` total tries.

    An error with a `retry_after` attribute (seconds) is never retried sooner than that.
    """
    for attempt in range(1, attempts + 1):
        try:
            return await operation()
        except Exception as exc:
            if attempt >= attempts or not is_retryable(exc):
                raise
            asked = getattr(exc, "retry_after", None) or 0.0
            await sleep(max(asked, backoff_delay(attempt, base_delay, max_delay)))
    raise AssertionError("unreachable")
