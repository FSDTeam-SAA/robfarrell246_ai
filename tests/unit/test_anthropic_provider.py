"""Verify the Claude adapter's request shape, parsing, usage and error mapping (SDK mocked)."""

from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2
import pytest

from src.core.config import PROJECT_ROOT
from src.core.exceptions import LLMOutputError, LLMProviderError, ProviderNotConfiguredError
from src.core.pricing import load_pricing
from src.core.usage_collector import usage_scope
from src.llm.base import LLMRequest
from src.llm.providers.anthropic_provider import AnthropicProvider
from src.models.image_model import ImageBlob
from tests.fakes import PNG_BYTES

PRICING = load_pricing(PROJECT_ROOT / "configs" / "visionitforme" / "provider_pricing.yaml")
SCHEMA = {"type": "object", "properties": {"summary": {"type": "string"}}, "required": ["summary"]}


class FakeMessages:
    def __init__(self, result: Any) -> None:
        self.result = result
        self.kwargs: dict[str, Any] = {}

    async def create(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def make_response(text: str, stop_reason: str = "end_turn") -> SimpleNamespace:
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(
            input_tokens=100,
            output_tokens=20,
            cache_creation_input_tokens=0,
            cache_read_input_tokens=1000,
        ),
    )


def make_provider(
    result: Any, model: str = "claude-opus-5-5"
) -> tuple[AnthropicProvider, FakeMessages]:
    messages = FakeMessages(result)
    provider = AnthropicProvider(
        api_key="",
        model=model,
        effort="low",
        max_tokens=4000,
        timeout_seconds=30,
        max_retries=0,
        pricing=PRICING,
        client=SimpleNamespace(messages=messages),
    )
    return provider, messages


def make_request(images: list[ImageBlob] | None = None) -> LLMRequest:
    return LLMRequest(
        operation="market_summary",
        system_prompts=["static rules", "static taxonomy"],
        user_prompt="INPUT DATA",
        json_schema=SCHEMA,
        images=images or [],
    )


async def test_request_shape_caching_and_usage() -> None:
    provider, messages = make_provider(make_response('{"summary": "ok"}'))
    image = ImageBlob(data=PNG_BYTES, mime_type="image/png")
    with usage_scope() as usage:
        response = await provider.generate_json(make_request([image]))
    assert response.data == {"summary": "ok"}
    kwargs = messages.kwargs
    assert kwargs["model"] == "claude-opus-5-5"
    assert "temperature" not in kwargs
    assert kwargs["system"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in kwargs["system"][0]
    assert kwargs["output_config"]["effort"] == "low"
    assert kwargs["output_config"]["format"]["type"] == "json_schema"
    content = kwargs["messages"][0]["content"]
    assert content[0]["type"] == "image" and content[0]["source"]["media_type"] == "image/png"
    assert content[-1] == {"type": "text", "text": "INPUT DATA"}
    [record] = usage
    assert (
        record.provider == "anthropic" and record.input_tokens == 1100 and record.image_count == 1
    )
    assert record.est_cost_usd == pytest.approx((100 * 4 + 20 * 20 + 1000 * 0.2) / 1_000_000)


async def test_refusal_is_not_retryable() -> None:
    provider, _ = make_provider(make_response("", stop_reason="refusal"))
    with pytest.raises(LLMOutputError) as info:
        await provider.generate_json(make_request())
    assert info.value.retryable is False


async def test_invalid_json_is_retryable_output_error() -> None:
    provider, _ = make_provider(make_response("not json"))
    with pytest.raises(LLMOutputError) as info:
        await provider.generate_json(make_request())
    assert info.value.retryable is True


@pytest.mark.parametrize(("status", "retryable"), [(500, True), (429, True), (400, False)])
async def test_http_errors_map_to_provider_error(status: int, retryable: bool) -> None:
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    error = anthropic.APIStatusError(
        "boom", response=httpx2.Response(status, request=request), body=None
    )
    provider, _ = make_provider(error)
    with usage_scope() as usage, pytest.raises(LLMProviderError) as info:
        await provider.generate_json(make_request())
    assert info.value.retryable is retryable
    assert usage[0].status == "error"


async def test_not_configured_without_model() -> None:
    provider, _ = make_provider(make_response("{}"), model="")
    assert provider.is_configured is False
    with pytest.raises(ProviderNotConfiguredError):
        await provider.generate_json(make_request())
