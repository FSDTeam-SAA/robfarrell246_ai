"""Central typed settings source; environment access must not occur anywhere else."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from src.core.exceptions import ConfigError

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MAX_LATLNG_CACHE_SECONDS = 30 * 24 * 3600  # Google Maps terms: lat/lng cached 30 days at most.


def _split_csv(value: object) -> object:
    """Accept comma-separated env values for list settings."""
    if isinstance(value, str):
        return [item.strip() for item in value.split(",") if item.strip()]
    return value


class Settings(BaseSettings):
    """Application settings loaded from environment and .env."""

    app_name: str = "visionitforme-ai"
    app_version: str = "0.1.0"
    environment: Literal["development", "test", "staging", "production"] = Field(
        default="development", validation_alias=AliasChoices("APP_ENV", "ENVIRONMENT")
    )
    log_level: str = "INFO"

    # Anthropic Claude (all text reasoning and vision).
    anthropic_api_key: SecretStr = SecretStr("")
    anthropic_model: str = ""
    anthropic_effort: str = "low"
    anthropic_max_tokens: int = Field(default=8000, gt=0)
    anthropic_timeout_seconds: float = Field(default=120.0, gt=0)
    anthropic_max_retries: int = Field(default=2, ge=0)

    # One Google Cloud API key for Maps (Geocoding, Places New, Routes) and Vertex AI.
    google_api_key: SecretStr = Field(
        default=SecretStr(""),
        validation_alias=AliasChoices("GOOGLE_API_KEY", "GOOGLE_MAPS_SERVER_KEY"),
    )
    geocode_cache_ttl_seconds: int = Field(default=MAX_LATLNG_CACHE_SECONDS, ge=0)
    places_cache_ttl_seconds: int = Field(default=24 * 3600, ge=0)
    places_max_results: int = Field(default=20, ge=1, le=20)
    competitor_radii_miles: Annotated[list[float], NoDecode] = [0.5, 1.0, 3.0]
    competitor_drive_time_count: int = Field(default=5, ge=0, le=5)

    # Google Vertex AI (images and embeddings). Vertex accepts only a key bound to a service
    # account (or an express-mode key), which Maps may not accept; empty means GOOGLE_API_KEY.
    vertex_api_key: SecretStr = SecretStr("")
    # A Gemini API key (Google AI Studio). When set, images and embeddings call the Gemini API
    # directly instead of Vertex AI; the same model IDs apply.
    gemini_api_key: SecretStr = SecretStr("")
    vertex_image_model: str = ""
    # Empty keeps the model's default (1K). gemini-2.5-flash-image does not accept a size.
    vertex_image_size: Literal["", "1K", "2K", "4K"] = ""
    vertex_embedding_model: str = ""
    vertex_timeout_seconds: float = Field(default=120.0, gt=0)

    # US Census (Geocoder + ACS 5-year).
    census_api_key: SecretStr = SecretStr("")
    census_acs_year: int = 2024
    census_geocoder_benchmark: str = "Public_AR_Current"
    census_geocoder_vintage: str = "Current_Current"

    # Service-to-service security.
    ai_service_internal_secret: SecretStr = SecretStr("")
    ai_callback_signing_secret: SecretStr = SecretStr("")
    ai_fetch_allowed_hosts: Annotated[list[str], NoDecode] = []
    ai_callback_allowed_hosts: Annotated[list[str], NoDecode] = []

    # Backend API.
    backend_api_url: str = ""
    backend_api_token: SecretStr = SecretStr("")
    backend_project_path: str = "/internal/ai/projects/{project_id}"
    backend_property_analyses_path: str = "/property-analyses"
    backend_property_analysis_path: str = "/property-analyses/{analysis_id}"
    backend_page_size: int = Field(default=100, ge=1, le=500)
    backend_max_pages: int = Field(default=10, ge=1, le=100)

    # Jobs and outbound HTTP.
    ai_max_concurrent_jobs: int = Field(default=4, ge=1)
    ai_job_timeout_seconds: float = Field(default=300.0, gt=0)
    ai_job_retention_seconds: int = Field(default=3600, ge=0)
    ai_render_variations: int = Field(default=2, ge=1, le=8)
    http_timeout_seconds: float = Field(default=20.0, gt=0)
    http_max_attempts: int = Field(default=3, ge=1)
    callback_max_attempts: int = Field(default=5, ge=1)
    image_max_bytes: int = Field(default=20 * 1024 * 1024, gt=0)

    # Versioned YAML defaults (taxonomy, weights, cost table, zone templates, pricing).
    ai_config_dir: Path = PROJECT_ROOT / "configs" / "visionitforme"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore", populate_by_name=True)

    _split_lists = field_validator(
        "competitor_radii_miles",
        "ai_fetch_allowed_hosts",
        "ai_callback_allowed_hosts",
        mode="before",
    )(_split_csv)

    @field_validator("geocode_cache_ttl_seconds", "places_cache_ttl_seconds")
    @classmethod
    def _cap_latlng_cache(cls, value: int) -> int:
        """Never cache Google lat/lng longer than the 30-day terms limit."""
        return min(value, MAX_LATLNG_CACHE_SECONDS)

    @model_validator(mode="after")
    def _validate_production_settings(self) -> "Settings":
        """Fail once, with every missing setting, when a production app starts."""
        if self.environment != "production":
            return self
        missing = self.production_issues()
        if missing:
            raise ValueError("Production configuration is incomplete: " + "; ".join(missing))
        return self

    def production_issues(self) -> list[str]:
        """Return every production configuration problem without revealing secret values."""
        required = {
            "ANTHROPIC_API_KEY": self.anthropic_api_key.get_secret_value(),
            "ANTHROPIC_MODEL": self.anthropic_model,
            "GOOGLE_API_KEY": self.google_api_key.get_secret_value(),
            "VERTEX_IMAGE_MODEL": self.vertex_image_model,
            "VERTEX_EMBEDDING_MODEL": self.vertex_embedding_model,
            "CENSUS_API_KEY": self.census_api_key.get_secret_value(),
            "AI_SERVICE_INTERNAL_SECRET": self.ai_service_internal_secret.get_secret_value(),
            "AI_CALLBACK_SIGNING_SECRET": (self.ai_callback_signing_secret.get_secret_value()),
            "BACKEND_API_URL": self.backend_api_url,
            "BACKEND_API_TOKEN": self.backend_api_token.get_secret_value(),
        }
        return [name for name, value in required.items() if not value]

    def census_acs_variables(self) -> dict[str, str]:
        """Load ACS variable codes from committed, versioned service configuration."""
        path = self.ai_config_dir / "census_variables.yaml"
        try:
            raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except (OSError, yaml.YAMLError) as exc:
            raise ConfigError("Cannot read Census variable configuration.") from exc
        variables = raw.get("variables")
        if not isinstance(variables, dict) or not all(
            isinstance(code, str) and isinstance(name, str) for code, name in variables.items()
        ):
            raise ConfigError("census_variables.yaml must define a string-to-string variables map.")
        return variables

    @property
    def genai_auth(self) -> tuple[str, bool]:
        """Return (key, use_vertex) for image and embedding calls.

        GEMINI_API_KEY selects the Gemini API; otherwise Vertex AI with VERTEX_API_KEY, falling
        back to GOOGLE_API_KEY.
        """
        gemini_key = self.gemini_api_key.get_secret_value()
        if gemini_key:
            return gemini_key, False
        vertex_key = self.vertex_api_key.get_secret_value()
        return vertex_key or self.google_api_key.get_secret_value(), True

    @property
    def has_image_key(self) -> bool:
        """Whether images have a key of their own instead of the shared Maps key."""
        return bool(
            self.gemini_api_key.get_secret_value() or self.vertex_api_key.get_secret_value()
        )

    @property
    def docs_enabled(self) -> bool:
        """Expose OpenAPI docs without the internal secret outside production."""
        return self.environment != "production"

    @property
    def allow_insecure_urls(self) -> bool:
        """Permit plain-HTTP presigned/callback URLs only for local development and tests."""
        return self.environment in {"development", "test"}


@lru_cache
def get_settings() -> Settings:
    """Return the shared, validated settings object."""
    return Settings()
