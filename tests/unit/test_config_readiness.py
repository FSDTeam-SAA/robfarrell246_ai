"""Verify production configuration and the single Google API key setting."""

import pytest
from pydantic import ValidationError as PydanticValidationError

from src.core.config import Settings


def test_app_env_production_reports_all_missing_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """APP_ENV is honored and production reports a single aggregate remediation message."""
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(PydanticValidationError) as info:
        Settings(_env_file=None)
    message = str(info.value)
    assert "Production configuration is incomplete" in message
    assert "ANTHROPIC_API_KEY" in message
    assert "GOOGLE_API_KEY" in message
    assert "AI_CALLBACK_SIGNING_SECRET" in message


@pytest.mark.parametrize("env_name", ["GOOGLE_API_KEY", "GOOGLE_MAPS_SERVER_KEY"])
def test_google_api_key_accepts_current_and_legacy_names(
    monkeypatch: pytest.MonkeyPatch, env_name: str
) -> None:
    """One key serves Maps and Vertex; the old Maps-only variable name still loads it."""
    monkeypatch.setenv(env_name, "test-google-key")
    settings = Settings(_env_file=None)
    assert settings.google_api_key.get_secret_value() == "test-google-key"


def test_vertex_uses_its_own_key_when_set_and_the_google_key_otherwise(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Vertex needs a service-account-bound key that Maps may not accept, so it can differ."""
    monkeypatch.setenv("GOOGLE_API_KEY", "maps-key")
    assert Settings(_env_file=None).genai_auth == ("maps-key", True)
    monkeypatch.setenv("VERTEX_API_KEY", "vertex-key")
    settings = Settings(_env_file=None)
    assert settings.genai_auth == ("vertex-key", True)
    assert settings.google_api_key.get_secret_value() == "maps-key"


def test_gemini_api_key_switches_images_to_the_gemini_api(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A plain Gemini API key takes priority and turns Vertex mode off."""
    monkeypatch.setenv("GOOGLE_API_KEY", "maps-key")
    monkeypatch.setenv("VERTEX_API_KEY", "vertex-key")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-key")
    assert Settings(_env_file=None).genai_auth == ("gemini-key", False)
