"""HTTP contracts for VisionItForMe analysis module endpoints."""

from typing import Any, Literal

from pydantic import ConfigDict, Field

from api.schemas.common_schema import AsyncModuleRequest, ModuleRequest, ModuleResponse
from api.schemas.example_schema import (
    ANALYSIS_RUN_EXAMPLE,
    CONCEPTS_GENERATE_EXAMPLE,
    COST_ESTIMATE_EXAMPLE,
    FIT_SCORE_EXAMPLE,
    MARKET_ANALYZE_EXAMPLE,
    REPORT_NARRATIVE_EXAMPLE,
    SPACE_PLAN_EXAMPLE,
    VISUALIZE_EXAMPLE,
)


class MarketAnalyzeRequest(ModuleRequest):
    """Request market facts for a concept's configured competitor categories."""

    model_config = ConfigDict(json_schema_extra={"examples": [MARKET_ANALYZE_EXAMPLE]})

    concept_id: str | None = Field(default=None, max_length=64)


class FitScoreRequest(ModuleRequest):
    """Request one deterministic concept fit score."""

    model_config = ConfigDict(json_schema_extra={"examples": [FIT_SCORE_EXAMPLE]})

    concept_id: str | None = Field(default=None, max_length=64)
    market_snapshot: dict[str, Any] | None = None


class ConceptGenerateRequest(ModuleRequest):
    """Request top-ranked valid concept candidates."""

    model_config = ConfigDict(json_schema_extra={"examples": [CONCEPTS_GENERATE_EXAMPLE]})

    market_snapshot: dict[str, Any] | None = None


class CostEstimateRequest(ModuleRequest):
    """Request a formula-based cost range for one concept."""

    model_config = ConfigDict(json_schema_extra={"examples": [COST_ESTIMATE_EXAMPLE]})

    concept_id: str | None = Field(default=None, max_length=64)


class SpacePlanRequest(ModuleRequest):
    """Request a treemap-ready space allocation for one concept."""

    model_config = ConfigDict(json_schema_extra={"examples": [SPACE_PLAN_EXAMPLE]})

    concept_id: str | None = Field(default=None, max_length=64)


class ReportNarrativeRequest(ModuleRequest):
    """Request structured prose from only the supplied analysis facts."""

    model_config = ConfigDict(json_schema_extra={"examples": [REPORT_NARRATIVE_EXAMPLE]})

    report_inputs: dict[str, Any]


class VisualizationRequest(AsyncModuleRequest):
    """Request async image editing from a presigned source image."""

    model_config = ConfigDict(json_schema_extra={"examples": [VISUALIZE_EXAMPLE]})

    concept_id: str | None = Field(default=None, max_length=64)


class AnalysisRunRequest(AsyncModuleRequest):
    """Request the asynchronous market-to-report pipeline."""

    model_config = ConfigDict(json_schema_extra={"examples": [ANALYSIS_RUN_EXAMPLE]})

    concept_id: str | None = Field(default=None, max_length=64)


class JobStatusResponse(ModuleResponse[Any]):
    """Latest completed/partial/failed async outcome, or accepted/running state."""

    status: Literal["accepted", "running", "completed", "partial", "failed"]
    job_id: str
    job_status: str


class AnalysisResponse(ModuleResponse[Any]):
    """Common analysis result envelope with usage/config/prompt versions."""
