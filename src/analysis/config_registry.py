"""Load versioned YAML domain defaults and apply per-request overrides; no I/O beyond startup."""

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError as PydanticValidationError

from src.core.exceptions import ConfigError
from src.models.domain_config_model import (
    ConceptDefinition,
    ConfigOverrides,
    DomainConfig,
    ResolvedConfig,
)
from src.utils.dict_utils import deep_merge, stable_hash

MANIFEST_FILE = "manifest.yaml"
CONCEPTS_FILE = "concepts.yaml"
WEIGHTS_FILE = "scoring_weights.yaml"
COST_TABLE_FILE = "cost_table.yaml"
ZONE_TEMPLATES_FILE = "zone_templates.yaml"
PROPERTY_MATCH_FILE = "property_match.yaml"


def _read_yaml(path: Path) -> Any:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"Cannot read config file {path.name}: {exc}") from exc


class ConfigRegistry:
    """Immutable domain defaults plus a resolver that applies request overrides."""

    def __init__(self, defaults: DomainConfig, base_version: str) -> None:
        self._defaults = defaults
        self.base_version = base_version

    @classmethod
    def from_directory(cls, directory: Path) -> "ConfigRegistry":
        """Load and validate every YAML file in the config directory."""
        manifest = _read_yaml(directory / MANIFEST_FILE) or {}
        concepts = (_read_yaml(directory / CONCEPTS_FILE) or {}).get("concepts", [])
        costs = _read_yaml(directory / COST_TABLE_FILE) or {}
        zones = _read_yaml(directory / ZONE_TEMPLATES_FILE) or {}
        raw = {
            "concepts": {item["id"]: item for item in concepts},
            "scoring_weights": _read_yaml(directory / WEIGHTS_FILE),
            "cost_profiles": costs.get("profiles", {}),
            "condition_multipliers": costs.get("condition_multipliers", {}),
            "zone_templates": {
                template_id: {"zones": zone_list}
                for template_id, zone_list in zones.get("templates", {}).items()
            },
            "property_match": _read_yaml(directory / PROPERTY_MATCH_FILE),
        }
        try:
            defaults = DomainConfig.model_validate(raw)
        except (PydanticValidationError, KeyError, TypeError) as exc:
            raise ConfigError(f"Invalid domain config in {directory.name}: {exc}") from exc
        version = manifest.get("config_version")
        if not version:
            raise ConfigError("manifest.yaml must define config_version")
        return cls(defaults, str(version))

    @property
    def defaults(self) -> DomainConfig:
        """Return the unmodified YAML defaults."""
        return self._defaults

    def resolve(self, overrides: ConfigOverrides | None) -> ResolvedConfig:
        """Apply overrides; the version is the backend label or base+hash of the overrides."""
        if overrides is None or not overrides.model_dump(exclude_none=True, exclude={"version"}):
            version = overrides.version if overrides and overrides.version else self.base_version
            return ResolvedConfig(config=self._defaults, config_version=version)
        data = self._defaults.model_dump()
        if overrides.scoring_weights:
            data["scoring_weights"] = deep_merge(data["scoring_weights"], overrides.scoring_weights)
        if overrides.cost_profiles:
            data["cost_profiles"] = deep_merge(data["cost_profiles"], overrides.cost_profiles)
        if overrides.condition_multipliers:
            data["condition_multipliers"] = deep_merge(
                data["condition_multipliers"], overrides.condition_multipliers
            )
        if overrides.zone_templates:
            zone_overrides = {
                template_id: {"zones": zones}
                for template_id, zones in overrides.zone_templates.items()
            }
            data["zone_templates"] = deep_merge(data["zone_templates"], zone_overrides)
        if overrides.property_match:
            data["property_match"] = deep_merge(data["property_match"], overrides.property_match)
        for concept in overrides.concepts or []:
            concept_id = str(concept.get("id", ""))
            base = data["concepts"].get(concept_id, {})
            data["concepts"][concept_id] = deep_merge(base, concept)
        if overrides.concept_ids is not None:
            unknown = sorted(set(overrides.concept_ids) - set(data["concepts"]))
            if unknown:
                raise ConfigError(f"Unknown concept ids in overrides: {', '.join(unknown)}")
            data["concepts"] = {cid: data["concepts"][cid] for cid in overrides.concept_ids}
        try:
            config = DomainConfig.model_validate(data)
        except PydanticValidationError as exc:
            raise ConfigError(f"Invalid config_overrides: {exc.errors()[0]['msg']}") from exc
        dumped = overrides.model_dump(exclude_none=True, exclude={"version"})
        version = overrides.version or f"{self.base_version}+ovr.{stable_hash(dumped)}"
        return ResolvedConfig(config=config, config_version=version)

    def concept(self, resolved: ResolvedConfig, concept_id: str) -> ConceptDefinition:
        """Return a concept from a resolved config or raise ConfigError."""
        try:
            return resolved.config.concepts[concept_id]
        except KeyError as exc:
            raise ConfigError(f"Unknown concept_id '{concept_id}'") from exc
