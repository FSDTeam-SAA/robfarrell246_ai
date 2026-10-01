"""Reusable HTTP primitives; feature-specific API contracts do not belong here."""

from pydantic import BaseModel


class MessageResponse(BaseModel):
    """Simple standard message contract."""

    message: str
