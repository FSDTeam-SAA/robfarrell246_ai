"""Process-wide wiring of providers, clients and config; request workflows do not belong here."""

from dataclasses import dataclass, field

from src.analysis.config_registry import ConfigRegistry
from src.core.config import Settings
from src.core.logger import get_logger
from src.core.pricing import PRICING_FILE, PricingTable, load_pricing
from src.integrations.base import (
    DemographicsProvider,
    GeocodingProvider,
    POIProvider,
    RoutingProvider,
)
from src.integrations.clients.backend_client import BackendClient
from src.integrations.clients.callback_client import CallbackClient
from src.integrations.clients.http_client import HttpClient
from src.integrations.clients.presigned_url_client import PresignedUrlClient
from src.integrations.factory import (
    build_backend_client,
    build_callback_client,
    build_demographics_provider,
    build_geocoding_provider,
    build_http_client,
    build_poi_provider,
    build_presigned_url_client,
    build_routing_provider,
    callback_allowed_hosts,
)
from src.llm.base import ImageProvider, LLMProvider
from src.llm.factory import build_image_provider, build_llm_provider
from src.llm.prompt_loader import PromptLoader
from src.models.envelope_model import ModuleOutcome
from src.rag.embeddings.base import EmbeddingProvider
from src.rag.embeddings.vertex_embedding_provider import VertexEmbeddingProvider
from src.utils.inflight_registry import InflightRegistry

logger = get_logger(__name__)


@dataclass
class RuntimeService:
    """Long-lived dependencies shared by all requests. Holds no user data."""

    settings: Settings
    pricing: PricingTable
    config_registry: ConfigRegistry
    prompts: PromptLoader
    http: HttpClient
    llm: LLMProvider
    image: ImageProvider
    embedding: EmbeddingProvider
    geocoder: GeocodingProvider
    poi: POIProvider
    routing: RoutingProvider
    demographics: DemographicsProvider
    backend: BackendClient
    presigned: PresignedUrlClient
    callbacks: CallbackClient
    inflight: InflightRegistry[ModuleOutcome] = field(default_factory=InflightRegistry)

    @classmethod
    def build(cls, settings: Settings) -> "RuntimeService":
        """Construct every dependency from settings; SDK clients are created lazily or cheaply."""
        pricing = load_pricing(settings.ai_config_dir / PRICING_FILE)
        http = build_http_client(settings)
        runtime = cls(
            settings=settings,
            pricing=pricing,
            config_registry=ConfigRegistry.from_directory(settings.ai_config_dir),
            prompts=PromptLoader(),
            http=http,
            llm=build_llm_provider(settings, pricing),
            image=build_image_provider(settings, pricing),
            embedding=VertexEmbeddingProvider(
                project=settings.google_cloud_project,
                location=settings.google_cloud_location,
                credentials_path=settings.google_application_credentials,
                model=settings.vertex_embedding_model,
                pricing=pricing,
            ),
            geocoder=build_geocoding_provider(settings, http, pricing),
            poi=build_poi_provider(settings, http, pricing),
            routing=build_routing_provider(settings, http, pricing),
            demographics=build_demographics_provider(settings, http),
            backend=build_backend_client(settings, http),
            presigned=build_presigned_url_client(settings, http),
            callbacks=build_callback_client(settings, http),
        )
        runtime.warn_on_open_allowlists()
        return runtime

    def warn_on_open_allowlists(self) -> None:
        """Log once at startup when outbound URL allowlists are unrestricted."""
        if not self.settings.ai_fetch_allowed_hosts:
            logger.warning(
                "AI_FETCH_ALLOWED_HOSTS is empty: presigned URLs to any host are allowed"
            )
        if not callback_allowed_hosts(self.settings):
            logger.warning("No callback host allowlist: callbacks to any host are allowed")

    def provider_status(self) -> dict[str, bool]:
        """Return whether each external dependency is configured (no live calls)."""
        return {
            "anthropic": self.llm.is_configured,
            "google_geocoding": self.geocoder.is_configured,
            "google_places": self.poi.is_configured,
            "google_routes": self.routing.is_configured,
            "census": self.demographics.is_configured,
            "vertex_image": self.image.is_configured,
            "vertex_embedding": self.embedding.is_configured,
            "backend_api": self.backend.is_configured,
            "callback_signing": self.callbacks.is_configured,
            "internal_auth": bool(self.settings.ai_service_internal_secret.get_secret_value()),
        }

    async def aclose(self) -> None:
        """Release network resources at shutdown."""
        await self.http.aclose()
