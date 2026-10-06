"""Typed shapes of the versioned YAML domain config; loading and overrides do not belong here."""

from pydantic import BaseModel, Field, model_validator


class ValueRange(BaseModel):
    """Inclusive numeric band; either end may be open."""

    min: float | None = None
    max: float | None = None


class ConceptRequirements(BaseModel):
    """Infrastructure a concept needs."""

    grease_trap: bool = False
    hood: bool = False
    heavy_plumbing: bool = False
    min_amps: int = Field(default=0, ge=0)
    parking_per_1000sf: float = Field(default=0, ge=0)
    drive_thru: bool = False


class TargetDemographics(BaseModel):
    """Demographic bands a concept performs best in."""

    median_household_income: ValueRange = ValueRange()
    median_age: ValueRange = ValueRange()
    min_population: int | None = Field(default=None, ge=0)


class ConceptBenchmarks(BaseModel):
    """PLACEHOLDER economics used by the fit score."""

    est_sales_psf: float = Field(gt=0)
    target_occupancy_cost_ratio: float = Field(gt=0, lt=1)
    competition_saturation: float = Field(gt=0)


class ConceptDefinition(BaseModel):
    """One tenant concept in the taxonomy."""

    id: str
    name: str
    category: str
    google_place_types: list[str] = Field(min_length=1)
    min_sqft: float = Field(gt=0)
    max_sqft: float = Field(gt=0)
    min_ceiling_ft: float = Field(gt=0)
    requirements: ConceptRequirements = ConceptRequirements()
    target_demographics: TargetDemographics = TargetDemographics()
    benchmarks: ConceptBenchmarks
    cost_profile_id: str
    zone_template_id: str

    @model_validator(mode="after")
    def _size_order(self) -> "ConceptDefinition":
        if self.min_sqft > self.max_sqft:
            raise ValueError(f"{self.id}: min_sqft exceeds max_sqft")
        return self


class ScoringWeights(BaseModel):
    """Fit-score weights; normalized by their sum at scoring time."""

    demographic_match: float = Field(ge=0)
    competition: float = Field(ge=0)
    physical_fit: float = Field(ge=0)
    financial_fit: float = Field(ge=0)
    access_visibility: float = Field(ge=0)

    @model_validator(mode="after")
    def _positive_total(self) -> "ScoringWeights":
        if sum(self.model_dump().values()) <= 0:
            raise ValueError("scoring weights must sum to more than zero")
        return self


class DomainConfig(BaseModel):
    """All domain defaults resolved for one request."""

    concepts: dict[str, ConceptDefinition]
    scoring_weights: ScoringWeights

    @model_validator(mode="after")
    def _ids_match_keys(self) -> "DomainConfig":
        for key, concept in self.concepts.items():
            if key != concept.id:
                raise ValueError(f"concept key '{key}' does not match id '{concept.id}'")
        return self


class ConfigOverrides(BaseModel):
    """Per-request overrides the backend sends from its admin-edited versions."""

    version: str | None = None
    scoring_weights: dict[str, float] | None = None
    concept_ids: list[str] | None = None
    concepts: list[dict[str, object]] | None = None


class ResolvedConfig(BaseModel):
    """Domain config after overrides, with the version string to echo."""

    config: DomainConfig
    config_version: str
