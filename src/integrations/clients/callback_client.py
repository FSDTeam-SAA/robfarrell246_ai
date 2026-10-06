"""Deliver HMAC-signed job results to backend callbacks; job orchestration does not belong here."""

import json
import time
from collections.abc import Awaitable, Callable
from typing import Any

from src.core.exceptions import ProviderError, ProviderNotConfiguredError
from src.core.logger import get_logger
from src.integrations.clients.http_client import HttpClient
from src.utils.retry import retry_async
from src.utils.signing import SIGNATURE_HEADER, TIMESTAMP_HEADER, sign_payload
from src.utils.url_guard import ensure_safe_url

SERVICE = "callback"
logger = get_logger(__name__)


def encode_payload(payload: dict[str, Any]) -> bytes:
    """Serialise a callback body exactly once so the signature covers the sent bytes."""
    return json.dumps(payload, separators=(",", ":"), default=str).encode()


class CallbackClient:
    """POST signed JSON with up to `max_attempts` tries and exponential backoff."""

    def __init__(
        self,
        http: HttpClient,
        *,
        secret: str,
        allowed_hosts: list[str],
        allow_http: bool,
        max_attempts: int,
        base_delay: float = 1.0,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], Awaitable[None]] | None = None,
    ) -> None:
        self._http = http
        self._secret = secret
        self._allowed_hosts = allowed_hosts
        self._allow_http = allow_http
        self._max_attempts = max_attempts
        self._base_delay = base_delay
        self._clock = clock
        self._sleep = sleep

    @property
    def is_configured(self) -> bool:
        return bool(self._secret)

    def check_url(self, url: str) -> None:
        """Validate a callback URL up front, before accepting an async job."""
        ensure_safe_url(url, self._allowed_hosts, allow_http=self._allow_http)

    async def send(self, url: str, payload: dict[str, Any]) -> None:
        """Deliver once successfully or raise after the final attempt; 4xx is not retried."""
        if not self.is_configured:
            raise ProviderNotConfiguredError("AI_CALLBACK_SIGNING_SECRET is not set.")
        self.check_url(url)
        body = encode_payload(payload)

        async def attempt() -> None:
            timestamp = int(self._clock())
            headers = {
                "Content-Type": "application/json",
                TIMESTAMP_HEADER: str(timestamp),
                SIGNATURE_HEADER: sign_payload(self._secret, timestamp, body),
            }
            await self._http.request(
                "POST", url, service=SERVICE, attempts=1, content=body, headers=headers
            )

        kwargs: dict[str, Any] = {"sleep": self._sleep} if self._sleep else {}
        await retry_async(
            attempt,
            attempts=self._max_attempts,
            is_retryable=lambda exc: isinstance(exc, ProviderError) and exc.retryable,
            base_delay=self._base_delay,
            **kwargs,
        )
        logger.info("callback delivered")
