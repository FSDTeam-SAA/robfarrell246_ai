"""Verify the full analysis pipeline hands plain JSON between modules."""

import asyncio
import json
from collections.abc import Sequence
from typing import Any

import pytest

from src.analysis.concept_selector import ConceptSelector
from src.core.exceptions import UnsafeUrlError
from src.llm.base import LLMRequest
from src.models.geo_model import GeoPoint, PlaceResult
from src.models.project_model import Project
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
    "concept_rationale": {"rationales": []},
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
    assert results["concepts"][0]["fit"]["strengths"] == ["Good access."]
    # Market runs for the top concept instead of failing for lack of a concept id.
    assert results["market"] is not None
    assert [error for error in outcome.errors if error.module == "market"] == []
    assert results["report"]["executive_summary"]
    json.dumps(outcome.model_dump())
    # Every part arrives, market included, although no concept was requested.
    assert outcome.errors == []
    assert outcome.status == "completed"
    assert all(results[name] for name in ("market", "fit_score", "cost", "space_plan", "report"))


async def test_pipeline_scores_every_concept_against_its_own_competitors(
    runtime: RuntimeService,
) -> None:
    runtime.llm.responses = _narrative  # type: ignore[attr-defined]
    first = ConceptSelector().select(
        project=Project.model_validate(PROJECT), config=runtime.config_registry.resolve(None)
    )[0]
    crowded = runtime.config_registry.resolve(None).config.concepts[first.concept_id]
    searched: list[list[str]] = []

    async def search(
        point: GeoPoint,
        included_types: list[str],
        radius_meters: float,
        max_results: int = 20,
        excluded_types: Sequence[str] = (),
    ) -> list[PlaceResult]:
        searched.append(included_types)
        if included_types != crowded.google_place_types:
            return []
        return [PlaceResult(place_id=str(i), name="Rival", location=point) for i in range(20)]

    runtime.poi.search_nearby = search  # type: ignore[method-assign]
    outcome = await PipelineService(runtime).run(
        request_id="pipeline-competitors",
        project=PROJECT,
        project_ref_id=None,
        concept_id=None,
        overrides=None,
    )

    results = outcome.results
    chosen = results["concepts"][0]
    scores = {
        item["concept_id"]: item["fit"]["subscores"]["competition"] for item in results["concepts"]
    }
    assert scores.pop(first.concept_id, 0) < 50
    assert set(scores.values()) == {100}
    assert chosen["concept_id"] != first.concept_id
    # The competitors shown and the final score belong to the concept that was chosen.
    assert results["market"]["competitor_concept_id"] == chosen["concept_id"]
    assert results["market"]["competitors"] == []
    assert results["fit_score"]["overall_score"] == chosen["score"]


async def test_pipeline_fails_with_a_reason_when_no_concept_fits(
    runtime: RuntimeService,
) -> None:
    runtime.llm.responses = _narrative  # type: ignore[attr-defined]
    outcome = await PipelineService(runtime).run(
        request_id="pipeline-too-small",
        project={**PROJECT, "sqft": 48},
        project_ref_id=None,
        concept_id=None,
        overrides=None,
    )

    assert outcome.status == "failed"
    assert outcome.results is None
    assert outcome.usage == []
    assert [error.module for error in outcome.errors] == ["concepts"]
    assert "48 sq ft" in outcome.errors[0].message


async def _finished_job(runtime: RuntimeService, job_id: str) -> dict[str, Any]:
    for _ in range(200):
        job = runtime.jobs.get(job_id)
        if job.status not in ("accepted", "running"):
            return job.result or {}
        await asyncio.sleep(0.01)
    raise AssertionError("job did not finish")


async def test_job_without_callback_keeps_the_result_for_polling(
    runtime: RuntimeService,
) -> None:
    runtime.llm.responses = _narrative  # type: ignore[attr-defined]
    job_id = PipelineService(runtime).submit(
        request_id="pipeline-poll-only",
        project=PROJECT,
        project_ref_id=None,
        concept_id="coffee_shop",
        callback_url=None,
        overrides=None,
    )

    result = await _finished_job(runtime, job_id)
    assert result["status"] == "completed"
    assert result["job_id"] == job_id
    assert result["errors"] == []
    assert result["results"]["report"]["executive_summary"]


async def test_job_with_a_callback_still_validates_the_callback_host(
    runtime: RuntimeService,
) -> None:
    with pytest.raises(UnsafeUrlError):
        PipelineService(runtime).submit(
            request_id="pipeline-bad-callback",
            project=PROJECT,
            project_ref_id=None,
            concept_id="coffee_shop",
            callback_url="https://attacker.example/callback",
            overrides=None,
        )
