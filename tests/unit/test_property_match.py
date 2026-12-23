"""Verify the /v1/property-match route: backend paging, tiers, reference mode and rationales."""

import json
from typing import Any

from fastapi.testclient import TestClient

from src.core.exceptions import LLMProviderError
from src.llm.base import LLMRequest
from src.services.runtime_service import RuntimeService
from tests.fakes import FakeBackend, property_analysis

LISTINGS = [
    property_analysis("fit"),
    property_analysis("pricey", lease_terms={"asking_base_rent": 37}),
    property_analysis("draft", status="draft"),
    property_analysis("excluded", lease_terms={"excluded_categories": ["fitness"]}),
    property_analysis("broken", property={"square_footage_sf": -5}),
]


def _use(
    runtime: RuntimeService, listings: list[dict[str, Any]], page_size: int = 2
) -> FakeBackend:
    backend = FakeBackend(property_analyses=listings, page_size=page_size)
    runtime.backend = backend  # type: ignore[assignment]
    return backend


def _rationales(request: LLMRequest) -> dict[str, Any]:
    """Answer with one rationale per property id found in the rendered prompt."""
    payload = json.loads(request.user_prompt.split("INPUT DATA:")[1])
    return {
        "rationales": [
            {"analysis_id": item["analysis_id"], "rationale": f"Why {item['analysis_id']}."}
            for item in payload["properties"]
        ]
    }


def test_requirements_return_matches_and_similar(
    client: TestClient, runtime: RuntimeService
) -> None:
    backend = _use(runtime, LISTINGS)
    runtime.llm.responses = _rationales  # type: ignore[attr-defined]
    response = client.post(
        "/v1/property-match",
        json={
            "request_id": "pm-1",
            "requirements": {"business_category": "fitness", "max_rent_psf_year": 33},
            "statuses": ["completed"],
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    results = body["results"]
    assert [item["analysis_id"] for item in results["matches"]] == ["fit"]
    assert [item["analysis_id"] for item in results["similar"]] == ["pricey"]
    assert results["matches"][0]["rationale"] == "Why fit."
    assert results["evaluated_count"] == 3
    assert results["excluded_count"] == 1
    assert results["skipped_invalid_count"] == 1
    assert results["truncated"] is False
    assert backend.pages_requested == [1, 2, 3]
    assert "landlord@example.com" not in response.text
    assert body["usage"][0]["operation"] == "property_match_rationale"


def test_rationale_schema_is_a_closed_list_not_a_free_key_dict(
    client: TestClient, runtime: RuntimeService
) -> None:
    """Structured output closes every object, so rationales keyed by id would always be empty."""
    _use(runtime, LISTINGS)
    runtime.llm.responses = _rationales  # type: ignore[attr-defined]
    body = client.post(
        "/v1/property-match",
        json={"request_id": "pm-schema", "requirements": {"business_category": "fitness"}},
    ).json()
    schema = runtime.llm.requests[-1].json_schema  # type: ignore[attr-defined]
    assert schema["properties"]["rationales"]["type"] == "array"
    returned = body["results"]["matches"] + body["results"]["similar"]
    assert returned and all(item["rationale"] for item in returned)


def test_reference_mode_excludes_reference_and_uses_its_profile(
    client: TestClient, runtime: RuntimeService
) -> None:
    _use(runtime, LISTINGS)
    response = client.post(
        "/v1/property-match",
        json={"request_id": "pm-ref", "reference_analysis_id": "fit", "explain": False},
    )
    results = response.json()["results"]
    returned = {item["analysis_id"] for item in results["matches"] + results["similar"]}
    assert "fit" not in returned
    assert {"draft", "excluded"} <= returned
    assert results["requirements"]["max_rent_psf_year"] == 34.5
    assert results["reference_analysis_id"] == "fit"


def test_rationale_failure_keeps_deterministic_results(
    client: TestClient, runtime: RuntimeService
) -> None:
    _use(runtime, LISTINGS)
    runtime.llm.responses = [LLMProviderError("down", provider="fake")] * 2  # type: ignore[attr-defined]
    body = client.post(
        "/v1/property-match",
        json={"request_id": "pm-llm", "requirements": {"business_category": "fitness"}},
    ).json()
    assert body["status"] == "partial"
    assert body["errors"][0]["module"] == "property_match_rationale"
    assert body["results"]["matches"]


def test_page_cap_marks_results_truncated(client: TestClient, runtime: RuntimeService) -> None:
    runtime.settings.backend_max_pages = 1
    backend = _use(runtime, LISTINGS)
    body = client.post(
        "/v1/property-match",
        json={"request_id": "pm-cap", "requirements": {"min_sqft": 1}, "explain": False},
    ).json()
    assert body["results"]["truncated"] is True
    assert backend.pages_requested == [1]


def test_empty_request_is_rejected_and_unknown_reference_is_not_found(
    client: TestClient, runtime: RuntimeService
) -> None:
    _use(runtime, LISTINGS)
    empty = client.post("/v1/property-match", json={"request_id": "pm-0", "requirements": {}})
    assert empty.status_code == 422
    blank = client.post(
        "/v1/property-match", json={"request_id": "pm-00", "requirements": {"locations": []}}
    ).json()
    assert blank["status"] == "failed"
    assert blank["errors"][0]["code"] == "validation_error"
    missing = client.post(
        "/v1/property-match",
        json={"request_id": "pm-404", "reference_analysis_id": "nope", "explain": False},
    ).json()
    assert missing["status"] == "failed"
    assert missing["errors"][0]["code"] == "not_found"


def test_config_overrides_change_thresholds(client: TestClient, runtime: RuntimeService) -> None:
    _use(runtime, LISTINGS)
    body = client.post(
        "/v1/property-match",
        json={
            "request_id": "pm-ovr",
            "requirements": {"business_category": "fitness", "max_rent_psf_year": 33},
            "explain": False,
            "config_overrides": {"property_match": {"similar_min_score": 70}},
        },
    ).json()
    assert body["results"]["similar"] == []
    assert "+ovr." in body["config_version"]
