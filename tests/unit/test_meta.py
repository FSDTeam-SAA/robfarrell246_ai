"""Verify the /v1/meta contract."""

from fastapi.testclient import TestClient

from api.schemas.meta_schema import MetaResponse


def test_meta_reports_versions_and_concepts(client: TestClient) -> None:
    response = client.get("/v1/meta")
    assert response.status_code == 200
    meta = MetaResponse.model_validate(response.json())
    assert meta.config_version == "2026.12.2-placeholder"
    assert meta.prompt_version == "2026.12.2"
    assert len(meta.concepts) == 20
    assert {"coffee_shop", "quick_service_restaurant", "laundromat"} <= {
        c.id for c in meta.concepts
    }
    assert meta.competitor_radii_miles == [0.5, 1.0, 3.0]
