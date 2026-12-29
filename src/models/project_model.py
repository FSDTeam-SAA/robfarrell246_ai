"""Project input as the AI service understands it; HTTP contracts do not belong here."""

from enum import StrEnum

from pydantic import BaseModel, Field, model_validator


class SpaceCondition(StrEnum):
    """Delivery condition of the space."""

    SHELL = "shell"
    VANILLA_BOX = "vanilla_box"
    SECOND_GEN = "second_gen"


class RunType(StrEnum):
    """Which side of the deal the analysis serves."""

    LANDLORD = "landlord"
    TENANT = "tenant"


class Infrastructure(BaseModel):
    """Existing building infrastructure; None means unknown."""

    has_grease_trap: bool | None = None
    has_hood: bool | None = None
    has_heavy_plumbing: bool | None = None
    electrical_amps: int | None = Field(default=None, ge=0)
    restroom_count: int | None = Field(default=None, ge=0)
    has_sprinkler: bool | None = None


class LandlordWorkItem(BaseModel):
    """Work the landlord delivers, credited against the tenant's build-out."""

    description: str
    amount_usd: float = Field(ge=0)


class Project(BaseModel):
    """Site, space and deal facts for one analysis run."""

    project_id: str | None = None
    address: str | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    state_code: str | None = Field(default=None, min_length=2, max_length=2)
    sqft: float | None = Field(default=None, gt=0)
    ceiling_ft: float | None = Field(default=None, gt=0)
    condition: SpaceCondition | None = None
    infrastructure: Infrastructure = Infrastructure()
    parking_spaces: int | None = Field(default=None, ge=0)
    frontage_ft: float | None = Field(default=None, ge=0)
    corner_lot: bool | None = None
    signage: bool | None = None
    drive_thru: bool | None = None
    asking_rent_psf: float | None = Field(default=None, ge=0)
    nnn_psf: float | None = Field(default=None, ge=0)
    ti_allowance_psf: float | None = Field(default=None, ge=0)
    landlord_work: list[LandlordWorkItem] = []
    tenant_budget_usd: float | None = Field(default=None, ge=0)
    concept_id: str | None = None
    excluded_concept_ids: list[str] = []
    # Concepts the owner named come first, then those of the categories they prefer.
    priority_concept_ids: list[str] = []
    preferred_concept_ids: list[str] = []
    # Free text about the tenant the owner wants; used in wording only, never in scores.
    # Private: only the reply to the owner may use them, never a text that can be shared.
    owner_notes: str | None = None

    @model_validator(mode="after")
    def _lat_lng_together(self) -> "Project":
        if (self.lat is None) != (self.lng is None):
            raise ValueError("lat and lng must be provided together")
        return self
