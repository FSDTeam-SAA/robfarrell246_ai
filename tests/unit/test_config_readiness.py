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
