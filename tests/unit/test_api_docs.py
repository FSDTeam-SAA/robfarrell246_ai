"""Verify the OpenAPI docs are runnable: auth scheme, Swagger settings and valid examples."""

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from api.schemas.analysis_schema import (
    AnalysisRunRequest,
    ConceptGenerateRequest,
    CostEstimateRequest,
    FitScoreRequest,
    MarketAnalyzeRequest,
    ReportNarrativeRequest,
    SpacePlanRequest,
    VisualizationRequest,
)
from api.schemas.property_match_schema import PropertyMatchRequest

REQUEST_MODELS: dict[str, type[BaseModel]] = {
    "/v1/market/analyze": MarketAnalyzeRequest,
    "/v1/fit-score": FitScoreRequest,
    "/v1/concepts/generate": ConceptGenerateRequest,
    "/v1/cost/estimate": CostEstimateRequest,
    "/v1/space-plan": SpacePlanRequest,
    "/v1/report/narrative": ReportNarrativeRequest,
    "/v1/visualize": VisualizationRequest,
    "/v1/analysis/run": AnalysisRunRequest,
    "/v1/property-match": PropertyMatchRequest,
}


def _examples(spec: dict, path: str) -> list[dict]:
    schema = spec["paths"][path]["post"]["requestBody"]["content"]["application/json"]["schema"]
    return spec["components"]["schemas"][schema["$ref"].rsplit("/", 1)[-1]].get("examples", [])


def test_openapi_declares_the_internal_secret_on_protected_routes_only(
    client: TestClient,
) -> None:
    spec = client.get("/openapi.json").json()
    scheme = spec["components"]["securitySchemes"]["InternalSecret"]
    assert (scheme["type"], scheme["in"], scheme["name"]) == (
        "apiKey",
        "header",
        "X-Internal-Secret",
    )
    for path, item in spec["paths"].items():
        for operation in item.values():
            secured = operation.get("security") == [{"InternalSecret": []}]
            assert secured is (path != "/health"), path


def test_every_post_route_documents_an_example(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    post_paths = {path for path, item in spec["paths"].items() if "post" in item}
    assert post_paths == set(REQUEST_MODELS)


@pytest.mark.parametrize("path", sorted(REQUEST_MODELS))
def test_documented_example_is_a_valid_request(client: TestClient, path: str) -> None:
    examples = _examples(client.get("/openapi.json").json(), path)
    assert examples, f"{path} has no example body"
    for example in examples:
        REQUEST_MODELS[path].model_validate(example)


def test_swagger_ui_remembers_authorization_and_opens_try_it_out(client: TestClient) -> None:
    html = client.get("/docs").text
    assert '"persistAuthorization": true' in html
    assert '"tryItOutEnabled": true' in html


def test_documented_secret_scheme_does_not_replace_enforcement(client: TestClient) -> None:
    # The OpenAPI scheme is documentation; the middleware still rejects a missing secret.
    response = client.get("/v1/meta", headers={"X-Internal-Secret": ""})
    assert response.status_code == 401
