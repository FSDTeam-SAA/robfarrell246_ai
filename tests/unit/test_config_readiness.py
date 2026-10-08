"""Verify production configuration and ephemeral Vertex credential materialization."""

import base64
import json
from pathlib import Path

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
    assert "GOOGLE_APPLICATION_CREDENTIALS" in message
    assert "AI_CALLBACK_SIGNING_SECRET" in message


def test_base64_vertex_credentials_are_materialized_only_in_temp_file() -> None:
    """Container credentials become a temporary file and are removed during cleanup."""
    encoded = base64.b64encode(
        json.dumps({"type": "service_account", "project_id": "test-project"}).encode()
    ).decode()
    settings = Settings(_env_file=None, google_application_credentials_json=encoded)
    path = Path(settings.materialize_vertex_credentials())
    try:
        assert path.is_file()
        assert json.loads(path.read_text(encoding="utf-8"))["project_id"] == "test-project"
    finally:
        settings.cleanup_vertex_credentials()
    assert not path.exists()


def test_invalid_base64_credentials_are_safe_configuration_error() -> None:
    """Malformed encoded credentials report a hint without decoding/logging their value."""
    settings = Settings(_env_file=None, google_application_credentials_json="not-base64")
    assert settings.vertex_credentials_error == (
        "GOOGLE_APPLICATION_CREDENTIALS_JSON must be base64-encoded JSON"
    )
