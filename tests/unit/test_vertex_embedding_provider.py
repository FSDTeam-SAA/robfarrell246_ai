"""Verify the Vertex embedding adapter against a mocked google-genai client."""

from types import SimpleNamespace
from typing import Any

import pytest
from google.genai import errors as genai_errors

from src.core.config import PROJECT_ROOT
from src.core.exceptions import LLMProviderError
from src.core.pricing import load_pricing
from src.core.usage_collector import usage_scope
from src.rag.embeddings.vertex_embedding_provider import VertexEmbeddingProvider

PRICING = load_pricing(PROJECT_ROOT / "configs" / "visionitforme" / "provider_pricing.yaml")


class FakeModels:
    """Minimal async Vertex embedding client with queued results."""

    def __init__(self, results: list[Any]) -> None:
        self.results = results
        self.calls: list[dict[str, Any]] = []

    async def embed_content(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def make_provider(results: list[Any]) -> tuple[VertexEmbeddingProvider, FakeModels]:
    """Build the adapter around a fake client so no live Vertex request can occur."""
    models = FakeModels(results)
    provider = VertexEmbeddingProvider(
        project="project",
        location="us-central1",
        credentials_path="",
        model="test-embedding-model",
        timeout_seconds=5,
        pricing=PRICING,
        client=SimpleNamespace(aio=SimpleNamespace(models=models)),
    )
    return provider, models


@pytest.fixture(autouse=True)
def no_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep retry behavior deterministic and immediate under test."""
    monkeypatch.setattr("src.utils.retry.backoff_delay", lambda *args, **kwargs: 0)


async def test_embeddings_retry_then_record_usage() -> None:
    """Retry transient API failures and emit exactly one successful usage record."""
    error = genai_errors.ServerError(503, {"error": {"message": "busy"}})
    response = SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1, 0.2])])
    provider, models = make_provider([error, response])
    with usage_scope() as usage:
        result = await provider.embed(["retail"], operation="embedding_smoke")
    assert result == [[0.1, 0.2]]
    assert len(models.calls) == 2
    assert usage[0].provider == "vertex_embedding"
    assert usage[0].status == "ok"


async def test_embeddings_does_not_retry_client_errors() -> None:
    """Surface non-retryable Vertex failures after the first request."""
    error = genai_errors.ClientError(400, {"error": {"message": "bad request"}})
    provider, models = make_provider([error])
    with pytest.raises(LLMProviderError) as info:
        await provider.embed(["retail"])
    assert info.value.retryable is False
    assert len(models.calls) == 1
