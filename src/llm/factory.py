"""Build configured LLM and image providers from settings; provider SDK calls do not belong here."""

from src.core.config import Settings
from src.core.pricing import PricingTable
from src.llm.base import ImageProvider, LLMProvider
from src.llm.providers.anthropic_provider import AnthropicProvider
from src.llm.providers.vertex_image_provider import VertexImageProvider


def build_llm_provider(settings: Settings, pricing: PricingTable) -> LLMProvider:
    """Return the Claude provider (the only allowed text/vision LLM)."""
    return AnthropicProvider(
        api_key=settings.anthropic_api_key.get_secret_value(),
        model=settings.anthropic_model,
        effort=settings.anthropic_effort,
        max_tokens=settings.anthropic_max_tokens,
        timeout_seconds=settings.anthropic_timeout_seconds,
        max_retries=settings.anthropic_max_retries,
        pricing=pricing,
    )


def build_image_provider(settings: Settings, pricing: PricingTable) -> ImageProvider:
    """Return the Vertex AI image provider; its SDK client is created lazily on first use."""
    return VertexImageProvider(
        project=settings.google_cloud_project,
        location=settings.google_cloud_location,
        credentials_path=settings.materialize_vertex_credentials(),
        model=settings.vertex_image_model,
        timeout_seconds=settings.vertex_timeout_seconds,
        pricing=pricing,
    )
