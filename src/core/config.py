"""Central typed settings source; environment access must not occur anywhere else."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment and .env."""

    app_name: str = "ai-application-template"
    environment: str = "development"
    log_level: str = "INFO"
    llm_provider: str = "placeholder"
    llm_model_name: str = "placeholder-model"
    llm_api_key: str = ""
    vector_store_provider: str = "placeholder"
    vector_store_url: str = ""
    vector_store_api_key: str = ""
    vector_store_collection: str = "documents"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    """Return the shared, validated settings object."""
    return Settings()
