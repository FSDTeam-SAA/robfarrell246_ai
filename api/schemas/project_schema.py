"""Project, project-ref and config-override HTTP contracts; domain logic does not belong here."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class InfrastructureSchema(BaseModel):
    """Existing infrastructure; null means unknown."""

    model_config = ConfigDict(extra="forbid")

    has_grease_trap: bool | None = None
    has_hood: bool | None = None
    has_heavy_plumbing: bool | None = None
    electrical_amps: int | None = Field(default=None, ge=0)
    restroom_count: int | None = Field(default=None, ge=0)
    has_sprinkler: bool | None = None


class LandlordWorkItemSchema(BaseModel):
    """Landlord-delivered work credited against build-out."""

    model_config = ConfigDict(extra="forbid")

    description: str = Field(min_length=1, max_length=500)
    amount_usd: float = Field(ge=0)


class ProjectSchema(BaseModel):
    """Inline project data sent by the backend."""

    model_config = ConfigDict(extra="forbid")

    project_id: str | None = Field(default=None, max_length=128)
    address: str | None = Field(default=None, max_length=500)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    state_code: str | None = Field(default=None, min_length=2, max_length=2)
    sqft: float | None = Field(default=None, gt=0)
    ceiling_ft: float | None = Field(default=None, gt=0)
    condition: Literal["shell", "vanilla_box", "second_gen"] | None = None
    infrastructure: InfrastructureSchema = InfrastructureSchema()
    parking_spaces: int | None = Field(default=None, ge=0)
    frontage_ft: float | None = Field(default=None, ge=0)
    corner_lot: bool | None = None
    signage: bool | None = None
    drive_thru: bool | None = None
    asking_rent_psf: float | None = Field(default=None, ge=0, description="Annual base rent $/sf")
    nnn_psf: float | None = Field(default=None, ge=0, description="Annual NNN charges $/sf")
    ti_allowance_psf: float | None = Field(default=None, ge=0)
    landlord_work: list[LandlordWorkItemSchema] = []
    tenant_budget_usd: float | None = Field(default=None, ge=0)
    concept_id: str | None = Field(default=None, max_length=64)
    excluded_concept_ids: list[str] = []
    priority_concept_ids: list[str] = Field(
        default=[],
        max_length=50,
        description="Concepts the owner named; ranked first when they fit",
    )
    preferred_concept_ids: list[str] = Field(
        default=[],
        max_length=50,
        description="Concepts of the owner's preferred categories; ranked before all others",
    )
    owner_notes: str | None = Field(
        default=None,
        max_length=2000,
        description="Owner's wishes; answered in owner_notes_reply only",
    )

    @model_validator(mode="after")
    def _lat_lng_together(self) -> "ProjectSchema":
        if (self.lat is None) != (self.lng is None):
            raise ValueError("lat and lng must be provided together")
        return self


class ProjectRefSchema(BaseModel):
    """Reference to a project the AI service fetches from the backend."""

    model_config = ConfigDict(extra="forbid")

    project_id: str = Field(min_length=1, max_length=128)
    version: str | None = Field(default=None, max_length=64)


class ConfigOverridesSchema(BaseModel):
    """Admin-edited config the backend stores and forwards; applied for this request only."""

    model_config = ConfigDict(extra="forbid")

    version: str | None = Field(
        default=None, max_length=64, description="Label echoed as config_version when set"
    )
    scoring_weights: dict[str, float] | None = None
    concept_ids: list[str] | None = Field(
        default=None, description="Restrict the taxonomy to this subset"
    )
    concepts: list[dict[str, object]] | None = Field(
        default=None, description="Concept definitions to add or merge by id"
    )
    cost_profiles: dict[str, dict[str, float]] | None = Field(
        default=None, description="Per-request cost profile overrides"
    )
    condition_multipliers: dict[str, float] | None = Field(
        default=None, description="Per-request condition multiplier overrides"
    )
    zone_templates: dict[str, list[dict[str, object]]] | None = Field(
        default=None, description="Per-request zone-template overrides"
    )
    property_match: dict[str, object] | None = Field(
        default=None, description="Per-request property-match weights, tolerances and thresholds"
    )
