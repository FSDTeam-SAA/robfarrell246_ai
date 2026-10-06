"""Shared async HTTP client (timeouts, retries, size limits); provider parsing does not go here."""

from typing import Any

import httpx

from src.core.exceptions import ProviderError, ValidationError
from src.utils.retry import retry_async

RETRYABLE_STATUS = {408, 425, 429}


class HttpStatusError(ProviderError):
    """An upstream returned a non-2xx status."""

    def __init__(self, message: str, *, provider: str, status_code: int) -> None:
        self.status_code = status_code
        retryable = status_code in RETRYABLE_STATUS or status_code >= 500
        super().__init__(message, provider=provider, retryable=retryable)


def _retryable(exc: Exception) -> bool:
    return isinstance(exc, ProviderError) and exc.retryable


class HttpClient:
    """Thin wrapper over one shared `httpx.AsyncClient`.

    Error messages never include URLs, because some carry API keys or presigned signatures.
    """

    def __init__(self, client: httpx.AsyncClient, *, max_attempts: int) -> None:
        self._client = client
        self._max_attempts = max_attempts

    async def request(
        self,
        method: str,
        url: str,
        *,
        service: str,
        attempts: int | None = None,
        **kwargs: Any,
    ) -> httpx.Response:
        """Send a request, retrying network errors, 408/425/429 and 5xx with backoff."""

        async def once() -> httpx.Response:
            try:
                response = await self._client.request(method, url, **kwargs)
            except httpx.TimeoutException as exc:
                raise ProviderError(f"{service} timed out.", provider=service) from exc
            except httpx.TransportError as exc:
                raise ProviderError(f"{service} connection failed.", provider=service) from exc
            if not response.is_success:
                raise HttpStatusError(
                    f"{service} returned HTTP {response.status_code}.",
                    provider=service,
                    status_code=response.status_code,
                )
            return response

        return await retry_async(
            once, attempts=attempts or self._max_attempts, is_retryable=_retryable
        )

    async def download(self, url: str, *, service: str, max_bytes: int) -> tuple[bytes, str | None]:
        """GET a body of at most `max_bytes`; returns (bytes, content-type)."""

        async def once() -> tuple[bytes, str | None]:
            try:
                async with self._client.stream("GET", url) as response:
                    if not response.is_success:
                        raise HttpStatusError(
                            f"{service} returned HTTP {response.status_code}.",
                            provider=service,
                            status_code=response.status_code,
                        )
                    declared = int(response.headers.get("content-length") or 0)
                    if declared > max_bytes:
                        raise ValidationError(f"{service} body exceeds {max_bytes} bytes.")
                    chunks: list[bytes] = []
                    size = 0
                    async for chunk in response.aiter_bytes():
                        size += len(chunk)
                        if size > max_bytes:
                            raise ValidationError(f"{service} body exceeds {max_bytes} bytes.")
                        chunks.append(chunk)
                    return b"".join(chunks), response.headers.get("content-type")
            except httpx.TimeoutException as exc:
                raise ProviderError(f"{service} timed out.", provider=service) from exc
            except httpx.TransportError as exc:
                raise ProviderError(f"{service} connection failed.", provider=service) from exc

        return await retry_async(once, attempts=self._max_attempts, is_retryable=_retryable)

    async def aclose(self) -> None:
        """Close the underlying connection pool."""
        await self._client.aclose()
