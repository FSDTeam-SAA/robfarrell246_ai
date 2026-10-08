"""Vertex AI image-editing adapter (google-genai, vertexai=True); prompt wording goes elsewhere."""

import asyncio
import time
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from src.core.exceptions import LLMProviderError, ProviderNotConfiguredError
from src.core.logger import get_logger
from src.core.pricing import PricingTable
from src.core.usage_collector import UsageRecord, record_usage
from src.llm.base import ImageEditRequest, ImageEditResult, ImageProvider
from src.models.image_model import ImageBlob
from src.utils.retry import retry_async

logger = get_logger(__name__)
CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"
MAX_ATTEMPTS = 3


def build_genai_client(project: str, location: str, credentials_path: str) -> genai.Client:
    """Create a Vertex AI google-genai client using a service account file or ADC."""
    credentials = None
    if credentials_path:
        from google.oauth2 import service_account

        credentials = service_account.Credentials.from_service_account_file(
            credentials_path, scopes=[CLOUD_PLATFORM_SCOPE]
        )
    return genai.Client(vertexai=True, project=project, location=location, credentials=credentials)


def _is_retryable(exc: Exception) -> bool:
    return isinstance(exc, LLMProviderError) and exc.retryable


class VertexImageProvider(ImageProvider):
    """Gemini-family image model on Vertex AI: one source photo + prompt -> edited image."""

    name = "vertex_image"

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

    def _get_client(self) -> Any:
        if self._client is None:
            self._client = build_genai_client(self._project, self._location, self._credentials_path)
        return self._client

    async def edit_image(self, request: ImageEditRequest) -> ImageEditResult:
        """Render each variation independently (with retries) and return them in order."""
        if not self.is_configured:
            raise ProviderNotConfiguredError("Vertex image model is not configured.")
        results = await asyncio.gather(
            *(
                retry_async(
                    lambda: self._render_once(request),
                    attempts=MAX_ATTEMPTS,
                    is_retryable=_is_retryable,
                )
                for _ in range(request.variations)
            )
        )
        return ImageEditResult(images=list(results), model=self._model)

    async def _render_once(self, request: ImageEditRequest) -> ImageBlob:
        started = time.perf_counter()
        contents = [
            types.Part.from_bytes(data=request.source.data, mime_type=request.source.mime_type),
            request.prompt,
        ]
        config = types.GenerateContentConfig(response_modalities=["IMAGE"])
        try:
            response = await asyncio.wait_for(
                self._get_client().aio.models.generate_content(
                    model=self._model, contents=contents, config=config
                ),
                timeout=self._timeout,
            )
        except TimeoutError as exc:
            self._record(request, started, None, 0, "error")
            raise LLMProviderError("Vertex image call timed out.", provider=self.name) from exc
        except genai_errors.APIError as exc:
            self._record(request, started, None, 0, "error")
            retryable = exc.code in {408, 429} or exc.code >= 500
            raise LLMProviderError(
                f"Vertex image returned HTTP {exc.code}.", provider=self.name, retryable=retryable
            ) from exc
        image = self._first_image(response)
        self._record(request, started, response.usage_metadata, 1 if image else 0, "ok")
        if image is None:
            raise LLMProviderError(
                "Vertex image response contained no image.", provider=self.name, retryable=True
            )
        return image

    @staticmethod
    def _first_image(response: Any) -> ImageBlob | None:
        for candidate in response.candidates or []:
            for part in (candidate.content.parts if candidate.content else None) or []:
                blob = part.inline_data
                if blob is not None and blob.data:
                    return ImageBlob(data=blob.data, mime_type=blob.mime_type or "image/png")
        return None

    def _record(
        self, request: ImageEditRequest, started: float, usage: Any, images: int, status: str
    ) -> None:
        record_usage(
            UsageRecord(
                provider=self.name,
                operation=request.operation,
                model=self._model,
                input_tokens=getattr(usage, "prompt_token_count", 0) or 0,
                output_tokens=getattr(usage, "candidates_token_count", 0) or 0,
                image_count=images,
                latency_ms=int((time.perf_counter() - started) * 1000),
                est_cost_usd=self._pricing.unit_cost(self.name, "image", images),
                status="ok" if status == "ok" else "error",
            )
        )
        logger.info(
            "image call operation=%s status=%s images=%d", request.operation, status, images
        )
