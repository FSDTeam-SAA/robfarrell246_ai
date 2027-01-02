"""Typed deterministic and narrative outputs for the VisionItForMe analysis modules."""

from typing import Literal

from pydantic import BaseModel, Field

from src.models.geo_model import DemographicsResult, GeoPoint, PlaceResult, RouteResult


class MarketSnapshot(BaseModel):
    """Normalized market facts; every market narrative is grounded exclusively in this model."""

    location: GeoPoint
    formatted_address: str
    # Concept whose competitors were searched; "" when none were, None when the caller did not say.
    competitor_concept_id: str | None = None
    demographics: DemographicsResult | None = None
    competitors: list[PlaceResult] = Field(default_factory=list)
    routes: list[RouteResult] = Field(default_factory=list)
    competitor_counts_by_radius: dict[str, int] = Field(default_factory=dict)
    # Most results one search returns: a count this high means "at least this many".
    competitor_count_limit: int | None = None
    summary: str | None = None


class FitScoreResult(BaseModel):
    """Deterministic weighted fit score and its documented components."""

    concept_id: str
    overall_score: float = Field(ge=0, le=100)
    subscores: dict[str, float]
    normalized_weights: dict[str, float]
    formula_version: str = "fit-score.v2"
    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)


class CostEstimateResult(BaseModel):
    """Formula-based tenant-improvement estimate after explicit credits."""

    concept_id: str
    low_usd: float = Field(ge=0)
    high_usd: float = Field(ge=0)
    base_low_usd: float = Field(ge=0)
    base_high_usd: float = Field(ge=0)
    credits_usd: float = Field(ge=0)
    condition_multiplier: float = Field(gt=0)
    drivers: list[str] = Field(default_factory=list)


class ConceptRecommendation(BaseModel):
    """One deterministically selected concept plus an optional explanatory rationale."""

    concept_id: str
    name: str
    score: float = Field(ge=0, le=100)
    fit: FitScoreResult
    rationale: str | None = None
    # The owner asked for this concept or its category.
    preferred: bool = False
    # Set when the space is a little outside the usual size of this concept.
    size_note: str | None = None
    cost: CostEstimateResult | None = None


class ConceptRejection(BaseModel):
    """A concept the owner asked for that is not recommended, and why."""

    concept_id: str
    name: str
    reason: str


class ConceptPreferences(BaseModel):
    """How the ranking answered the owner's preferences."""

    requested: list[str]
    not_fitting: list[ConceptRejection] = Field(default_factory=list)
    # Requested concepts that fit but are not among the recommended ones.
    also_fit: list[ConceptRejection] = Field(default_factory=list)


class ZoneAllocation(BaseModel):
    """Treemap-ready space allocation for a single named zone."""

    id: str
    label: str
    sqft: float = Field(ge=0)
    ratio: float = Field(gt=0, le=1)


class SpacePlanResult(BaseModel):
    """Zone plan plus explicitly low-confidence optional floor-plan observations."""

    concept_id: str
    template_id: str
    total_sqft: float = Field(gt=0)
    zones: list[ZoneAllocation]
    workflow_notes: list[str] = Field(default_factory=list)
    floor_plan_notes: list[str] = Field(default_factory=list)
    floor_plan_confidence: Literal["not_requested", "low"] = "not_requested"


class ReportNarrative(BaseModel):
    """Structured narrative sections whose numeric references must be source-validated."""

    executive_summary: str
    market: str
    fit: str
    cost: str
    space_plan: str
    risks: str


class OwnerNotesReply(BaseModel):
    """Answer to the owner's notes, kept apart from every text that can be shared."""

    reply: str


class VisualizationResult(BaseModel):
    """Async visualization output, including the required concept label."""

    label: Literal["AI concept visualization"] = "AI concept visualization"
    images_base64: list[str] = Field(default_factory=list)
    uploaded_count: int = Field(default=0, ge=0)
    architecture_description: str
    # For each picture, the position in the request's images[] of the photo it was made from.
    image_sources: list[int] = Field(default_factory=list)


class MarketNarrativeOutput(BaseModel):
    """Schema-bound Claude output for a market snapshot only."""

    summary: str


class FitNarrativeOutput(BaseModel):
    """Schema-bound explanation that cannot replace deterministic fit values."""

    strengths: list[str] = Field(default_factory=list)
    weaknesses: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)


class ConceptRationale(BaseModel):
    """Why one candidate suits the space, with its main strength and risk."""

    concept_id: str
    rationale: str
    strength: str = ""
    risk: str = ""


class ConceptNarrativeOutput(BaseModel):
    """Schema-bound rationales for allowed candidate IDs.

    A list, because structured output closes every object: a dict with free keys stays empty.
    """

    rationales: list[ConceptRationale] = Field(default_factory=list)


class CostNarrativeOutput(BaseModel):
    """Schema-bound explanation for a deterministic cost range."""

    drivers: list[str] = Field(default_factory=list)


class SpaceNarrativeOutput(BaseModel):
    """Schema-bound workflow notes for a deterministic space plan."""

    workflow_notes: list[str] = Field(default_factory=list)
    floor_plan_notes: list[str] = Field(default_factory=list)


class VisualizationNarrativeOutput(BaseModel):
    """Schema-bound plan for one photo, used as the image-edit prompt input."""

    view: Literal["interior", "exterior"]
    # Every visible door and window, so the edit can state how many there are.
    doors: list[str]
    windows: list[str]
    fixed_elements: list[str]
    # The model sometimes leaves this empty; that plan must be asked for again, not rendered.
    edit_prompt: str = Field(min_length=10)
    architecture_description: str
