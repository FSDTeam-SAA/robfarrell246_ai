"""Thin controller for tenant-to-property matching; orchestration belongs in services."""

from fastapi import APIRouter, Depends

from api.dependencies import get_property_match_service
from api.schemas.analysis_schema import AnalysisResponse
from api.schemas.property_match_schema import PropertyMatchRequest
from src.services.property_match_service import PropertyMatchService

router = APIRouter(prefix="/v1", tags=["property-match"])


@router.post("/property-match", response_model=AnalysisResponse)
async def property_match(
    request: PropertyMatchRequest,
    service: PropertyMatchService = Depends(get_property_match_service),
) -> AnalysisResponse:
    """Return backend listings that fit the requirements (`matches`) and near-misses (`similar`)."""
    outcome = await service.run(
        request_id=request.request_id,
        requirements=request.requirements.model_dump(exclude_unset=True),
        reference_analysis_id=request.reference_analysis_id,
        statuses=request.statuses,
        limit=request.limit,
        explain=request.explain,
        overrides=request.config_overrides.model_dump(exclude_none=True)
        if request.config_overrides
        else None,
    )
    return AnalysisResponse.model_validate(outcome.model_dump())
