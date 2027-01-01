"""Vertex AI image-editing adapter (google-genai, vertexai=True); prompt wording goes elsewhere."""

import asyncio
import re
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
MAX_ATTEMPTS = 3
# A longer wait than this is not worth holding the job for; the user can try again later.
MAX_RETRY_WAIT_SECONDS = 20.0

# Codes the backend turns into a reason for the user; plain failures keep `llm_provider_error`.
KEY_REJECTED = "image_key_rejected"
QUOTA_EXHAUSTED = "image_quota_exhausted"
RATE_LIMITED = "image_rate_limited"


def build_genai_client(api_key: str, *, use_vertex: bool = True) -> genai.Client:
    """Create a google-genai client for Vertex AI, or for the Gemini API if `use_vertex` is off."""
    return genai.Client(vertexai=use_vertex, api_key=api_key)


def _is_retryable(exc: Exception) -> bool:
    return isinstance(exc, LLMProviderError) and exc.retryable


def _error_body(exc: genai_errors.APIError) -> dict[str, Any]:
    """Return Google's error object, whether or not it is wrapped in an "error" key."""
    body = exc.details if isinstance(exc.details, dict) else {}
    inner = body.get("error", body)
    return inner if isinstance(inner, dict) else {}


def _is_key_rejected(exc: genai_errors.APIError) -> bool:
    # The Gemini API answers an unknown key with 400 API_KEY_INVALID instead of 401.
    return exc.code in {401, 403} or (
        exc.code == 400 and "API_KEY_INVALID" in str(_error_body(exc).get("details"))
    )


def _is_quota_exhausted(body: dict[str, Any]) -> bool:
    """Whether waiting a moment cannot help: no quota at all, or the daily quota is used up."""
    if re.search(r"limit: 0(?![\d.])", str(body.get("message", ""))):
        return True
    return any(
        "PerDay" in str(violation.get("quotaId", ""))
        for item in body.get("details") or []
        for violation in item.get("violations") or []
    )


def _retry_delay(body: dict[str, Any]) -> float | None:
    """Return the wait Google asks for, in seconds."""
    for item in body.get("details") or []:
        if match := re.fullmatch(r"(\d+(?:\.\d+)?)s", str(item.get("retryDelay", ""))):
            return float(match.group(1))
    return None


class VertexImageProvider(ImageProvider):
    """Gemini-family image model on Vertex AI: one source photo + prompt -> edited image."""

    name = "vertex_image"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        timeout_seconds: float,
        pricing: PricingTable,
        client: Any | None = None,
        use_vertex: bool = True,
        image_size: str = "",
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_seconds
        self._pricing = pricing
        self._client = client
        self._use_vertex = use_vertex
        self._image_size = image_size

    @property
    def is_configured(self) -> bool:
        return bool(self._model) and (self._client is not None or bool(self._api_key))

    def _get_client(self) -> Any:
        if self._client is None:
            self._client = build_genai_client(self._api_key, use_vertex=self._use_vertex)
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
        # Without an aspect ratio the picture keeps the shape of the source photo.
        config = types.GenerateContentConfig(
            response_modalities=["IMAGE"],
            image_config=types.ImageConfig(image_size=self._image_size)
            if self._image_size
            else None,
        )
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
            raise self._provider_error(exc) from exc
        self.credentials_rejected = False
        image = self._first_image(response)
        self._record(request, started, response.usage_metadata, 1 if image else 0, "ok")
        if image is None:
            raise LLMProviderError(
                "Vertex image response contained no image.", provider=self.name, retryable=True
            )
        return image

    def _provider_error(self, exc: genai_errors.APIError) -> LLMProviderError:
        """Say what went wrong and whether another try can help."""
        if _is_key_rejected(exc):
            self.credentials_rejected = True
            logger.error("image provider rejected the API key (HTTP %d)", exc.code)
            return LLMProviderError(
                f"Google rejected the image API key (HTTP {exc.code}). Check the key.",
                provider=self.name,
                code=KEY_REJECTED,
                retryable=False,
            )
        if exc.code == 429:
            body = _error_body(exc)
            if _is_quota_exhausted(body):
                logger.error("image quota is used up or zero: check the Google plan and billing")
                return LLMProviderError(
                    f"The Google image quota for {self._model} is used up or 0. "
                    "Check the plan and billing of the key's project.",
                    provider=self.name,
                    code=QUOTA_EXHAUSTED,
                    retryable=False,
                )
            delay = _retry_delay(body)
            return LLMProviderError(
                "Google is limiting image requests (HTTP 429).",
                provider=self.name,
                code=RATE_LIMITED,
                retryable=delay is None or delay <= MAX_RETRY_WAIT_SECONDS,
                retry_after=delay,
            )
        return LLMProviderError(
            f"Vertex image returned HTTP {exc.code}.",
            provider=self.name,
            retryable=exc.code == 408 or exc.code >= 500,
        )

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
