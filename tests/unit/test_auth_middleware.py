"""Verify X-Internal-Secret enforcement."""

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from tests.conftest import INTERNAL_SECRET, make_settings


@pytest.mark.parametrize("headers", [{}, {"X-Internal-Secret": "wrong"}, {"X-Internal-Secret": ""}])
def test_protected_route_rejects_missing_or_invalid_secret(headers: dict[str, str]) -> None:
    with TestClient(create_app(make_settings())) as test_client:
        response = test_client.get("/v1/meta", headers=headers)
    assert response.status_code == 401
    assert response.json()["errors"][0]["code"] == "unauthorized"


def test_protected_route_accepts_valid_secret(client: TestClient) -> None:
    assert client.get("/v1/meta").status_code == 200


def test_fails_closed_when_secret_not_configured() -> None:
    with TestClient(create_app(make_settings(ai_service_internal_secret=""))) as test_client:
        response = test_client.get("/v1/meta", headers={"X-Internal-Secret": ""})
    assert response.status_code == 401


def test_docs_public_outside_production_only() -> None:
    with TestClient(create_app(make_settings())) as test_client:
        assert test_client.get("/openapi.json").status_code == 200
    production = make_settings(
        environment="production",
        anthropic_api_key="test-anthropic-key",
        anthropic_model="test-model",
        google_maps_server_key="test-maps-key",
        google_cloud_project="test-project",
        google_cloud_location="us-central1",
        google_application_credentials="C:/tmp/test-service-account.json",
        vertex_image_model="test-image-model",
        vertex_embedding_model="test-embedding-model",
        census_api_key="test-census-key",
    )
    with TestClient(create_app(production)) as test_client:
        assert test_client.get("/openapi.json").status_code == 401
        authed = test_client.get("/openapi.json", headers={"X-Internal-Secret": INTERNAL_SECRET})
        assert authed.status_code == 404
