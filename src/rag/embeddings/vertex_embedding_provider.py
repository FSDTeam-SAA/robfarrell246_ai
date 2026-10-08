"""Vertex AI embedding adapter via google-genai; retrieval does not belong here."""

import asyncio
import time
from typing import Any

from google.genai import errors as genai_errors

from src.core.exceptions import LLMProviderError, ProviderNotConfiguredError
from src.core.pricing import PricingTable
from src.core.usage_collector import UsageRecord, record_usage
from src.llm.providers.vertex_image_provider import build_genai_client
from src.rag.embeddings.base import EmbeddingProvider
from src.utils.retry import retry_async


class VertexEmbeddingProvider(EmbeddingProvider):
    """Embeddings from VERTEX_EMBEDDING_MODEL; the client is created on first use."""

    name = "vertex_embedding"

    def __init__(
        self,
        *,
        project: str,
        location: str,
        credentials_path: str,
        model: str,
        timeout_seconds: float,
        pricing: PricingTable,
        client: Any | None = None,
    ) -> None:
        self._project = project
        self._location = location
        self._credentials_path = credentials_path
        self._model = model
        self._timeout = timeout_seconds
        self._pricing = pricing
        self._client = client

    @property
    def is_configured(self) -> bool:
        return bool(self._model) and (
            self._client is not None
            or bool(self._project and self._location and self._credentials_path)
        )

    async def embed(self, texts: list[str], *, operation: str = "embed") -> list[list[float]]:
        if not self.is_configured:
            raise ProviderNotConfiguredError("Vertex embedding model is not configured.")
        if self._client is None:
            self._client = build_genai_client(self._project, self._location, self._credentials_path)
        started = time.perf_counter()
        status = "ok"

        async def once() -> Any:
            try:
                return await asyncio.wait_for(
                    self._client.aio.models.embed_content(model=self._model, contents=texts),
                    timeout=self._timeout,
                )
            except TimeoutError as exc:
                raise LLMProviderError(
                    "Vertex embedding call timed out.", provider=self.name
                ) from exc
            except genai_errors.APIError as exc:
                raise LLMProviderError(
                    f"Vertex embedding returned HTTP {exc.code}.",
                    provider=self.name,
                    retryable=exc.code in {408, 429} or exc.code >= 500,
                ) from exc

        try:
            response = await retry_async(
                once,
                attempts=3,
                is_retryable=lambda exc: isinstance(exc, LLMProviderError) and exc.retryable,
            )
        except LLMProviderError:
            status = "error"
            raise
        finally:
            record_usage(
                UsageRecord(
                    provider=self.name,
                    operation=operation,
                    model=self._model,
                    latency_ms=int((time.perf_counter() - started) * 1000),
                    est_cost_usd=self._pricing.unit_cost(self.name, "embed", len(texts))
                    if status == "ok"
                    else 0.0,
                    status=status,  # type: ignore[arg-type]
                )
            )
        return [list(item.values or []) for item in response.embeddings or []]
