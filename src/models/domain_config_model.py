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
    # Businesses mainly of these types are not competitors, even when Google also tags them so.
    excluded_place_types: list[str] = Field(default_factory=list)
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


class CostProfile(BaseModel):
    """Formula inputs for one concept's tenant-improvement cost range."""

    # Plain-language name used in cost explanations.
    label: str = "standard"
    low_per_sqft: float = Field(gt=0)
    high_per_sqft: float = Field(gt=0)

    @model_validator(mode="after")
    def _valid_range(self) -> "CostProfile":
        if self.high_per_sqft < self.low_per_sqft:
            raise ValueError("high_per_sqft must be greater than or equal to low_per_sqft")
        return self


class ZoneDefinition(BaseModel):
    """One named spatial zone expressed as a share of the usable footprint."""

    id: str
    label: str
    ratio: float = Field(gt=0, le=1)


class ZoneTemplate(BaseModel):
    """A treemap-ready set of zones whose ratios cover the full footprint."""

    zones: list[ZoneDefinition] = Field(min_length=1)

    @model_validator(mode="after")
    def _ratios_sum_to_one(self) -> "ZoneTemplate":
        if abs(sum(zone.ratio for zone in self.zones) - 1.0) > 0.001:
            raise ValueError("zone ratios must sum to 1.0")
        return self


class PropertyMatchWeights(BaseModel):
    """Property-match component weights; normalized over the components a request specifies."""

    category: float = Field(ge=0)
    size: float = Field(ge=0)
    budget: float = Field(ge=0)
    location: float = Field(ge=0)
    physical: float = Field(ge=0)
    systems: float = Field(ge=0)
    lease: float = Field(ge=0)

    @model_validator(mode="after")
    def _positive_total(self) -> "PropertyMatchWeights":
        if sum(self.model_dump().values()) <= 0:
            raise ValueError("property match weights must sum to more than zero")
        return self


class PropertyMatchConfig(BaseModel):
    """Weights, tolerances and tier thresholds for tenant-to-property matching."""

    weights: PropertyMatchWeights
    size_tolerance_ratio: float = Field(ge=0, le=1)
    budget_tolerance_ratio: float = Field(ge=0, le=1)
    match_min_score: float = Field(ge=0, le=100)
    similar_min_score: float = Field(ge=0, le=100)
    reference_size_ratio: float = Field(ge=0, le=1)
    reference_budget_ratio: float = Field(ge=0, le=1)
    move_in_ready_penalty_per_item: float = Field(ge=0, le=1)
    unknown_credit: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def _threshold_order(self) -> "PropertyMatchConfig":
        if self.similar_min_score > self.match_min_score:
            raise ValueError("similar_min_score must not exceed match_min_score")
        return self


class DomainConfig(BaseModel):
    """All domain defaults resolved for one request."""

    concepts: dict[str, ConceptDefinition]
    scoring_weights: ScoringWeights
    cost_profiles: dict[str, CostProfile]
    condition_multipliers: dict[str, float]
    zone_templates: dict[str, ZoneTemplate]
    property_match: PropertyMatchConfig

    @model_validator(mode="after")
    def _ids_match_keys(self) -> "DomainConfig":
        for key, concept in self.concepts.items():
            if key != concept.id:
                raise ValueError(f"concept key '{key}' does not match id '{concept.id}'")
            if concept.cost_profile_id not in self.cost_profiles:
                raise ValueError(f"{key}: unknown cost profile '{concept.cost_profile_id}'")
            if concept.zone_template_id not in self.zone_templates:
                raise ValueError(f"{key}: unknown zone template '{concept.zone_template_id}'")
        return self


class ConfigOverrides(BaseModel):
    """Per-request overrides the backend sends from its admin-edited versions."""

    version: str | None = None
    scoring_weights: dict[str, float] | None = None
    concept_ids: list[str] | None = None
    concepts: list[dict[str, object]] | None = None
    cost_profiles: dict[str, dict[str, float]] | None = None
    condition_multipliers: dict[str, float] | None = None
    zone_templates: dict[str, list[dict[str, object]]] | None = None
    property_match: dict[str, object] | None = None


class ResolvedConfig(BaseModel):
    """Domain config after overrides, with the version string to echo."""

    config: DomainConfig
    config_version: str
