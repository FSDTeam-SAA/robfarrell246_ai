"""Verify the full analysis pipeline hands plain JSON between modules."""

import json
from typing import Any

from src.llm.base import LLMRequest
from src.services.pipeline_service import PipelineService
from src.services.runtime_service import RuntimeService

PROJECT = {
    "address": "100 Main St, Atlanta, GA",
    "sqft": 1800,
    "ceiling_ft": 12,
    "asking_rent_psf": 30,
    "nnn_psf": 8,
    "parking_spaces": 24,
    "signage": True,
    "corner_lot": True,
}

NARRATIVES: dict[str, dict[str, Any]] = {
    "market_summary": {"summary": "Market facts are available."},
    "concept_rationale": {"rationales": {}},
    "fit_explanation": {"strengths": ["Good access."]},
    "cost_drivers": {"drivers": ["The configured profile drives the range."]},
    "space_workflow": {"workflow_notes": ["Keep the bar near the entrance."]},
    "report_narrative": {
        "executive_summary": "The site suits the chosen concept.",
        "market": "Demand is supported.",
        "fit": "Physical fit is strong.",
        "cost": "Costs follow the configured profile.",
        "space_plan": "Zones follow the template.",
        "risks": "Competition is the main risk.",
    },
}


def _narrative(request: LLMRequest) -> dict[str, Any]:
    return NARRATIVES[request.operation]


async def test_pipeline_without_concept_id_picks_top_concept_and_writes_report(
    runtime: RuntimeService,
) -> None:
    runtime.llm.responses = _narrative  # type: ignore[attr-defined]
    outcome = await PipelineService(runtime).run(
        request_id="pipeline-json",
        project=PROJECT,
        project_ref_id=None,
        concept_id=None,
        overrides=None,
    )

    internal = [error for error in outcome.errors if error.code == "internal_error"]
    assert internal == []
    results = outcome.results
    assert isinstance(results["concepts"], list) and results["concepts"]
    assert isinstance(results["concepts"][0], dict)
    chosen = results["concepts"][0]["concept_id"]
    assert results["fit_score"]["concept_id"] == chosen
    # Market runs for the top concept instead of failing for lack of a concept id.
    assert results["market"] is not None
    assert [error for error in outcome.errors if error.module == "market"] == []
    assert results["report"]["executive_summary"]
    json.dumps(outcome.model_dump())
