"""Verify owner preferences, build-out-able gaps and distance-weighted competition."""

import json
from typing import Any

import pytest

from src.analysis.concept_selector import ConceptSelector
from src.analysis.fit_scorer import FitScorer
from src.models.analysis_model import MarketSnapshot
from src.models.geo_model import GeoPoint, PlaceResult
from src.models.project_model import Project
from src.services.pipeline_service import PipelineService
from src.services.runtime_service import RuntimeService
from src.utils.geo_math import miles_between
from tests.unit.test_pipeline_service import NARRATIVES, PROJECT

ORIGIN = GeoPoint(lat=30.0, lng=-97.0)


def select(runtime: RuntimeService, limit: int = 3, **facts: Any) -> list[Any]:
    return ConceptSelector().select(
        project=Project.model_validate({**PROJECT, **facts}),
        config=runtime.config_registry.resolve(None),
        limit=limit,
    )


def rivals(count: int, miles: float) -> MarketSnapshot:
    place = GeoPoint(lat=ORIGIN.lat + miles / 69.1, lng=ORIGIN.lng)
    return MarketSnapshot(
        location=ORIGIN,
        formatted_address="x",
        competitors=[PlaceResult(place_id=str(i), location=place) for i in range(count)],
    )


def competition(runtime: RuntimeService, market: MarketSnapshot) -> float:
    config = runtime.config_registry.resolve(None).config
    return (
        FitScorer()
        .score(
            project=Project.model_validate(PROJECT),
            concept=config.concepts["coffee_shop"],
            weights=config.scoring_weights,
            market=market,
        )
        .subscores["competition"]
    )


def test_named_concepts_come_first_then_preferred_categories(runtime: RuntimeService) -> None:
    by_score = select(runtime, limit=20)
    named, preferred = by_score[-1].concept_id, by_score[-2].concept_id
    ranked = select(runtime, priority_concept_ids=[named], preferred_concept_ids=[preferred, named])
    assert [item.concept_id for item in ranked] == [named, preferred, by_score[0].concept_id]
    assert [item.preferred for item in ranked] == [True, True, False]


def test_an_excluded_concept_stays_out_even_when_preferred(runtime: RuntimeService) -> None:
    ranked = select(
        runtime,
        limit=20,
        preferred_concept_ids=["coffee_shop"],
        excluded_concept_ids=["coffee_shop"],
    )
    assert "coffee_shop" not in {item.concept_id for item in ranked}


def test_missing_kitchen_systems_lower_the_score_but_do_not_rule_out(
    runtime: RuntimeService,
) -> None:
    missing = {"has_grease_trap": False, "has_hood": False, "has_heavy_plumbing": False}

    def pizza(**facts: Any) -> Any:
        found = select(runtime, limit=20, sqft=2000, **facts)
        return next(item for item in found if item.concept_id == "pizza_restaurant")

    assert pizza(infrastructure=missing).score < pizza().score


def test_preferences_explain_what_does_not_fit(runtime: RuntimeService) -> None:
    report = ConceptSelector().preferences(
        project=Project.model_validate(
            {**PROJECT, "sqft": 5629, "preferred_concept_ids": ["fast_casual_restaurant", "nope"]}
        ),
        config=runtime.config_registry.resolve(None),
    )
    assert report is not None
    assert report.requested == ["Fast-Casual Restaurant"]
    assert "5,629" in report.not_fitting[0].reason
    assert (
        ConceptSelector().preferences(
            project=Project.model_validate(PROJECT),
            config=runtime.config_registry.resolve(None),
        )
        is None
    )


def test_near_competitors_count_more_than_far_ones(runtime: RuntimeService) -> None:
    near, middle, far, outside = (
        competition(runtime, rivals(20, miles)) for miles in (0.2, 0.8, 2.5, 4)
    )
    assert 0 < near < middle < far < outside == 100
    assert competition(runtime, rivals(40, 0.2)) < near


def test_miles_between_two_cities() -> None:
    assert miles_between(30.2672, -97.7431, 29.4241, -98.4936) == pytest.approx(73.6, abs=1)


async def test_every_concept_has_a_cost_a_strength_and_a_risk(runtime: RuntimeService) -> None:
    def answer(request: Any) -> dict[str, Any]:
        if request.operation != "concept_rationale":
            return NARRATIVES[request.operation]
        facts = json.loads(request.user_prompt.split("INPUT DATA:")[1])
        assert facts["owner_notes"] == "No late-night uses."
        return {
            "rationales": [
                {
                    "concept_id": item["concept_id"],
                    "rationale": "Suits it.",
                    "strength": "Good parking.",
                    "risk": "Crowded market.",
                }
                for item in facts["candidates"]
            ]
        }

    runtime.llm.responses = answer  # type: ignore[attr-defined]
    outcome = await PipelineService(runtime).run(
        request_id="preferences-1",
        project={
            **PROJECT,
            "preferred_concept_ids": ["fast_casual_restaurant", "coffee_shop"],
            "owner_notes": "No late-night uses.",
        },
        project_ref_id=None,
        concept_id=None,
        overrides=None,
    )
    assert outcome.errors == []
    concepts = outcome.results["concepts"]
    assert concepts[0]["concept_id"] == "coffee_shop"
    assert len(concepts) == 3
    assert all(item["cost"]["concept_id"] == item["concept_id"] for item in concepts)
    assert all(item["fit"]["risks"] for item in concepts[1:])
    assert concepts[0]["cost"] == outcome.results["cost"]
    not_fitting = outcome.results["preferences"]["not_fitting"]
    assert [item["concept_id"] for item in not_fitting] == ["fast_casual_restaurant"]
