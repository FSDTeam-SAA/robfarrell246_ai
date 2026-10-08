"""Health HTTP endpoint; operational status only, no AI workflow."""

from fastapi import APIRouter, Depends, Request

from api.dependencies import get_health_service, require_internal_secret
from api.schemas.health_schema import HealthResponse
from src.services.health_service import HealthService

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health(
    request: Request,
    deep: bool = False,
    service: HealthService = Depends(get_health_service),
) -> HealthResponse:
    """Return free readiness, or authenticated low-volume live checks with ``deep=true``."""
    if deep:
        require_internal_secret(request)
    return HealthResponse.model_validate(await service.status(deep=deep))
