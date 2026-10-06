"""Claude adapter for structured JSON and vision; prompts and domain logic do not belong here."""

import base64
import json
import time
from typing import Any

import anthropic

from src.core.exceptions import LLMOutputError, LLMProviderError, ProviderNotConfiguredError
from src.core.logger import get_logger
from src.core.pricing import PricingTable
from src.core.usage_collector import UsageRecord, record_usage
from src.llm.base import LLMProvider, LLMRequest, LLMResponse

logger = get_logger(__name__)
RETRYABLE_STATUS = {408, 409, 429}


class AnthropicProvider(LLMProvider):
    """Claude via the official `anthropic` SDK using `output_config.format` JSON schemas."""

    name = "anthropic"

    def __init__(
        self,
        *,
        api_key: str,
        model: str,
        effort: str,
        max_tokens: int,
        timeout_seconds: float,
        max_retries: int,
        pricing: PricingTable,
        client: Any | None = None,
    ) -> None:
        self._model = model
        self._effort = effort
        self._max_tokens = max_tokens
        self._pricing = pricing
        self._client = client
        if self._client is None and api_key:
            self._client = anthropic.AsyncAnthropic(
                api_key=api_key, timeout=timeout_seconds, max_retries=max_retries
            )

    @property
    def is_configured(self) -> bool:
        return self._client is not None and bool(self._model)

    async def generate_json(self, request: LLMRequest) -> LLMResponse:
        """Call Claude once; static system blocks are cached, output is schema-constrained JSON."""
        if not self.is_configured:
            raise ProviderNotConfiguredError("Anthropic is not configured (key/model missing).")
        output_config: dict[str, Any] = {
            "format": {
                "type": "json_schema",
                "schema": anthropic.transform_schema(request.json_schema),
            }
        }
        if self._effort:
            output_config["effort"] = self._effort
        started = time.perf_counter()
        try:
            response = await self._client.messages.create(  # type: ignore[union-attr]
                model=self._model,
                max_tokens=request.max_tokens or self._max_tokens,
                system=self._system_blocks(request.system_prompts),
                messages=[{"role": "user", "content": self._user_content(request)}],
                output_config=output_config,
            )
        except anthropic.APIStatusError as exc:
            self._record(request, started, status="error")
            retryable = exc.status_code in RETRYABLE_STATUS or exc.status_code >= 500
            raise LLMProviderError(
                f"Anthropic returned HTTP {exc.status_code}.",
                provider=self.name,
                retryable=retryable,
            ) from exc
        except anthropic.APIConnectionError as exc:
            self._record(request, started, status="error")
            raise LLMProviderError("Anthropic connection failed.", provider=self.name) from exc
        self._record(request, started, usage=response.usage)
        return LLMResponse(data=self._parse(response), model=self._model)

    @staticmethod
    def _system_blocks(prompts: list[str]) -> list[dict[str, Any]]:
        blocks: list[dict[str, Any]] = [{"type": "text", "text": text} for text in prompts]
        if blocks:
            blocks[-1]["cache_control"] = {"type": "ephemeral"}
        return blocks

    @staticmethod
    def _user_content(request: LLMRequest) -> list[dict[str, Any]]:
        content: list[dict[str, Any]] = [
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": image.mime_type,
                    "data": base64.standard_b64encode(image.data).decode("ascii"),
                },
            }
            for image in request.images
        ]
        content.append({"type": "text", "text": request.user_prompt})
        return content

    def _parse(self, response: Any) -> dict[str, Any]:
        if response.stop_reason == "refusal":
            raise LLMOutputError("The model declined this request.", retryable=False)
        if response.stop_reason == "max_tokens":
            raise LLMOutputError("The model response was truncated.", retryable=True)
        text = next((b.text for b in response.content if b.type == "text"), "")
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMOutputError("The model returned invalid JSON.", retryable=True) from exc
        if not isinstance(data, dict):
            raise LLMOutputError("The model returned a non-object JSON value.", retryable=True)
        return data

    def _record(
        self, request: LLMRequest, started: float, *, usage: Any = None, status: str = "ok"
    ) -> None:
        uncached = getattr(usage, "input_tokens", 0) or 0
        cache_write = getattr(usage, "cache_creation_input_tokens", 0) or 0
        cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
        output = getattr(usage, "output_tokens", 0) or 0
        record_usage(
            UsageRecord(
                provider=self.name,
                operation=request.operation,
                model=self._model,
                input_tokens=uncached + cache_write + cache_read,
                output_tokens=output,
                image_count=len(request.images),
                latency_ms=int((time.perf_counter() - started) * 1000),
                est_cost_usd=self._pricing.llm_cost(
                    self._model, uncached, output, cache_write, cache_read
                ),
                status="ok" if status == "ok" else "error",
            )
        )
        logger.info(
            "llm call operation=%s status=%s in=%d out=%d cache_read=%d",
            request.operation,
            status,
            uncached,
            output,
            cache_read,
        )
