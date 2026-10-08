"""Health endpoint contract; provider calls do not belong here."""

from typing import Literal

from pydantic import BaseModel

ProviderHealth = Literal["ok", "not_configured", "error"]


class HealthResponse(BaseModel):
    """Liveness plus a non-billing provider readiness status."""

    status: str
    service: str
    version: str
    environment: str
    providers: dict[str, ProviderHealth]
