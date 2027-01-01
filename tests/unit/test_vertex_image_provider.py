"""Verify the Vertex image adapter (google-genai client mocked)."""

from types import SimpleNamespace
from typing import Any

import pytest
from google.genai import errors as genai_errors

from src.core.config import PROJECT_ROOT
from src.core.exceptions import LLMProviderError
from src.core.pricing import load_pricing
from src.core.usage_collector import usage_scope
from src.llm.base import ImageEditRequest
from src.llm.providers.vertex_image_provider import VertexImageProvider
from src.models.image_model import ImageBlob
from src.utils.retry import retry_async
from tests.fakes import PNG_BYTES

PRICING = load_pricing(PROJECT_ROOT / "configs" / "visionitforme" / "provider_pricing.yaml")


def image_response() -> SimpleNamespace:
    part = SimpleNamespace(inline_data=SimpleNamespace(data=b"render", mime_type="image/png"))
    return SimpleNamespace(
        candidates=[SimpleNamespace(content=SimpleNamespace(parts=[part]))],
        usage_metadata=SimpleNamespace(prompt_token_count=300, candidates_token_count=1290),
    )


class FakeModels:
    def __init__(self, results: list[Any]) -> None:
        self.results = results
        self.calls: list[dict[str, Any]] = []

    async def generate_content(self, **kwargs: Any) -> Any:
        self.calls.append(kwargs)
        result = self.results.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def make_provider(results: list[Any], **options: Any) -> tuple[VertexImageProvider, FakeModels]:
    models = FakeModels(results)
    provider = VertexImageProvider(
        api_key="test-google-key",
        model="test-image-model",
        timeout_seconds=5,
        pricing=PRICING,
        client=SimpleNamespace(aio=SimpleNamespace(models=models)),
        **options,
    )
    return provider, models


def edit_request(variations: int) -> ImageEditRequest:
    return ImageEditRequest(
        operation="visualize",
        source=ImageBlob(data=PNG_BYTES, mime_type="image/png"),
        prompt="add coffee shop finishes",
        variations=variations,
    )


@pytest.fixture(autouse=True)
def no_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("src.utils.retry.backoff_delay", lambda *a, **k: 0)


async def test_renders_each_variation_and_records_usage() -> None:
    provider, models = make_provider([image_response(), image_response()])
    with usage_scope() as usage:
        result = await provider.edit_image(edit_request(2))
    assert [img.data for img in result.images] == [b"render", b"render"]
    assert models.calls[0]["model"] == "test-image-model"
    assert models.calls[0]["config"].response_modalities == ["IMAGE"]
    assert len(usage) == 2 and all(u.image_count == 1 for u in usage)
    assert usage[0].est_cost_usd == pytest.approx(0.0504)


async def test_a_picture_size_is_sent_only_when_it_is_set() -> None:
    provider, models = make_provider([image_response()])
    await provider.edit_image(edit_request(1))
    assert models.calls[0]["config"].image_config is None
    provider, models = make_provider([image_response()], image_size="2K")
    await provider.edit_image(edit_request(1))
    assert models.calls[0]["config"].image_config.image_size == "2K"


async def test_retries_server_errors_up_to_three_attempts() -> None:
    server_error = genai_errors.ServerError(503, {"error": {"message": "busy"}})
    provider, models = make_provider([server_error, server_error, image_response()])
    result = await provider.edit_image(edit_request(1))
    assert len(result.images) == 1 and len(models.calls) == 3


async def test_gives_up_after_three_attempts() -> None:
    server_error = genai_errors.ServerError(503, {"error": {"message": "busy"}})
    provider, models = make_provider([server_error] * 3)
    with pytest.raises(LLMProviderError):
        await provider.edit_image(edit_request(1))
    assert len(models.calls) == 3


async def test_client_error_not_retried() -> None:
    client_error = genai_errors.ClientError(400, {"error": {"message": "bad"}})
    provider, models = make_provider([client_error])
    with pytest.raises(LLMProviderError) as info:
        await provider.edit_image(edit_request(1))
    assert info.value.retryable is False and len(models.calls) == 1


async def test_a_rejected_key_is_remembered_until_a_call_succeeds() -> None:
    denied = genai_errors.ClientError(401, {"error": {"message": "no"}})
    provider, _ = make_provider([denied, image_response()])
    with pytest.raises(LLMProviderError):
        await provider.edit_image(edit_request(1))
    assert provider.credentials_rejected is True
    await provider.edit_image(edit_request(1))
    assert provider.credentials_rejected is False


def quota_error(message: str, *details: dict[str, Any]) -> genai_errors.ClientError:
    body = {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": message}
    return genai_errors.ClientError(429, {"error": {**body, "details": list(details)}})


@pytest.mark.parametrize(
    "error",
    [
        quota_error("Quota exceeded for metric: free_tier_requests, limit: 0, model: x"),
        quota_error("Quota exceeded", {"violations": [{"quotaId": "RequestsPerDayPerModel"}]}),
    ],
)
async def test_used_up_quota_is_not_retried(error: genai_errors.ClientError) -> None:
    provider, models = make_provider([error])
    with pytest.raises(LLMProviderError) as info:
        await provider.edit_image(edit_request(1))
    assert info.value.code == "image_quota_exhausted" and info.value.retryable is False
    assert len(models.calls) == 1


async def test_minute_limit_waits_as_long_as_google_asks(monkeypatch: pytest.MonkeyPatch) -> None:
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setitem(retry_async.__kwdefaults__, "sleep", sleep)
    busy = quota_error("Too many, limit: 10, model: x", {"retryDelay": "7s"})
    provider, models = make_provider([busy, image_response()])
    await provider.edit_image(edit_request(1))
    assert waits == [7.0] and len(models.calls) == 2


async def test_a_long_wait_is_reported_instead_of_waited_for() -> None:
    provider, models = make_provider([quota_error("Too many", {"retryDelay": "90s"})])
    with pytest.raises(LLMProviderError) as info:
        await provider.edit_image(edit_request(1))
    assert info.value.code == "image_rate_limited" and len(models.calls) == 1


async def test_an_unknown_gemini_key_counts_as_rejected() -> None:
    invalid = genai_errors.ClientError(
        400, {"error": {"message": "bad key", "details": [{"reason": "API_KEY_INVALID"}]}}
    )
    provider, _ = make_provider([invalid])
    with pytest.raises(LLMProviderError) as info:
        await provider.edit_image(edit_request(1))
    assert info.value.code == "image_key_rejected" and provider.credentials_rejected is True
