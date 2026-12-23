"""Verify BackendClient, presigned URL I/O and signed callbacks against mocked HTTP."""

import json
from collections.abc import AsyncIterator

import httpx
import pytest
import respx

from src.core.exceptions import (
    BackendError,
    NotFoundError,
    ProviderError,
    ProviderNotConfiguredError,
    UnsafeUrlError,
    ValidationError,
)
from src.integrations.clients.backend_client import BackendClient
from src.integrations.clients.callback_client import CallbackClient
from src.integrations.clients.http_client import HttpClient
from src.integrations.clients.presigned_url_client import PresignedUrlClient
from src.models.image_model import ImageBlob
from src.utils.signing import verify_signature
from tests.fakes import PNG_BYTES

BACKEND = "https://backend.test"
BUCKET = "https://bucket.s3.amazonaws.com"


@pytest.fixture
async def http() -> AsyncIterator[HttpClient]:
    client = HttpClient(httpx.AsyncClient(), max_attempts=2)
    yield client
    await client.aclose()


@pytest.fixture(autouse=True)
def no_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("src.utils.retry.backoff_delay", lambda *a, **k: 0)


def backend(http: HttpClient, token: str = "tok") -> BackendClient:
    return BackendClient(
        http, base_url=BACKEND + "/", token=token, project_path="/internal/ai/projects/{project_id}"
    )


@respx.mock
async def test_backend_get_project_sends_bearer_token(http: HttpClient) -> None:
    route = respx.get(f"{BACKEND}/internal/ai/projects/p%2F1").mock(
        return_value=httpx.Response(200, json={"sqft": 2000})
    )
    assert await backend(http).get_project("p/1") == {"sqft": 2000}
    assert route.calls[0].request.headers["Authorization"] == "Bearer tok"


@respx.mock
async def test_backend_404_is_not_found_and_5xx_is_backend_error(http: HttpClient) -> None:
    respx.get(f"{BACKEND}/internal/ai/projects/missing").mock(return_value=httpx.Response(404))
    respx.get(f"{BACKEND}/internal/ai/projects/flaky").mock(return_value=httpx.Response(502))
    with pytest.raises(NotFoundError):
        await backend(http).get_project("missing")
    with pytest.raises(BackendError) as info:
        await backend(http).get_project("flaky")
    assert info.value.retryable is True


async def test_backend_not_configured(http: HttpClient) -> None:
    with pytest.raises(ProviderNotConfiguredError):
        await backend(http, token="").get_project("p")


@respx.mock
async def test_list_property_analyses_unwraps_page_without_token(http: HttpClient) -> None:
    route = respx.get(f"{BACKEND}/property-analyses", params={"page": "2", "limit": "50"}).mock(
        return_value=httpx.Response(
            200,
            json={
                "success": True,
                "meta": {"total": 3, "page": 2, "totalPages": 2},
                "data": [{"_id": "a"}, "junk"],
            },
        )
    )
    page = await backend(http, token="").list_property_analyses(page=2, limit=50)
    assert [item["_id"] for item in page.items] == ["a"]
    assert (page.total_pages, page.total) == (2, 3)
    assert "Authorization" not in route.calls[0].request.headers


@respx.mock
async def test_get_property_analysis_unwraps_data_and_maps_404(http: HttpClient) -> None:
    respx.get(f"{BACKEND}/property-analyses/a1").mock(
        return_value=httpx.Response(200, json={"success": True, "data": {"_id": "a1"}})
    )
    respx.get(f"{BACKEND}/property-analyses/gone").mock(return_value=httpx.Response(404))
    respx.get(f"{BACKEND}/property-analyses/odd").mock(
        return_value=httpx.Response(200, json={"success": True})
    )
    assert await backend(http).get_property_analysis("a1") == {"_id": "a1"}
    with pytest.raises(NotFoundError):
        await backend(http).get_property_analysis("gone")
    with pytest.raises(BackendError):
        await backend(http).get_property_analysis("odd")


@respx.mock
async def test_malformed_property_analysis_id_is_not_found(http: HttpClient) -> None:
    """The backend answers 400 for an id that is not a listing id; projects keep 400 as an error."""
    respx.get(f"{BACKEND}/property-analyses/string").mock(return_value=httpx.Response(400))
    respx.get(f"{BACKEND}/internal/ai/projects/bad").mock(return_value=httpx.Response(400))
    with pytest.raises(NotFoundError, match="'string' was not found"):
        await backend(http).get_property_analysis("string")
    with pytest.raises(BackendError):
        await backend(http).get_project("bad")


async def test_property_routes_need_base_url(http: HttpClient) -> None:
    client = BackendClient(http, base_url="", token="", project_path="/p/{project_id}")
    with pytest.raises(ProviderNotConfiguredError):
        await client.list_property_analyses(page=1, limit=10)


def presigned(http: HttpClient, max_bytes: int = 1024) -> PresignedUrlClient:
    return PresignedUrlClient(
        http, allowed_hosts=[".amazonaws.com"], allow_http=False, max_bytes=max_bytes
    )


@respx.mock
async def test_download_image_sniffs_type(http: HttpClient) -> None:
    respx.get(f"{BUCKET}/a").mock(
        return_value=httpx.Response(
            200, content=PNG_BYTES, headers={"content-type": "application/octet-stream"}
        )
    )
    blob = await presigned(http).download_image(f"{BUCKET}/a?X-Amz-Signature=abc")
    assert blob.mime_type == "image/png" and blob.data == PNG_BYTES


@respx.mock
async def test_download_rejects_non_image_and_oversize(http: HttpClient) -> None:
    respx.get(f"{BUCKET}/txt").mock(return_value=httpx.Response(200, content=b"hello"))
    respx.get(f"{BUCKET}/big").mock(return_value=httpx.Response(200, content=PNG_BYTES * 100))
    with pytest.raises(ValidationError):
        await presigned(http).download_image(f"{BUCKET}/txt")
    with pytest.raises(ValidationError):
        await presigned(http).download_image(f"{BUCKET}/big")


async def test_download_rejects_disallowed_host(http: HttpClient) -> None:
    with pytest.raises(UnsafeUrlError):
        await presigned(http).download_image("https://169.254.169.254/latest/meta-data")


@respx.mock
async def test_upload_puts_bytes(http: HttpClient) -> None:
    route = respx.put(f"{BUCKET}/out.png").mock(return_value=httpx.Response(200))
    await presigned(http).upload(
        f"{BUCKET}/out.png", ImageBlob(data=PNG_BYTES, mime_type="image/png")
    )
    assert route.calls[0].request.content == PNG_BYTES
    assert route.calls[0].request.headers["Content-Type"] == "image/png"


async def _no_sleep(_: float) -> None:
    return None


def callbacks(http: HttpClient, **kwargs: object) -> CallbackClient:
    return CallbackClient(
        http,
        secret=str(kwargs.get("secret", "cb-secret")),
        allowed_hosts=["backend.test"],
        allow_http=False,
        max_attempts=5,
        clock=lambda: 1700000000,
        sleep=_no_sleep,
    )


@respx.mock
async def test_callback_is_signed(http: HttpClient) -> None:
    route = respx.post(f"{BACKEND}/cb").mock(return_value=httpx.Response(204))
    await callbacks(http).send(f"{BACKEND}/cb", {"request_id": "r1", "status": "completed"})
    request = route.calls[0].request
    assert json.loads(request.content) == {"request_id": "r1", "status": "completed"}
    assert request.headers["X-Signature-Timestamp"] == "1700000000"
    assert verify_signature(
        "cb-secret", 1700000000, request.content, request.headers["X-Signature"]
    )


@respx.mock
async def test_callback_retries_until_success(http: HttpClient) -> None:
    route = respx.post(f"{BACKEND}/cb").mock(
        side_effect=[httpx.Response(500), httpx.Response(503), httpx.Response(200)]
    )
    await callbacks(http).send(f"{BACKEND}/cb", {"x": 1})
    assert route.call_count == 3


@respx.mock
async def test_callback_gives_up_after_five_attempts(http: HttpClient) -> None:
    route = respx.post(f"{BACKEND}/cb").mock(return_value=httpx.Response(500))
    with pytest.raises(ProviderError):
        await callbacks(http).send(f"{BACKEND}/cb", {"x": 1})
    assert route.call_count == 5


@respx.mock
async def test_callback_4xx_not_retried(http: HttpClient) -> None:
    route = respx.post(f"{BACKEND}/cb").mock(return_value=httpx.Response(400))
    with pytest.raises(ProviderError):
        await callbacks(http).send(f"{BACKEND}/cb", {"x": 1})
    assert route.call_count == 1


async def test_callback_host_allowlist_and_secret(http: HttpClient) -> None:
    with pytest.raises(UnsafeUrlError):
        await callbacks(http).send("https://attacker.test/cb", {})
    with pytest.raises(ProviderNotConfiguredError):
        await callbacks(http, secret="").send(f"{BACKEND}/cb", {})
