"""Per-request provider usage collection; billing and credit logic do not belong here."""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Literal

from pydantic import BaseModel, Field

UsageStatus = Literal["ok", "error", "cached"]


class UsageRecord(BaseModel):
    """One provider call, reported back to the backend for logging and credits."""

    provider: str
    operation: str
    model: str | None = None
    input_tokens: int = 0
    output_tokens: int = 0
    image_count: int = 0
    latency_ms: int = 0
    est_cost_usd: float = Field(default=0.0, ge=0)
    status: UsageStatus = "ok"


_records: ContextVar[list[UsageRecord] | None] = ContextVar("usage_records", default=None)


@contextmanager
def usage_scope() -> Iterator[list[UsageRecord]]:
    """Collect every usage record emitted in this context (including child tasks)."""
    records: list[UsageRecord] = []
    token = _records.set(records)
    try:
        yield records
    finally:
        _records.reset(token)


def record_usage(record: UsageRecord) -> None:
    """Append a usage record to the active scope; a no-op outside any scope."""
    records = _records.get()
    if records is not None:
        records.append(record)


def record_call(
    provider: str,
    operation: str,
    started: float,
    *,
    status: UsageStatus,
    est_cost_usd: float = 0.0,
    model: str | None = None,
) -> None:
    """Record a non-token provider call that began at `started` (time.perf_counter())."""
    record_usage(
        UsageRecord(
            provider=provider,
            operation=operation,
            model=model,
            latency_ms=int((time.perf_counter() - started) * 1000),
            est_cost_usd=est_cost_usd if status == "ok" else 0.0,
            status=status,
        )
    )
