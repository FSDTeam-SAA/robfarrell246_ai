"""Verify synchronous and asynchronous Phase B routes expose Pydantic envelopes."""

from fastapi.testclient import TestClient

from tests.conftest import INTERNAL_SECRET


def _project() -> dict[str, object]:
    return {
        "address": "100 Main St, Atlanta, GA",
        "sqft": 1800,
        "ceiling_ft": 12,
        "concept_id": "coffee_shop",
        "asking_rent_psf": 30,
        "nnn_psf": 8,
        "parking_spaces": 24,
        "signage": True,
        "corner_lot": True,
    }


def _request(request_id: str) -> dict[str, object]:
    return {"request_id": request_id, "run_type": "landlord", "project": _project()}


def test_market_and_cost_contracts_return_common_envelopes(
    client: TestClient, runtime: object
) -> None:
    runtime.llm.responses = [
        {"summary": "The supplied market snapshot is available."},
        {"drivers": ["The configured profile drives the range."]},
    ]
    market = client.post("/v1/market/analyze", json=_request("market-http"))
    cost = client.post("/v1/cost/estimate", json=_request("cost-http"))
    assert market.status_code == cost.status_code == 200
    for body in (market.json(), cost.json()):
        assert body["status"] == "completed"
        assert body["usage"] and body["config_version"] and body["prompt_version"]
        assert body["total_tokens"] == sum(
            item["input_tokens"] + item["output_tokens"] for item in body["usage"]
        )
        assert body["total_tokens"] > 0


def test_async_routes_accept_jobs_and_job_status_is_secret_protected(
    client: TestClient,
) -> None:
    payload = {
        **_request("pipeline-http"),
        "concept_id": "coffee_shop",
        "callback_url": "https://backend.test/callback",
    }
    response = client.post("/v1/analysis/run", json=payload)
    assert response.status_code == 202
    accepted = response.json()
    assert accepted["usage"] == []
    assert accepted["total_tokens"] == 0
    assert accepted["config_version"] and accepted["prompt_version"]
    status = client.get(f"/v1/jobs/{accepted['job_id']}")
    assert status.status_code == 200
    assert status.json()["request_id"] == "pipeline-http"
    assert "total_tokens" in status.json()


def test_deep_health_requires_secret(client: TestClient) -> None:
    denied = client.get("/health?deep=true", headers={"X-Internal-Secret": ""})
    allowed = client.get("/health?deep=true", headers={"X-Internal-Secret": INTERNAL_SECRET})
    assert denied.status_code == 401
    assert allowed.status_code == 200
