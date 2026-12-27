"""Provider-neutral LLM and image-model contracts; concrete SDK integration belongs in providers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from src.models.image_model import ImageBlob


@dataclass(frozen=True)
class LLMRequest:
    """One structured-output call.

    `system_prompts` are static, versioned blocks (cache-friendly, in order); everything
    request-specific goes in `user_prompt` and `images`.
    """

    operation: str
    system_prompts: list[str]
    user_prompt: str
    json_schema: dict[str, Any]
    images: list[ImageBlob] = field(default_factory=list)
    max_tokens: int | None = None


@dataclass(frozen=True)
class LLMResponse:
    """Parsed JSON produced by the model (not yet validated against a domain schema)."""

    data: dict[str, Any]
    model: str


class LLMProvider(ABC):
    """Text and vision reasoning that returns JSON matching a schema."""

    name: str

    @property
    @abstractmethod
    def is_configured(self) -> bool:
        """Return whether credentials and a model are present."""

    @abstractmethod
    async def generate_json(self, request: LLMRequest) -> LLMResponse:
        """Run one call and return JSON constrained by `request.json_schema`."""


@dataclass(frozen=True)
class ImageEditRequest:
    """Edit one source photo into `variations` concept renders."""

    operation: str
    source: ImageBlob
    prompt: str
    variations: int = 1


@dataclass(frozen=True)
class ImageEditResult:
    """Rendered images in output order."""

    images: list[ImageBlob]
    model: str


class ImageProvider(ABC):
    """Image editing / generation model."""

    name: str
    # True after the provider rejected the credentials, until a call succeeds again.
    credentials_rejected: bool = False

    @property
    @abstractmethod
    def is_configured(self) -> bool:
        """Return whether credentials and a model are present."""

    @abstractmethod
    async def edit_image(self, request: ImageEditRequest) -> ImageEditResult:
        """Return edited images that preserve the source's architecture."""
