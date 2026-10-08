"""Central typed settings source; environment access must not occur anywhere else."""

import base64
import binascii
import json
import os
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import AliasChoices, Field, PrivateAttr, SecretStr, field_validator, model_validator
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
    google_application_credentials_json: SecretStr = SecretStr("")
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

    _temporary_credentials_path: str | None = PrivateAttr(default=None)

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
            "GOOGLE_MAPS_SERVER_KEY": self.google_maps_server_key.get_secret_value(),
            "GOOGLE_CLOUD_PROJECT": self.google_cloud_project,
            "GOOGLE_CLOUD_LOCATION": self.google_cloud_location,
            "VERTEX_IMAGE_MODEL": self.vertex_image_model,
            "VERTEX_EMBEDDING_MODEL": self.vertex_embedding_model,
            "CENSUS_API_KEY": self.census_api_key.get_secret_value(),
            "AI_SERVICE_INTERNAL_SECRET": self.ai_service_internal_secret.get_secret_value(),
            "AI_CALLBACK_SIGNING_SECRET": (self.ai_callback_signing_secret.get_secret_value()),
            "BACKEND_API_URL": self.backend_api_url,
            "BACKEND_API_TOKEN": self.backend_api_token.get_secret_value(),
        }
        issues = [name for name, value in required.items() if not value]
        credential_error = self.vertex_credentials_error
        if (
            not self.google_application_credentials
            and not self.google_application_credentials_json.get_secret_value()
        ):
            issues.append("GOOGLE_APPLICATION_CREDENTIALS or GOOGLE_APPLICATION_CREDENTIALS_JSON")
        elif credential_error:
            issues.append(credential_error)
        return issues

    @property
    def vertex_credentials_error(self) -> str | None:
        """Return a safe validation error for encoded credentials, if supplied."""
        encoded = self.google_application_credentials_json.get_secret_value()
        if not encoded:
            return None
        try:
            decoded = base64.b64decode(encoded, validate=True)
            payload = json.loads(decoded.decode("utf-8"))
        except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError):
            return "GOOGLE_APPLICATION_CREDENTIALS_JSON must be base64-encoded JSON"
        if not isinstance(payload, dict) or not payload:
            return "GOOGLE_APPLICATION_CREDENTIALS_JSON must decode to a JSON object"
        return None

    def materialize_vertex_credentials(self) -> str:
        """Return a service-account path, decoding container credentials only into a temp file."""
        if self.google_application_credentials:
            return self.google_application_credentials
        if self._temporary_credentials_path:
            return self._temporary_credentials_path
        encoded = self.google_application_credentials_json.get_secret_value()
        if not encoded:
            return ""
        if self.vertex_credentials_error:
            return ""
        try:
            payload = base64.b64decode(encoded, validate=True)
            fd, path = tempfile.mkstemp(prefix="visionitforme-gcp-", suffix=".json")
            with os.fdopen(fd, "wb") as credentials_file:
                credentials_file.write(payload)
        except OSError as exc:
            raise ConfigError("Could not create temporary Vertex credentials file.") from exc
        self._temporary_credentials_path = path
        return path

    def cleanup_vertex_credentials(self) -> None:
        """Remove the decoded service-account file when this process stops."""
        if not self._temporary_credentials_path:
            return
        try:
            Path(self._temporary_credentials_path).unlink(missing_ok=True)
        finally:
            self._temporary_credentials_path = None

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
