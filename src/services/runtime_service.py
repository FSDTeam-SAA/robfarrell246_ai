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
from src.services.job_service import JobService
from src.utils.inflight_registry import InflightRegistry
from src.utils.url_guard import host_matches

logger = get_logger(__name__)
# Where the backend stores the photos it sends for rendering.
PHOTO_HOST = "res.cloudinary.com"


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
    jobs: JobService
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
                api_key=settings.genai_auth[0],
                model=settings.vertex_embedding_model,
                timeout_seconds=settings.vertex_timeout_seconds,
                pricing=pricing,
                use_vertex=settings.genai_auth[1],
            ),
            geocoder=build_geocoding_provider(settings, http, pricing),
            poi=build_poi_provider(settings, http, pricing),
            routing=build_routing_provider(settings, http, pricing),
            demographics=build_demographics_provider(settings, http),
            backend=build_backend_client(settings, http),
            presigned=build_presigned_url_client(settings, http),
            callbacks=build_callback_client(settings, http),
            jobs=JobService(
                max_concurrent=settings.ai_max_concurrent_jobs,
                timeout_seconds=settings.ai_job_timeout_seconds,
                retention_seconds=settings.ai_job_retention_seconds,
            ),
        )
        runtime.warn_on_open_allowlists()
        return runtime

    def warn_on_open_allowlists(self) -> None:
        """Log once at startup when outbound URL or image settings look wrong."""
        if not self.settings.ai_fetch_allowed_hosts:
            logger.warning("AI_FETCH_ALLOWED_HOSTS is empty: presigned URLs allow any host")
        elif not any(
            host_matches(PHOTO_HOST, allowed) for allowed in self.settings.ai_fetch_allowed_hosts
        ):
            logger.warning(
                "AI_FETCH_ALLOWED_HOSTS does not include %s: property photos cannot be rendered",
                PHOTO_HOST,
            )
        if self.image.is_configured and not self.settings.has_image_key:
            logger.warning(
                "Neither GEMINI_API_KEY nor VERTEX_API_KEY is set: renderings use GOOGLE_API_KEY, "
                "which Vertex AI normally rejects"
            )
        if not callback_allowed_hosts(self.settings):
            logger.warning("No callback host allowlist: callbacks to any host are allowed")

    def provider_status(self) -> dict[str, str]:
        """Return cheap provider readiness states without making any provider calls."""

        def state(configured: bool) -> str:
            return "ok" if configured else "not_configured"

        census_acs = getattr(
            self.demographics, "acs_is_configured", self.demographics.is_configured
        )
        return {
            "anthropic": state(self.llm.is_configured),
            "google_geocoding": state(self.geocoder.is_configured),
            "google_places": state(self.poi.is_configured),
            "google_routes": state(self.routing.is_configured),
            "census_geocoder": state(self.demographics.is_configured),
            "census_acs": state(bool(census_acs)),
            "vertex_image": (
                "error" if self.image.credentials_rejected else state(self.image.is_configured)
            ),
            "vertex_embedding": state(self.embedding.is_configured),
            "backend_api": state(self.backend.is_configured),
            "callback_signing": state(self.callbacks.is_configured),
            "internal_auth": state(
                bool(self.settings.ai_service_internal_secret.get_secret_value())
            ),
        }

    async def aclose(self) -> None:
        """Release network resources at shutdown."""
        await self.http.aclose()
