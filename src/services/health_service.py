"""Liveness and provider-configuration status; no live provider calls belong here."""

from typing import Any

from src.services.runtime_service import RuntimeService


class HealthService:
    """Report process liveness and which providers have credentials configured."""

    def __init__(self, runtime: RuntimeService) -> None:
        self._runtime = runtime

    def status(self) -> dict[str, Any]:
        """Return the health payload."""
        settings = self._runtime.settings
        return {
            "status": "ok",
            "service": settings.app_name,
            "version": settings.app_version,
            "environment": settings.environment,
            "providers": self._runtime.provider_status(),
        }
