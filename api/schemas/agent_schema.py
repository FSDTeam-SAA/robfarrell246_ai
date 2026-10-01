"""Agent HTTP contracts; tools and graph state do not belong here."""

from pydantic import BaseModel, Field


class AgentRunRequest(BaseModel):
    """Input contract for an agent execution."""

    task: str = Field(min_length=1)


class AgentRunResponse(BaseModel):
    """Output contract for an agent execution."""

    result: str
