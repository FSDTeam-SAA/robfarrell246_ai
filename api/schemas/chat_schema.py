"""Chat request and response HTTP contracts; business state does not belong here."""

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    """Input contract for a chat reply."""

    message: str = Field(min_length=1)


class ChatResponse(BaseModel):
    """Output contract for a chat reply."""

    message: str
