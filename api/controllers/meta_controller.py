"""Meta HTTP endpoint; validates contracts and delegates only to MetaService."""

from fastapi import APIRouter, Depends

from api.dependencies import get_meta_service
from api.schemas.meta_schema import MetaResponse
from src.services.meta_service import MetaService

router = APIRouter(prefix="/v1", tags=["meta"])


@router.get("/meta", response_model=MetaResponse)
async def meta(service: MetaService = Depends(get_meta_service)) -> MetaResponse:
    """Return config_version, prompt_version and supported concepts."""
    return MetaResponse.model_validate(service.meta())
