"""Shared fixtures: test settings, a runtime wired to fakes, and an authenticated client."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from src.core.config import Settings
from src.services.runtime_service import RuntimeService
from tests.fakes import (
    FakeBackend,
    FakeDemographics,
    FakeGeocoder,
    FakeImageProvider,
    FakeLLM,
    FakePOI,
    FakeRouting,
)

INTERNAL_SECRET = "test-internal-secret"
CALLBACK_SECRET = "test-callback-secret"


def make_settings(**overrides: Any) -> Settings:
    """Settings isolated from any developer .env file."""
    values: dict[str, Any] = {
        "environment": "test",
        "ai_service_internal_secret": INTERNAL_SECRET,
        "ai_callback_signing_secret": CALLBACK_SECRET,
        "backend_api_url": "https://backend.test",
        "backend_api_token": "backend-token",
        "log_level": "WARNING",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)  # type: ignore[call-arg]


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def runtime(settings: Settings) -> RuntimeService:
    """A real runtime whose external providers are replaced with fakes."""
    built = RuntimeService.build(settings)
    built.llm = FakeLLM()
    built.image = FakeImageProvider()
    built.geocoder = FakeGeocoder()
    built.poi = FakePOI()
    built.routing = FakeRouting()
    built.demographics = FakeDemographics()
    built.backend = FakeBackend()  # type: ignore[assignment]
    return built


@pytest.fixture
def client(settings: Settings, runtime: RuntimeService) -> Iterator[TestClient]:
    app = create_app(settings, runtime_factory=lambda _: runtime)
    with TestClient(app, headers={"X-Internal-Secret": INTERNAL_SECRET}) as test_client:
        yield test_client
