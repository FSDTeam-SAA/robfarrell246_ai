"""Central typed settings source; environment access must not occur anywhere else."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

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
    environment: Literal["development", "test", "staging", "production"] = "development"
    log_level: str = "INFO"

    # Anthropic Claude (all text reasoning and vision).
    anthropic_api_key: SecretStr = SecretStr("")
    anthropic_model: str = ""
    anthropic_effort: str = "low"
    anthropic_max_tokens: int = Field(default=8000, gt=0)
    anthropic_timeout_seconds: float = Field(default=120.0, gt=0)
    anthropic_max_retries: int = Field(default=2, ge=0)

    # Google Maps Platform (Geocoding, Places New, Routes).
    google_maps_server_key: SecretStr = SecretStr("")
    geocode_cache_ttl_seconds: int = Field(default=MAX_LATLNG_CACHE_SECONDS, ge=0)
    places_cache_ttl_seconds: int = Field(default=24 * 3600, ge=0)
    places_max_results: int = Field(default=20, ge=1, le=20)
    competitor_radii_miles: Annotated[list[float], NoDecode] = [0.5, 1.0, 3.0]
    competitor_drive_time_count: int = Field(default=5, ge=0, le=5)

    # Google Vertex AI (images and embeddings).
    google_cloud_project: str = ""
    google_cloud_location: str = ""
    google_application_credentials: str = ""
    vertex_image_model: str = ""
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

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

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
