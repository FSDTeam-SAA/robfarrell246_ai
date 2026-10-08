"""In-memory async job state; the backend remains the durable system of record."""

from typing import Any, Literal

from pydantic import BaseModel, Field


class JobRecord(BaseModel):
    """Current process-local state for an async visualization or pipeline request."""

    job_id: str
    request_id: str
    module: str
    status: Literal["accepted", "running", "completed", "partial", "failed"] = "accepted"
    result: dict[str, Any] | None = None
    created_at: float = Field(ge=0)
