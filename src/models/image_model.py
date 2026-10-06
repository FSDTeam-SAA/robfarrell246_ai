"""In-memory image payloads; storage and HTTP contracts do not belong here."""

from pydantic import BaseModel, ConfigDict


class ImageBlob(BaseModel):
    """Raw image bytes held only for the lifetime of a request."""

    model_config = ConfigDict(frozen=True)

    data: bytes
    mime_type: str
