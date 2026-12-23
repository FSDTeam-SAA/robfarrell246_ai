"""FastAPI dependency providers; only API, services, and core imports belong here."""

import hmac

from fastapi import Request
from fastapi.security import APIKeyHeader

from src.core.exceptions import AuthError
from src.services.concept_service import ConceptService
from src.services.cost_service import CostService
from src.services.fit_score_service import FitScoreService
from src.services.health_service import HealthService
from src.services.market_service import MarketService
from src.services.meta_service import MetaService
from src.services.pipeline_service import PipelineService
from src.services.property_match_service import PropertyMatchService
from src.services.report_service import ReportService
from src.services.runtime_service import RuntimeService
from src.services.space_plan_service import SpacePlanService
from src.services.visualization_service import VisualizationService

# Documents the header for OpenAPI (the docs "Authorize" button). It never rejects a request:
# InternalAuthMiddleware is the single place that enforces the secret.
internal_secret_header = APIKeyHeader(
    name="X-Internal-Secret",
    scheme_name="InternalSecret",
    description="Shared service secret (AI_SERVICE_INTERNAL_SECRET).",
    auto_error=False,
)


def get_runtime(request: Request) -> RuntimeService:
    """Return the process-wide runtime created at startup."""
    return request.app.state.runtime


def require_internal_secret(request: Request) -> None:
    """Protect sensitive public-path variants such as paid deep health checks."""
    expected = get_runtime(request).settings.ai_service_internal_secret.get_secret_value().encode()
    supplied = request.headers.get("X-Internal-Secret", "").encode()
    if not expected or not hmac.compare_digest(expected, supplied):
        raise AuthError("Missing or invalid X-Internal-Secret.")


def get_health_service(request: Request) -> HealthService:
    """Provide the health service."""
    return HealthService(get_runtime(request))


def get_meta_service(request: Request) -> MetaService:
    """Provide the meta service."""
    return MetaService(get_runtime(request))


def get_market_service(request: Request) -> MarketService:
    """Provide market analysis orchestration."""
    return MarketService(get_runtime(request))


def get_fit_score_service(request: Request) -> FitScoreService:
    """Provide deterministic fit-score orchestration."""
    return FitScoreService(get_runtime(request))


def get_concept_service(request: Request) -> ConceptService:
    """Provide concept generation orchestration."""
    return ConceptService(get_runtime(request))


def get_cost_service(request: Request) -> CostService:
    """Provide cost-estimate orchestration."""
    return CostService(get_runtime(request))


def get_space_plan_service(request: Request) -> SpacePlanService:
    """Provide space-plan orchestration."""
    return SpacePlanService(get_runtime(request))


def get_report_service(request: Request) -> ReportService:
    """Provide report-narrative orchestration."""
    return ReportService(get_runtime(request))


def get_visualization_service(request: Request) -> VisualizationService:
    """Provide async visualization orchestration."""
    return VisualizationService(get_runtime(request))


def get_pipeline_service(request: Request) -> PipelineService:
    """Provide full asynchronous analysis orchestration."""
    return PipelineService(get_runtime(request))


def get_property_match_service(request: Request) -> PropertyMatchService:
    """Provide tenant-to-property matching orchestration."""
    return PropertyMatchService(get_runtime(request))
