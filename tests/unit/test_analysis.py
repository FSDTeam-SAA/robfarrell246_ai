"""Verify deterministic analysis and feature-service behavior without live provider calls."""

from types import SimpleNamespace

import pytest

from src.analysis.concept_selector import ConceptSelector
from src.analysis.cost_estimator import CostEstimator
from src.analysis.fit_scorer import FitScorer
from src.analysis.number_validator import validate_narrative_numbers
from src.analysis.space_planner import SpacePlanner
from src.core.exceptions import LLMOutputError
from src.models.project_model import Project
from src.services.concept_service import ConceptService
from src.services.cost_service import CostService
from src.services.fit_score_service import FitScoreService
from src.services.market_service import MarketService
from src.services.report_service import ReportService
from src.services.runtime_service import RuntimeService
from src.services.space_plan_service import SpacePlanService
from tests.fakes import PNG_BYTES


def project(**overrides: object) -> Project:
    values: dict[str, object] = {
        "address": "100 Main St, Atlanta, GA",
        "sqft": 1800,
        "ceiling_ft": 12,
        "concept_id": "coffee_shop",
        "asking_rent_psf": 30,
        "nnn_psf": 8,
        "parking_spaces": 24,
        "signage": True,
        "corner_lot": True,
    }
    values.update(overrides)
    return Project.model_validate(values)


def resolved(runtime: RuntimeService):
    return runtime.config_registry.resolve(None)


def test_fit_scorer_is_deterministic_and_normalizes_weights(runtime: RuntimeService) -> None:
    config = resolved(runtime)
    result = FitScorer().score(
        project=project(),
        concept=config.config.concepts["coffee_shop"],
        weights=config.config.scoring_weights,
    )
    assert result.formula_version == "fit-score.v1"
    assert 0 <= result.overall_score <= 100
    assert sum(result.normalized_weights.values()) == 1
    assert result.subscores["demographic_match"] == 50  # no market facts supplied


def test_selector_hard_filters_and_returns_no_more_than_three(runtime: RuntimeService) -> None:
    config = resolved(runtime)
    selected = ConceptSelector().select(
        project=project(sqft=900, ceiling_ft=9), config=config, limit=3
    )
    assert selected and len(selected) <= 3
    assert all(candidate.concept_id != "quick_service_restaurant" for candidate in selected)


def test_cost_estimator_deducts_ti_and_landlord_work(runtime: RuntimeService) -> None:
    config = resolved(runtime)
    result = CostEstimator().estimate(
        project=project(
            ti_allowance_psf=20,
            landlord_work=[{"description": "HVAC", "amount_usd": 5000}],
        ),
        concept=config.config.concepts["coffee_shop"],
        config=config,
    )
    assert result.credits_usd == 41000
    assert 0 <= result.low_usd <= result.high_usd


def test_space_planner_preserves_total_sqft(runtime: RuntimeService) -> None:
    config = resolved(runtime)
    result = SpacePlanner().plan(
        project=project(), concept=config.config.concepts["coffee_shop"], config=config
    )
    assert sum(zone.sqft for zone in result.zones) == 1800
    assert sum(zone.ratio for zone in result.zones) == 1


async def test_market_service_returns_normalized_snapshot(runtime: RuntimeService) -> None:
    runtime.llm.responses = [{"summary": "The supplied market snapshot is available."}]
    outcome = await MarketService(runtime).run(
        request_id="market-1",
        project=project().model_dump(),
        project_ref_id=None,
        concept_id="coffee_shop",
        overrides=None,
    )
    assert outcome.status == "completed"
    assert outcome.results.summary == "The supplied market snapshot is available."
    assert set(outcome.results.competitor_counts_by_radius) == {
        "0.5_miles",
        "1_miles",
        "3_miles",
    }


async def test_fit_concepts_cost_space_and_report_services(runtime: RuntimeService) -> None:
    runtime.llm.responses = [
        {
            "strengths": ["Good site facts."],
            "weaknesses": [],
            "risks": [],
            "reasons": ["Score is supplied."],
        },
        {"rationales": [{"concept_id": "coffee_shop", "rationale": "Fits the supplied facts."}]},
        {"drivers": ["The configured profile drives the range."]},
        {"workflow_notes": ["Validate dimensions with a designer."]},
        {
            "executive_summary": "Facts are supplied.",
            "market": "Market facts are supplied.",
            "fit": "Fit facts are supplied.",
            "cost": "Cost facts are supplied.",
            "space_plan": "Space facts are supplied.",
            "risks": "Risks require review.",
        },
    ]
    common = {
        "request_id": "sync-1",
        "project": project().model_dump(),
        "project_ref_id": None,
        "overrides": None,
    }
    fit = await FitScoreService(runtime).run(
        **common, concept_id="coffee_shop", market_snapshot=None
    )
    concepts = await ConceptService(runtime).run(**common, market_snapshot=None)
    cost = await CostService(runtime).run(**common, concept_id="coffee_shop")
    space = await SpacePlanService(runtime).run(
        **common,
        concept_id="coffee_shop",
        images=[],
    )
    report = await ReportService(runtime).run(
        **common,
        report_inputs={
            "fit": fit.results.model_dump(),
            "cost": cost.results.model_dump(),
        },
    )
    assert (
        fit.status == concepts.status == cost.status == space.status == report.status == "completed"
    )
    assert len(concepts.results) <= 3
    assert cost.results.low_usd <= cost.results.high_usd
    assert space.results.floor_plan_confidence == "not_requested"


async def test_report_rejects_invented_numbers_with_safe_fallback(runtime: RuntimeService) -> None:
    invalid = {
        "executive_summary": "There are 999 competitors.",
        "market": "Market facts.",
        "fit": "Fit facts.",
        "cost": "Cost facts.",
        "space_plan": "Space facts.",
        "risks": "Risk facts.",
    }
    runtime.llm.responses = [invalid, invalid]
    outcome = await ReportService(runtime).run(
        request_id="report-1",
        project=project().model_dump(),
        project_ref_id=None,
        report_inputs={"competitors": 3},
        overrides=None,
    )
    assert outcome.status == "partial"
    assert outcome.results.executive_summary.startswith("Narrative unavailable")


def test_number_guard_compares_amounts_not_spelling() -> None:
    allowed = {"262500.0", "0.25", "1441"}
    validate_narrative_numbers(["$262,500 for 1,441 people", {"weight": "25%"}], allowed)
    with pytest.raises(LLMOutputError):
        validate_narrative_numbers("$262,501", allowed)


async def test_space_plan_floor_plan_observations_are_low_confidence(
    runtime: RuntimeService,
) -> None:
    """Floor-plan vision is optional, input-backed, and never represented as high confidence."""
    from src.models.image_model import ImageBlob

    async def download_image(_: str) -> ImageBlob:
        return ImageBlob(data=PNG_BYTES, mime_type="image/png")

    runtime.presigned = SimpleNamespace(download_image=download_image)
    runtime.llm.responses = [
        {
            "workflow_notes": ["Verify final conditions with a licensed designer."],
            "floor_plan_notes": ["Image observation is advisory only."],
        }
    ]
    outcome = await SpacePlanService(runtime).run(
        request_id="space-floor-plan",
        project=project().model_dump(),
        project_ref_id=None,
        concept_id="coffee_shop",
        images=[{"kind": "floor_plan", "url": "https://files.test/floor-plan.png"}],
        overrides=None,
    )
    assert outcome.status == "completed"
    assert outcome.results.floor_plan_confidence == "low"
    assert outcome.results.floor_plan_notes == ["Image observation is advisory only."]
