"""Thin controllers for synchronous analysis modules; orchestration belongs in services."""

from typing import Any

from fastapi import APIRouter, Depends

from api.dependencies import (
    get_concept_service,
    get_cost_service,
    get_fit_score_service,
    get_market_service,
    get_report_service,
    get_space_plan_service,
)
from api.schemas.analysis_schema import (
    AnalysisResponse,
    ConceptGenerateRequest,
    CostEstimateRequest,
    FitScoreRequest,
    MarketAnalyzeRequest,
    ReportNarrativeRequest,
    SpacePlanRequest,
)
from api.schemas.common_schema import ModuleRequest
from src.services.concept_service import ConceptService
from src.services.cost_service import CostService
from src.services.fit_score_service import FitScoreService
from src.services.market_service import MarketService
from src.services.report_service import ReportService
from src.services.space_plan_service import SpacePlanService

router = APIRouter(prefix="/v1", tags=["analysis"])


def _common(request: ModuleRequest) -> dict[str, Any]:
    """Translate API-only contracts to service primitives without importing domain models."""
    return {
        "request_id": request.request_id,
        "project": request.project.model_dump() if request.project else None,
        "project_ref_id": request.project_ref.project_id if request.project_ref else None,
        "overrides": request.config_overrides.model_dump(exclude_none=True)
        if request.config_overrides
        else None,
    }


@router.post("/market/analyze", response_model=AnalysisResponse)
async def market_analyze(
    request: MarketAnalyzeRequest, service: MarketService = Depends(get_market_service)
) -> AnalysisResponse:
    """Return a normalized market snapshot and an optional narrative summary."""
    outcome = await service.run(
        **_common(request),
        concept_id=request.concept_id,
    )
    return AnalysisResponse.model_validate(outcome.model_dump())


@router.post("/fit-score", response_model=AnalysisResponse)
async def fit_score(
    request: FitScoreRequest, service: FitScoreService = Depends(get_fit_score_service)
) -> AnalysisResponse:
    """Return deterministic fit math and optional Claude explanations."""
    outcome = await service.run(
        **_common(request), concept_id=request.concept_id, market_snapshot=request.market_snapshot
    )
    return AnalysisResponse.model_validate(outcome.model_dump())


@router.post("/concepts/generate", response_model=AnalysisResponse)
async def concepts_generate(
    request: ConceptGenerateRequest, service: ConceptService = Depends(get_concept_service)
) -> AnalysisResponse:
    """Return up to three hard-filtered, deterministically scored concepts."""
    outcome = await service.run(**_common(request), market_snapshot=request.market_snapshot)
    return AnalysisResponse.model_validate(outcome.model_dump())


@router.post("/cost/estimate", response_model=AnalysisResponse)
async def cost_estimate(
    request: CostEstimateRequest, service: CostService = Depends(get_cost_service)
) -> AnalysisResponse:
    """Return formula-based low/high build-out estimates and validated drivers."""
    outcome = await service.run(**_common(request), concept_id=request.concept_id)
    return AnalysisResponse.model_validate(outcome.model_dump())


@router.post("/space-plan", response_model=AnalysisResponse)
async def space_plan(
    request: SpacePlanRequest, service: SpacePlanService = Depends(get_space_plan_service)
) -> AnalysisResponse:
    """Return treemap-ready zones and optional low-confidence floor-plan notes."""
    outcome = await service.run(
        **_common(request),
        concept_id=request.concept_id,
        images=[image.model_dump() for image in request.images],
    )
    return AnalysisResponse.model_validate(outcome.model_dump())


@router.post("/report/narrative", response_model=AnalysisResponse)
async def report_narrative(
    request: ReportNarrativeRequest, service: ReportService = Depends(get_report_service)
) -> AnalysisResponse:
    """Return number-validated report sections from caller-supplied facts."""
    outcome = await service.run(**_common(request), report_inputs=request.report_inputs)
    return AnalysisResponse.model_validate(outcome.model_dump())
