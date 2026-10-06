"""Health endpoint contract; provider calls do not belong here."""

from pydantic import BaseModel


class HealthResponse(BaseModel):
    """Liveness plus whether each provider has credentials configured."""

    status: str
    service: str
    version: str
    environment: str
    providers: dict[str, bool]
