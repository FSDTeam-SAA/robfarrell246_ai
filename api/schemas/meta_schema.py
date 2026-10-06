"""Meta endpoint contract; taxonomy loading does not belong here."""

from pydantic import BaseModel


class ConceptSummary(BaseModel):
    """A supported concept."""

    id: str
    name: str
    category: str


class MetaResponse(BaseModel):
    """Active versions and the default concept taxonomy."""

    config_version: str
    prompt_version: str
    concepts: list[ConceptSummary]
    competitor_radii_miles: list[float]
    render_variations_default: int
