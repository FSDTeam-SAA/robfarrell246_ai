"""Verify the public health contract."""

from fastapi.testclient import TestClient

from api.main import create_app
from tests.conftest import INTERNAL_SECRET, make_settings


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
        "census_geocoder",
        "census_acs",
        "vertex_image",
        "vertex_embedding",
        "backend_api",
        "callback_signing",
        "internal_auth",
    }
    assert body["providers"]["internal_auth"] == "ok"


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
    assert body["providers"]["census_geocoder"] == "ok"
    assert all(
        status == "not_configured"
        for name, status in body["providers"].items()
        if name != "census_geocoder"
    )


def test_unconfigured_market_provider_returns_clear_503() -> None:
    """Development stays live while an endpoint-required provider fails with its setting hint."""
    with TestClient(create_app(make_settings())) as test_client:
        response = test_client.post(
            "/v1/market/analyze",
            json={
                "request_id": "provider-not-configured",
                "run_type": "landlord",
                "project": {"address": "100 Main St", "concept_id": "coffee_shop"},
            },
            headers={"X-Internal-Secret": INTERNAL_SECRET},
        )
    assert response.status_code == 503
    assert response.json()["errors"][0]["code"] == "provider_not_configured"
    assert "GOOGLE_MAPS_SERVER_KEY" in response.json()["errors"][0]["message"]
