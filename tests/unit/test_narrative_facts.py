"""Verify the reader-friendly facts that prompts receive."""

import json

from src.analysis.narrative_facts import plain_facts


def test_scores_money_and_shares_read_like_the_dashboard() -> None:
    facts = plain_facts(
        {
            "concept_id": "apparel_boutique",
            "overall_score": 84.5,
            "subscores": {"access_visibility": 67.36},
            "normalized_weights": {"access_visibility": 0.15},
            "low_usd": 84726.4,
            "condition_multiplier": 0.58,
            "formula_version": "fit-score.v2",
            "zones": [{"label": "Sales floor", "sqft": 1806.08, "ratio": 0.68}],
            "drivers": ["2,656 sq ft at retail_light cost"],
        }
    )
    assert facts == {
        "concept_id": "apparel boutique",
        "overall_score": 85,
        "subscores": {"access visibility": 67},
        "weights": {"access visibility": "15%"},
        "low_usd": "$84,726",
        "share_of_full_build_out_cost": "58%",
        "zones": [{"label": "Sales floor", "sqft": 1806, "share": "68%"}],
        "drivers": ["2,656 sq ft at retail light cost"],
    }


def test_ids_are_kept_when_the_answer_must_return_them() -> None:
    candidate = {"candidates": [{"concept_id": "coffee_shop", "score": 79.2}]}
    assert plain_facts(candidate, keep_ids=True) == {
        "candidates": [{"concept_id": "coffee_shop", "score": 79}]
    }


def test_market_lists_names_with_miles_and_minutes() -> None:
    place = {"place_id": "secret", "name": "Shop", "location": {"lat": 30.01, "lng": -97.0}}
    facts = plain_facts(
        {
            "location": {"lat": 30.0, "lng": -97.0},
            "competitors": [place],
            "routes": [
                {"destination_index": 0, "duration_seconds": 149, "distance_meters": 845},
                {"destination_index": 0, "duration_seconds": None, "ok": False},
            ],
            "competitor_counts_by_radius": {"0.5_miles": 1},
        }
    )
    assert facts["competitors"] == [{"name": "Shop", "miles": 0.7}]
    assert facts["drive_times"] == [{"name": "Shop", "minutes": 2, "miles": 0.5}]
    assert facts["competitor_counts_by_radius"] == {"0.5 miles": 1}
    assert "secret" not in json.dumps(facts)
