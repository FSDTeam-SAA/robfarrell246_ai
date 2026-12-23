"""HTTP contracts for tenant-to-property matching; scoring logic does not belong here."""

from pydantic import BaseModel, ConfigDict, Field, model_validator

from api.schemas.common_schema import REQUEST_ID_PATTERN
from api.schemas.example_schema import PROPERTY_MATCH_EXAMPLE
from api.schemas.project_schema import ConfigOverridesSchema

ANALYSIS_ID_PATTERN = r"^[A-Za-z0-9_\-]+$"


class TenantRequirementsSchema(BaseModel):
    """What the tenant needs. Unset fields are ignored; list fields are any-of."""

    model_config = ConfigDict(extra="forbid")

    business_category: str | None = Field(
        default=None, max_length=64, description="e.g. restaurants, fitness, medical_wellness"
    )
    locations: list[str] = Field(
        default=[], max_length=20, description="Any-of terms matched in address/state_county"
    )
    min_sqft: float | None = Field(default=None, ge=0)
    max_sqft: float | None = Field(default=None, ge=0)
    max_rent_psf_year: float | None = Field(
        default=None, ge=0, description="Maximum asking base rent in $/SF/year"
    )
    property_types: list[str] = Field(default=[], max_length=20)
    conditions: list[str] = Field(
        default=[], max_length=20, description="Accepted current_condition values"
    )
    min_ceiling_ft: float | None = Field(default=None, ge=0)
    needs_parking: bool | None = None
    needs_signage: bool | None = None
    zoning_uses: list[str] = Field(default=[], max_length=20)
    needs_natural_gas: bool | None = None
    min_electrical_amps: int | None = Field(default=None, ge=0)
    needs_sprinklers: bool | None = None
    prefer_move_in_ready: bool | None = Field(
        default=None, description="Penalize open building-system work items"
    )
    lease_types: list[str] = Field(default=[], max_length=20)
    lease_terms: list[str] = Field(default=[], max_length=20)
    opening_timelines: list[str] = Field(default=[], max_length=20)
    min_landlord_contribution_usd: float | None = Field(default=None, ge=0)
    notes: str | None = Field(
        default=None, max_length=2000, description="Free text passed only to the rationale"
    )


class PropertyMatchRequest(BaseModel):
    """Match backend property analyses to requirements, a reference listing, or both."""

    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"examples": [PROPERTY_MATCH_EXAMPLE]}
    )

    request_id: str = Field(min_length=1, max_length=128, pattern=REQUEST_ID_PATTERN)
    requirements: TenantRequirementsSchema = TenantRequirementsSchema()
    reference_analysis_id: str | None = Field(
        default=None,
        max_length=64,
        pattern=ANALYSIS_ID_PATTERN,
        description=(
            "Find listings similar to this one; explicit requirements override it. "
            "Must be the _id of an existing backend property analysis (24 hex characters); "
            "leave it out to match by requirements only."
        ),
    )
    statuses: list[str] | None = Field(
        default=None, max_length=10, description="Only consider these statuses, e.g. completed"
    )
    limit: int = Field(default=10, ge=1, le=50, description="Maximum results per tier")
    explain: bool = Field(default=True, description="Add Claude rationales to returned items")
    config_overrides: ConfigOverridesSchema | None = None

    @model_validator(mode="after")
    def _something_to_match(self) -> "PropertyMatchRequest":
        if self.reference_analysis_id is None and not self.requirements.model_fields_set - {
            "notes"
        }:
            raise ValueError("send requirements, reference_analysis_id, or both")
        return self
