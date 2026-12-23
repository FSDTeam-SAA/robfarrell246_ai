"""Example request bodies shown in the OpenAPI docs; contracts and validation do not belong here."""

# Every body is a complete, runnable request: Swagger UI pre-fills "Try it out" with it.
# The property is a real backend test listing, so the examples exercise the live providers.

from typing import Any

EXAMPLE_ANALYSIS_ID = "6b26c6c34a6d8cb647c26edc"
EXAMPLE_IMAGE_URL = (
    "https://res.cloudinary.com/dlpdumtua/image/upload/v1797703365/property-assets/"
    "6b26c6c34a6d8cb647c26edc-main_photo-3ee3a93fada3.jpg"
)

EXAMPLE_PROJECT: dict[str, Any] = {
    "project_id": EXAMPLE_ANALYSIS_ID,
    "address": "2 Elm St, Woburn, MA 01801",
    "state_code": "MA",
    "sqft": 2408,
    "ceiling_ft": 12,
    "condition": "second_gen",
    "infrastructure": {
        "has_grease_trap": False,
        "has_hood": False,
        "has_heavy_plumbing": True,
        "electrical_amps": 200,
        "restroom_count": 1,
        "has_sprinkler": True,
    },
    "parking_spaces": 20,
    "frontage_ft": 40,
    "corner_lot": True,
    "signage": True,
    "drive_thru": False,
    "asking_rent_psf": 15,
    "nnn_psf": 6,
    "ti_allowance_psf": 20,
    "landlord_work": [
        {"description": "Storefront glazing repair and demising wall", "amount_usd": 15000}
    ],
    "tenant_budget_usd": 250000,
}

EXAMPLE_IMAGE: dict[str, Any] = {
    "url": EXAMPLE_IMAGE_URL,
    "kind": "space_photo",
    "image_id": "main_photo",
}


def _module(request_id: str, **extra: Any) -> dict[str, Any]:
    """Build one module request around the shared example project."""
    return {
        "request_id": request_id,
        "run_type": "landlord",
        "project": EXAMPLE_PROJECT,
        **extra,
    }


MARKET_ANALYZE_EXAMPLE = _module("docs-market-001", concept_id="coffee_shop")
FIT_SCORE_EXAMPLE = _module("docs-fit-score-001", concept_id="coffee_shop")
CONCEPTS_GENERATE_EXAMPLE = _module("docs-concepts-001")
COST_ESTIMATE_EXAMPLE = _module("docs-cost-001", concept_id="coffee_shop")
SPACE_PLAN_EXAMPLE = _module("docs-space-plan-001", concept_id="coffee_shop")
VISUALIZE_EXAMPLE = _module("docs-visualize-001", concept_id="coffee_shop", images=[EXAMPLE_IMAGE])
ANALYSIS_RUN_EXAMPLE = _module("docs-analysis-run-001", concept_id="coffee_shop")

# Facts copied from real outputs of the examples above (market, fit score, cost, space plan).
REPORT_NARRATIVE_EXAMPLE = _module(
    "docs-report-001",
    report_inputs={
        "concept": {"id": "coffee_shop", "name": "Coffee Shop"},
        "market": {
            "formatted_address": "2 Elm St, Woburn, MA 01801, USA",
            "acs_year": 2024,
            "tract": {
                "total_population": 7253,
                "households": 2803,
                "median_household_income": 102531,
                "per_capita_income": 59309,
                "median_age": 39.1,
            },
            "county": {
                "total_population": 1638365,
                "households": 634215,
                "median_household_income": 130847,
                "per_capita_income": 69556,
                "median_age": 38.9,
            },
            "competitor_counts_by_radius": {"0.5_miles": 1, "1_miles": 2, "3_miles": 20},
            "nearest_competitor": {
                "name": "Dunkin'",
                "distance_meters": 901,
                "duration_seconds": 180,
            },
        },
        "fit_score": {
            "concept_id": "coffee_shop",
            "overall_score": 74.5,
            "subscores": {
                "demographic_match": 50,
                "competition": 50,
                "physical_fit": 100,
                "financial_fit": 100,
                "access_visibility": 80,
            },
        },
        "cost": {
            "concept_id": "coffee_shop",
            "low_usd": 69520.8,
            "high_usd": 153319.2,
            "base_low_usd": 132680.8,
            "base_high_usd": 216479.2,
            "credits_usd": 63160,
            "condition_multiplier": 0.58,
        },
        "space_plan": {
            "concept_id": "coffee_shop",
            "total_sqft": 2408,
            "zones": [
                {"label": "Customer area", "sqft": 1011.36},
                {"label": "Counter and bar", "sqft": 433.44},
                {"label": "Prep and back bar", "sqft": 481.6},
                {"label": "Storage", "sqft": 240.8},
                {"label": "Restrooms and circulation", "sqft": 240.8},
            ],
        },
    },
)

PROPERTY_MATCH_EXAMPLE: dict[str, Any] = {
    "request_id": "docs-property-match-001",
    "requirements": {
        "business_category": "restaurants",
        "min_sqft": 1500,
        "max_sqft": 3500,
        "max_rent_psf_year": 50,
        "needs_signage": True,
    },
    "statuses": ["completed"],
    "limit": 5,
    "explain": True,
}
