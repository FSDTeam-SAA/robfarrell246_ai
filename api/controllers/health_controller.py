"""Health HTTP endpoint; operational status only, no AI workflow."""

from fastapi import APIRouter, Depends

from api.dependencies import get_health_service
from api.schemas.health_schema import HealthResponse
from src.services.health_service import HealthService

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health(service: HealthService = Depends(get_health_service)) -> HealthResponse:
    """Return liveness and per-provider configuration status (unauthenticated)."""
    return HealthResponse.model_validate(service.status())
