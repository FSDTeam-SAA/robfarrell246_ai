"""Thin async visualization/pipeline controllers and process-local job-status lookup."""

from typing import Any

from fastapi import APIRouter, Depends, Path

from api.controllers.analysis_controller import _common
from api.dependencies import get_pipeline_service, get_runtime, get_visualization_service
from api.schemas.analysis_schema import AnalysisRunRequest, JobStatusResponse, VisualizationRequest
from api.schemas.common_schema import JobAcceptedResponse
from src.services.pipeline_service import PipelineService
from src.services.runtime_service import RuntimeService
from src.services.visualization_service import VisualizationService

router = APIRouter(prefix="/v1", tags=["async-analysis"])


@router.post("/visualize", response_model=JobAcceptedResponse, status_code=202)
async def visualize(
    request: VisualizationRequest,
    service: VisualizationService = Depends(get_visualization_service),
    runtime: RuntimeService = Depends(get_runtime),
) -> JobAcceptedResponse:
    """Accept a visualization job; the result goes to `callback_url` and GET /v1/jobs/{job_id}."""
    job_id = service.submit(
        **_common(request),
        concept_id=request.concept_id,
        images=[image.model_dump() for image in request.images],
        output_upload_urls=request.output_upload_urls,
        callback_url=request.callback_url,
    )
    return JobAcceptedResponse(
        request_id=request.request_id,
        job_id=job_id,
        config_version=runtime.config_registry.base_version,
        prompt_version=runtime.prompts.prompt_version,
    )


@router.post("/analysis/run", response_model=JobAcceptedResponse, status_code=202)
async def analysis_run(
    request: AnalysisRunRequest,
    service: PipelineService = Depends(get_pipeline_service),
    runtime: RuntimeService = Depends(get_runtime),
) -> JobAcceptedResponse:
    """Accept a full analysis job; the result goes to `callback_url` and GET /v1/jobs/{job_id}."""
    job_id = service.submit(
        **_common(request), concept_id=request.concept_id, callback_url=request.callback_url
    )
    return JobAcceptedResponse(
        request_id=request.request_id,
        job_id=job_id,
        config_version=runtime.config_registry.base_version,
        prompt_version=runtime.prompts.prompt_version,
    )


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def job_status(
    job_id: str = Path(description="The job_id returned by /v1/analysis/run or /v1/visualize"),
    runtime: RuntimeService = Depends(get_runtime),
) -> JobStatusResponse:
    """Return current in-memory job state; backend callbacks remain the durable record."""
    job = runtime.jobs.get(job_id)
    result: dict[str, Any] = job.result or {}
    return JobStatusResponse(
        request_id=job.request_id,
        job_id=job.job_id,
        job_status=job.status,
        status=job.status,
        results=result.get("results"),
        errors=result.get("errors", []),
        usage=result.get("usage", []),
        total_tokens=result.get("total_tokens", 0),
        config_version=result.get("config_version", "pending"),
        prompt_version=result.get("prompt_version", "pending"),
    )
