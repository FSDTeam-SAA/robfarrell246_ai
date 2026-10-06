"""Verify YAML defaults load and per-request overrides apply with correct versions."""

import pytest

from src.analysis.config_registry import ConfigRegistry
from src.core.config import PROJECT_ROOT
from src.core.exceptions import ConfigError
from src.models.domain_config_model import ConfigOverrides

CONFIG_DIR = PROJECT_ROOT / "configs" / "visionitforme"


@pytest.fixture(scope="module")
def registry() -> ConfigRegistry:
    return ConfigRegistry.from_directory(CONFIG_DIR)


def test_defaults_load(registry: ConfigRegistry) -> None:
    assert len(registry.defaults.concepts) == 20
    assert registry.defaults.scoring_weights.demographic_match == 25
    assert registry.resolve(None).config_version == registry.base_version


def test_backend_version_label_is_echoed(registry: ConfigRegistry) -> None:
    resolved = registry.resolve(
        ConfigOverrides(version="admin-v7", scoring_weights={"competition": 40})
    )
    assert resolved.config_version == "admin-v7"
    assert resolved.config.scoring_weights.competition == 40
    assert resolved.config.scoring_weights.physical_fit == 20


def test_unlabelled_overrides_get_deterministic_hash_version(registry: ConfigRegistry) -> None:
    overrides = ConfigOverrides(scoring_weights={"competition": 40})
    first = registry.resolve(overrides).config_version
    assert first.startswith(f"{registry.base_version}+ovr.")
    assert registry.resolve(overrides).config_version == first


def test_concept_subset_and_merge(registry: ConfigRegistry) -> None:
    resolved = registry.resolve(
        ConfigOverrides(
            concept_ids=["coffee_shop", "nail_salon"],
            concepts=[{"id": "coffee_shop", "max_sqft": 3000}],
        )
    )
    assert set(resolved.config.concepts) == {"coffee_shop", "nail_salon"}
    assert resolved.config.concepts["coffee_shop"].max_sqft == 3000
    assert resolved.config.concepts["coffee_shop"].min_sqft == 800


@pytest.mark.parametrize(
    "overrides",
    [
        ConfigOverrides(concept_ids=["does_not_exist"]),
        ConfigOverrides(scoring_weights={"competition": -1}),
        ConfigOverrides(concepts=[{"id": "coffee_shop", "min_sqft": 9000}]),
        ConfigOverrides(concepts=[{"id": "brand_new", "name": "Incomplete"}]),
    ],
)
def test_invalid_overrides_raise_config_error(
    registry: ConfigRegistry, overrides: ConfigOverrides
) -> None:
    with pytest.raises(ConfigError):
        registry.resolve(overrides)
