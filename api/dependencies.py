"""FastAPI dependency providers; only API, services, and core imports belong here."""

from fastapi import Request

from src.services.health_service import HealthService
from src.services.meta_service import MetaService
from src.services.runtime_service import RuntimeService


def get_runtime(request: Request) -> RuntimeService:
    """Return the process-wide runtime created at startup."""
    return request.app.state.runtime


def get_health_service(request: Request) -> HealthService:
    """Provide the health service."""
    return HealthService(get_runtime(request))


def get_meta_service(request: Request) -> MetaService:
    """Provide the meta service."""
    return MetaService(get_runtime(request))
