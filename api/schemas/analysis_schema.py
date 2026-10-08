"""HTTP contracts for VisionItForMe analysis module endpoints."""

from typing import Any, Literal

from pydantic import Field

from api.schemas.common_schema import AsyncModuleRequest, ModuleRequest, ModuleResponse


class MarketAnalyzeRequest(ModuleRequest):
    """Request market facts for a concept's configured competitor categories."""

    concept_id: str | None = Field(default=None, max_length=64)


class FitScoreRequest(ModuleRequest):
    """Request one deterministic concept fit score."""

    concept_id: str | None = Field(default=None, max_length=64)
    market_snapshot: dict[str, Any] | None = None


class ConceptGenerateRequest(ModuleRequest):
    """Request top-ranked valid concept candidates."""

    market_snapshot: dict[str, Any] | None = None


class CostEstimateRequest(ModuleRequest):
    """Request a formula-based cost range for one concept."""

    concept_id: str | None = Field(default=None, max_length=64)


class SpacePlanRequest(ModuleRequest):
    """Request a treemap-ready space allocation for one concept."""

    concept_id: str | None = Field(default=None, max_length=64)


class ReportNarrativeRequest(ModuleRequest):
    """Request structured prose from only the supplied analysis facts."""

    report_inputs: dict[str, Any]


class VisualizationRequest(AsyncModuleRequest):
    """Request async image editing from a presigned source image."""

    concept_id: str | None = Field(default=None, max_length=64)


class AnalysisRunRequest(AsyncModuleRequest):
    """Request the asynchronous market-to-report pipeline."""

    concept_id: str | None = Field(default=None, max_length=64)


class JobStatusResponse(ModuleResponse[Any]):
    """Latest completed/partial/failed async outcome, or accepted/running state."""

    status: Literal["accepted", "running", "completed", "partial", "failed"]
    job_id: str
    job_status: str


class AnalysisResponse(ModuleResponse[Any]):
    """Common analysis result envelope with usage/config/prompt versions."""
