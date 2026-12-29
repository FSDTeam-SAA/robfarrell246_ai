"""Verify owner preferences, build-out-able gaps and distance-weighted competition."""

import json
from typing import Any

import pytest

from src.analysis.concept_selector import ConceptSelector
from src.analysis.fit_scorer import FitScorer
from src.models.analysis_model import MarketSnapshot
from src.models.geo_model import GeoPoint, PlaceResult
from src.models.project_model import Project
from src.services.fit_score_service import FitScoreService, explanation_facts
from src.services.pipeline_service import PipelineService
from src.services.runtime_service import RuntimeService
from src.utils.geo_math import miles_between
from tests.fakes import FakePOI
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
        if request.operation == "owner_notes_reply":
            assert "No late-night uses." in request.user_prompt
            return {"reply": "None of the three concepts is a late-night use."}
        # Every other text can end up in a shared report.
        assert "late-night" not in request.user_prompt
        if request.operation != "concept_rationale":
            return NARRATIVES[request.operation]
        facts = json.loads(request.user_prompt.split("INPUT DATA:")[1])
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
            "sqft": 1700,
            "preferred_concept_ids": ["fast_casual_restaurant", "coffee_shop"],
            "owner_notes": "No late-night uses.",
        },
        project_ref_id=None,
        concept_id=None,
        overrides=None,
    )
    assert outcome.errors == []
    assert "late-night" in outcome.results["owner_notes_reply"]
    concepts = outcome.results["concepts"]
    assert concepts[0]["concept_id"] == "coffee_shop"
    assert len(concepts) == 3
    assert all(item["cost"]["concept_id"] == item["concept_id"] for item in concepts)
    assert all(item["fit"]["risks"] for item in concepts[1:])
    assert concepts[0]["cost"] == outcome.results["cost"]
    not_fitting = outcome.results["preferences"]["not_fitting"]
    assert [item["concept_id"] for item in not_fitting] == ["fast_casual_restaurant"]


def test_requested_concepts_that_fit_but_are_not_recommended_get_a_reason(
    runtime: RuntimeService,
) -> None:
    def also_fit(**wishes: Any) -> dict[str, str]:
        project = Project.model_validate({**PROJECT, "sqft": 1400, **wishes})
        config = runtime.config_registry.resolve(None)
        top = ConceptSelector().select(project=project, config=config, limit=3)
        found = ConceptSelector().also_fit(
            project=project, config=config, recommended_ids=[item.concept_id for item in top]
        )
        return {item.concept_id: item.reason for item in found}

    named = ["coffee_shop", "bakery_dessert", "apparel_boutique"]
    restaurants = ["pizza_restaurant", "full_service_restaurant"]
    after_named = also_fit(priority_concept_ids=named, preferred_concept_ids=restaurants)
    # The full-service restaurant does not fit 1,400 sq ft, so it is explained elsewhere.
    assert list(after_named) == ["pizza_restaurant"]
    assert "you named" in after_named["pizza_restaurant"]
    by_score = also_fit(preferred_concept_ids=[*named, "pizza_restaurant"])
    assert len(by_score) == 1 and "scored higher" in next(iter(by_score.values()))
    assert also_fit() == {}


def test_the_fit_explanation_sees_the_competitors_of_its_own_concept(
    runtime: RuntimeService,
) -> None:
    config = runtime.config_registry.resolve(None).config
    market = rivals(12, 0.5)
    for index, place in enumerate(market.competitors):
        place.name = f"Shop {index}"
    market.competitor_counts_by_radius = {"3_miles": 12}
    score = FitScorer().score(
        project=Project.model_validate(PROJECT),
        concept=config.concepts["coffee_shop"],
        weights=config.scoring_weights,
        market=market,
    )
    market.competitor_concept_id = "coffee_shop"
    facts: Any = explanation_facts(score, market)
    assert facts["competitors"]["counts_by_radius"] == {"3_miles": 12}
    assert len(facts["competitors"]["nearest"]) == 8
    assert facts["competitors"]["nearest"][0] == {"name": "Shop 0", "miles": 0.5}
    market.competitor_concept_id = "nail_salon"
    facts = explanation_facts(score, market)
    assert "competitors" not in facts
    assert facts["not_known"] == ["demographic_match", "competition"]


async def test_a_single_concept_is_scored_against_its_own_competitors(
    runtime: RuntimeService,
) -> None:
    runtime.llm.responses = lambda request: NARRATIVES[request.operation]  # type: ignore[attr-defined]
    near, far = rivals(6, 0.3).competitors, rivals(9, 2).competitors
    runtime.poi = FakePOI([*near, *far])
    market = rivals(1, 0.2)
    market.competitor_concept_id = "coffee_shop"
    outcome = await FitScoreService(runtime).run(
        request_id="single-1",
        project=PROJECT,
        project_ref_id=None,
        concept_id="pizza_restaurant",
        market_snapshot=market.model_dump(),
        overrides=None,
    )
    assert outcome.errors == []
    assert outcome.results.subscores["competition"] not in (50, competition(runtime, market))
    pizza = runtime.config_registry.resolve(None).config.concepts["pizza_restaurant"]
    assert [call[0] for call in runtime.poi.calls] == [pizza.google_place_types]
    prompt = runtime.llm.requests[-1].user_prompt  # type: ignore[attr-defined]
    facts = json.loads(prompt.split("INPUT DATA:")[1])
    counts = facts["competitors"]["counts_by_radius"]
    assert counts == {"0.5 miles": 6, "1 miles": 6, "3 miles": 15}


def test_a_space_just_outside_the_usual_size_is_allowed_with_a_note(
    runtime: RuntimeService,
) -> None:
    coffee = runtime.config_registry.resolve(None).config.concepts["coffee_shop"]

    def coffee_in(sqft: float) -> bool:
        return "coffee_shop" in {item.concept_id for item in select(runtime, limit=20, sqft=sqft)}

    assert coffee_in(2656) and not coffee_in(2800)
    slightly_large = Project.model_validate({**PROJECT, "sqft": 2656})
    note = ConceptSelector.size_note(slightly_large, coffee)
    assert note and "larger than usual" in note and "2,500" in note
    assert note in ConceptSelector.requirement_gaps(slightly_large, coffee)
    assert ConceptSelector.size_note(Project.model_validate(PROJECT), coffee) is None


def test_zones_of_a_store_match_its_business(runtime: RuntimeService) -> None:
    config = runtime.config_registry.resolve(None).config
    for concept in config.concepts.values():
        zones = {zone.id for zone in config.zone_templates[concept.zone_template_id].zones}
        assert ("fitting_service" in zones) == (concept.id == "apparel_boutique")
