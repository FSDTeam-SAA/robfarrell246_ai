"""Backend property analyses and tenant requirements as the AI service understands them."""

from typing import Literal

from pydantic import AliasChoices, BaseModel, ConfigDict, Field, model_validator

_LENIENT = ConfigDict(extra="ignore", populate_by_name=True)


class PropertyInfo(BaseModel):
    """Location and size facts for a listed space."""

    model_config = _LENIENT

    address: str | None = None
    suite_name: str | None = None
    state_county: str | None = None
    property_type: str | None = None
    square_footage_sf: float | None = Field(default=None, ge=0)
    previous_tenant: str | None = None
    previous_use: str | None = None


class SpaceConditionInfo(BaseModel):
    """Delivery condition and physical attributes of the space."""

    model_config = _LENIENT

    current_condition: str | None = None
    ceiling_height_ft: float | None = Field(default=None, ge=0)
    parking_availability: str | None = None
    signage_availability: str | None = None
    zoning_permitted_use: str | None = None


class BuildingSystem(BaseModel):
    """One building system (plumbing, HVAC, electrical, fire protection or gas)."""

    model_config = _LENIENT

    condition: str | None = None
    responsibility: str | None = None
    work_needed: list[str] = []
    requires_additional_plumbing: str | None = None
    existing_units: int | None = None
    additional_capacity_required: str | None = None
    existing_service: str | None = None
    preferred_upgrade: str | None = None
    sprinkler_status: str | None = None
    requires_natural_gas: str | None = None


class BuildingSystems(BaseModel):
    """All building systems reported by the landlord; missing systems are unknown."""

    model_config = _LENIENT

    plumbing: BuildingSystem | None = None
    hvac: BuildingSystem | None = None
    electrical: BuildingSystem | None = None
    fire_protection: BuildingSystem | None = None
    gas: BuildingSystem | None = None

    def all(self) -> list[BuildingSystem]:
        """Return every reported system."""
        systems = (self.plumbing, self.hvac, self.electrical, self.fire_protection, self.gas)
        return [system for system in systems if system is not None]


class LeaseTerms(BaseModel):
    """Landlord's asking deal terms and tenant category preferences."""

    model_config = _LENIENT

    asking_base_rent: float | None = Field(default=None, ge=0)
    rent_calculation_unit: str | None = None
    lease_type: str | None = None
    tenant_improvement_level: str | None = None
    landlord_work_contribution: float | None = Field(default=None, ge=0)
    rentable_square_footage: float | None = Field(default=None, ge=0)
    desired_lease_term: str | None = None
    preferred_categories: list[str] = []
    excluded_categories: list[str] = []
    landlord_notes: str | None = None


class AnalysisPreferences(BaseModel):
    """Landlord's free-text preferences for the analysis."""

    model_config = _LENIENT

    opening_timeline: str | None = None
    preferred_tenant_quality: str | None = None
    business_categories: str | None = None
    ai_instructions: str | None = None


class PropertyAnalysis(BaseModel):
    """One backend property analysis. The owner's name and email are deliberately dropped."""

    model_config = _LENIENT

    analysis_id: str = Field(validation_alias=AliasChoices("_id", "analysis_id", "id"))
    landlord_id: str | None = None
    status: str | None = None
    property: PropertyInfo = PropertyInfo()
    space_condition: SpaceConditionInfo = SpaceConditionInfo()
    systems: BuildingSystems = BuildingSystems()
    lease_terms: LeaseTerms = LeaseTerms()
    analysis_preferences: AnalysisPreferences = AnalysisPreferences()
    created_at: str | None = Field(
        default=None, validation_alias=AliasChoices("createdAt", "created_at")
    )
    updated_at: str | None = Field(
        default=None, validation_alias=AliasChoices("updatedAt", "updated_at")
    )

    @model_validator(mode="before")
    @classmethod
    def _owner_id_only(cls, data: object) -> object:
        """Keep only the owner's id from the backend's populated `user` object."""
        if isinstance(data, dict) and "landlord_id" not in data:
            user = data.get("user")
            owner = user.get("_id") if isinstance(user, dict) else user
            if isinstance(owner, str):
                return {**data, "landlord_id": owner}
        return data


class TenantRequirements(BaseModel):
    """What a prospective tenant needs; every field is optional and unset fields are ignored."""

    business_category: str | None = None
    locations: list[str] = []
    min_sqft: float | None = Field(default=None, ge=0)
    max_sqft: float | None = Field(default=None, ge=0)
    max_rent_psf_year: float | None = Field(default=None, ge=0)
    property_types: list[str] = []
    conditions: list[str] = []
    min_ceiling_ft: float | None = Field(default=None, ge=0)
    needs_parking: bool | None = None
    needs_signage: bool | None = None
    zoning_uses: list[str] = []
    needs_natural_gas: bool | None = None
    min_electrical_amps: int | None = Field(default=None, ge=0)
    needs_sprinklers: bool | None = None
    prefer_move_in_ready: bool | None = None
    lease_types: list[str] = []
    lease_terms: list[str] = []
    opening_timelines: list[str] = []
    min_landlord_contribution_usd: float | None = Field(default=None, ge=0)
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def _size_order(self) -> "TenantRequirements":
        if (
            self.min_sqft is not None
            and self.max_sqft is not None
            and self.min_sqft > self.max_sqft
        ):
            raise ValueError("min_sqft must be less than or equal to max_sqft")
        return self


MatchTier = Literal["match", "similar"]


class PropertySummary(BaseModel):
    """Display facts for a ranked property."""

    address: str | None = None
    suite_name: str | None = None
    state_county: str | None = None
    property_type: str | None = None
    square_footage_sf: float | None = None
    current_condition: str | None = None
    asking_rent_psf_year: float | None = None
    lease_type: str | None = None
    preferred_categories: list[str] = []


class PropertyMatch(BaseModel):
    """One deterministically scored property plus an optional explanatory rationale."""

    analysis_id: str
    status: str | None = None
    tier: MatchTier
    score: float = Field(ge=0, le=100)
    subscores: dict[str, float]
    strengths: list[str] = []
    gaps: list[str] = []
    unknowns: list[str] = []
    summary: PropertySummary
    formula_version: str = "property-match.v1"
    rationale: str | None = None


class PropertyRationale(BaseModel):
    """Why one returned property is a match or only similar."""

    analysis_id: str
    rationale: str


class PropertyMatchNarrativeOutput(BaseModel):
    """Schema-bound rationales for the returned analysis ids.

    A list, because structured output closes every object: a dict with free keys stays empty.
    """

    rationales: list[PropertyRationale] = Field(default_factory=list)


class PropertyMatchResult(BaseModel):
    """Ranked matches, near-miss similar properties, and how many were considered."""

    requirements: TenantRequirements
    reference_analysis_id: str | None = None
    matches: list[PropertyMatch] = []
    similar: list[PropertyMatch] = []
    evaluated_count: int = 0
    excluded_count: int = 0
    skipped_invalid_count: int = 0
    truncated: bool = False
