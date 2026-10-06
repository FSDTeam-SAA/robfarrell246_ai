"""Verify the public health contract."""

from fastapi.testclient import TestClient

from api.main import create_app
from tests.conftest import make_settings


def test_health_is_public_and_reports_providers(client: TestClient) -> None:
    """/health needs no secret and lists every provider's configuration state."""
    response = client.get("/health", headers={"X-Internal-Secret": ""})
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["environment"] == "test"
    assert set(body["providers"]) == {
        "anthropic",
        "google_geocoding",
        "google_places",
        "google_routes",
        "census",
        "vertex_image",
        "vertex_embedding",
        "backend_api",
        "callback_signing",
        "internal_auth",
    }
    assert body["providers"]["internal_auth"] is True


def test_service_starts_with_no_provider_credentials() -> None:
    """Zero DB/storage/provider dependencies: the app boots with only defaults."""
    bare = make_settings(
        ai_service_internal_secret="",
        ai_callback_signing_secret="",
        backend_api_url="",
        backend_api_token="",
    )
    app = create_app(bare)
    with TestClient(app) as test_client:
        body = test_client.get("/health").json()
    assert body["status"] == "ok"
    assert not any(body["providers"].values())
