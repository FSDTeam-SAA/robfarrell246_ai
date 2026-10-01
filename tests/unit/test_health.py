"""Verify the public health contract."""

from fastapi.testclient import TestClient

from api.main import app


def test_health_returns_ok() -> None:
    """The health endpoint reports a healthy process."""
    response = TestClient(app).get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
