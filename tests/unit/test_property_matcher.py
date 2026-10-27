"""Verify deterministic tenant-to-property scoring, tiers, exclusions and reference derivation."""

from typing import Any

import pytest

from src.analysis.config_registry import ConfigRegistry
from src.analysis.property_matcher import (
    PropertyMatcher,
    annual_rent_psf,
    requirements_from_reference,
)
from src.core.config import PROJECT_ROOT
from src.models.domain_config_model import PropertyMatchConfig
from src.models.property_model import PropertyAnalysis, TenantRequirements
from tests.fakes import property_analysis


@pytest.fixture(scope="module")
def config() -> PropertyMatchConfig:
    registry = ConfigRegistry.from_directory(PROJECT_ROOT / "configs" / "visionitforme")
    return registry.defaults.property_match


def analysis(analysis_id: str = "a1", **changes: Any) -> PropertyAnalysis:
    return PropertyAnalysis.model_validate(property_analysis(analysis_id, **changes))


def requirements(**values: Any) -> TenantRequirements:
    return TenantRequirements.model_validate(values)


def test_backend_shape_parses_and_drops_owner_contact() -> None:
    parsed = analysis()
    assert parsed.analysis_id == "a1"
    assert parsed.landlord_id == "6ab76004a655e3bb8a976184"
    assert parsed.systems.electrical.existing_service == "200_amp"
    assert "landlord@example.com" not in parsed.model_dump_json()


def test_fitting_listing_is_a_match_with_strengths(config: PropertyMatchConfig) -> None:
    result = PropertyMatcher().score(
        analysis(),
        requirements(
            business_category="Restaurant",
            locations=["Travis County"],
            min_sqft=3000,
            max_sqft=4000,
            max_rent_psf_year=35,
        ),
        config,
    )
    assert result is not None
    assert result.tier == "match"
    assert result.score == 100.0
    assert set(result.subscores) == {"category", "size", "budget", "location"}
    assert result.gaps == []
    assert result.summary.asking_rent_psf_year == 30


def test_excluded_category_is_dropped(config: PropertyMatchConfig) -> None:
    assert (
        PropertyMatcher().score(analysis(), requirements(business_category="nightlife"), config)
        is None
    )


def test_slightly_oversize_listing_is_only_similar(config: PropertyMatchConfig) -> None:
    result = PropertyMatcher().score(
        analysis(),
        requirements(business_category="fitness", max_sqft=3200, max_rent_psf_year=35),
        config,
    )
    assert result is not None
    assert result.tier == "similar"
    assert 0 < result.subscores["size"] < 100
    assert any("above the requested maximum" in gap for gap in result.gaps)


def test_far_off_listing_falls_below_similar_threshold(config: PropertyMatchConfig) -> None:
    result = PropertyMatcher().score(
        analysis(),
        requirements(locations=["Georgia"], max_sqft=1000, max_rent_psf_year=10),
        config,
    )
    assert result is None


def test_systems_and_move_in_ready_scoring(config: PropertyMatchConfig) -> None:
    result = PropertyMatcher().score(
        analysis(),
        requirements(
            needs_natural_gas=True,
            min_electrical_amps=400,
            needs_sprinklers=True,
            prefer_move_in_ready=True,
        ),
        config,
    )
    assert result is not None
    assert any("upgrade to 400 A" in gap for gap in result.gaps)
    assert any("open building-system work item" in gap for gap in result.gaps)
    assert "Fully sprinklered." in result.strengths
    # gas 1.0, electrical 0.5 (upgrade listed), sprinklers 1.0, 6 work items -> 0.1
    assert result.subscores["systems"] == 65.0


def test_unknown_facts_get_partial_credit(config: PropertyMatchConfig) -> None:
    result = PropertyMatcher().score(
        analysis(space_condition={"ceiling_height_ft": None}),
        requirements(min_ceiling_ft=12),
        config,
    )
    assert result is not None
    assert result.subscores["physical"] == 50.0
    assert result.unknowns == ["Ceiling height not reported."]


@pytest.mark.parametrize(
    ("unit", "rent", "expected", "assumed"),
    [
        ("per_sf_year", 30, 30, False),
        ("per_sf_month", 2.5, 30, False),
        ("per_month", 8575, 30, False),
        (None, 32, 32, True),
        ("mystery", 30, None, False),
    ],
)
def test_rent_units_normalize_to_annual_psf(
    unit: str | None, rent: float, expected: float | None, assumed: bool
) -> None:
    item = analysis(lease_terms={"asking_base_rent": rent, "rent_calculation_unit": unit})
    assert annual_rent_psf(item) == (expected, assumed)


def test_rank_orders_by_score_and_caps_each_tier(config: PropertyMatchConfig) -> None:
    listings = [
        analysis("cheap", lease_terms={"asking_base_rent": 20}),
        analysis("ok", lease_terms={"asking_base_rent": 30}),
        analysis("pricey", lease_terms={"asking_base_rent": 37}),
        analysis(
            "nightlife",
            lease_terms={"preferred_categories": [], "excluded_categories": ["fitness"]},
        ),
    ]
    ranked = PropertyMatcher().rank(
        listings, requirements(business_category="fitness", max_rent_psf_year=33), config, limit=1
    )
    assert [item.analysis_id for item in ranked.matches] == ["cheap"]
    assert [item.analysis_id for item in ranked.similar] == ["pricey"]
    assert ranked.excluded_count == 1


def test_reference_derives_band_and_explicit_fields_win(config: PropertyMatchConfig) -> None:
    explicit = TenantRequirements.model_validate(
        {"max_rent_psf_year": 50, "business_category": "fitness"}
    )
    derived = requirements_from_reference(analysis(), explicit, config)
    assert derived.min_sqft == pytest.approx(2744)
    assert derived.max_sqft == pytest.approx(4116)
    assert derived.max_rent_psf_year == 50
    assert derived.locations == ["Texas / Travis County"]
    assert derived.property_types == ["vacant_space"]
    assert derived.business_category == "fitness"
