"""Verify small helpers: TTL cache, in-flight dedupe, retry, signing, URL guard, merging."""

import asyncio

import pytest

from src.core.exceptions import ProviderError, UnsafeUrlError, ValidationError
from src.utils.dict_utils import deep_merge, stable_hash
from src.utils.inflight_registry import InflightRegistry
from src.utils.retry import retry_async
from src.utils.signing import sign_payload, verify_signature
from src.utils.ttl_cache import TTLCache
from src.utils.url_guard import ensure_safe_url


def test_ttl_cache_expires_and_evicts_lru() -> None:
    now = [0.0]
    cache: TTLCache[int] = TTLCache(ttl_seconds=10, max_entries=2, clock=lambda: now[0])
    cache.set("a", 1)
    cache.set("b", 2)
    assert cache.get("a") == 1  # "a" becomes most recent
    cache.set("c", 3)  # evicts "b"
    assert cache.get("b") is None and cache.get("a") == 1
    now[0] = 11
    assert cache.get("a") is None


def test_ttl_cache_zero_ttl_disables() -> None:
    cache: TTLCache[int] = TTLCache(ttl_seconds=0)
    cache.set("a", 1)
    assert cache.get("a") is None


async def test_inflight_registry_runs_duplicates_once() -> None:
    registry: InflightRegistry[int] = InflightRegistry()
    calls = 0
    gate = asyncio.Event()

    async def work() -> int:
        nonlocal calls
        calls += 1
        await gate.wait()
        return 42

    first = asyncio.create_task(registry.run("req-1", work))
    second = asyncio.create_task(registry.run("req-1", work))
    await asyncio.sleep(0)
    assert registry.is_running("req-1")
    gate.set()
    assert await asyncio.gather(first, second) == [42, 42]
    assert calls == 1
    assert not registry.is_running("req-1")


async def _no_sleep(_: float) -> None:
    return None


async def test_retry_retries_retryable_then_succeeds() -> None:
    attempts = 0

    async def flaky() -> str:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise ProviderError("down", provider="x")
        return "ok"

    result = await retry_async(
        flaky, attempts=3, is_retryable=lambda e: isinstance(e, ProviderError), sleep=_no_sleep
    )
    assert result == "ok" and attempts == 3


async def test_retry_stops_on_non_retryable() -> None:
    attempts = 0

    async def broken() -> None:
        nonlocal attempts
        attempts += 1
        raise ValidationError("bad")

    with pytest.raises(ValidationError):
        await retry_async(broken, attempts=5, is_retryable=lambda e: False, sleep=_no_sleep)
    assert attempts == 1


def test_signature_round_trip() -> None:
    signature = sign_payload("secret", 1700000000, b'{"a":1}')
    assert signature.startswith("sha256=")
    assert verify_signature("secret", 1700000000, b'{"a":1}', signature)
    assert not verify_signature("secret", 1700000001, b'{"a":1}', signature)
    assert not verify_signature("other", 1700000000, b'{"a":1}', signature)


@pytest.mark.parametrize(
    ("url", "allowed", "allow_http"),
    [
        ("https://bucket.s3.amazonaws.com/a.jpg", [".amazonaws.com"], False),
        ("https://storage.example.com/a.jpg", [], False),
        ("http://localhost:9000/a.jpg", [], True),
    ],
)
def test_url_guard_accepts(url: str, allowed: list[str], allow_http: bool) -> None:
    assert ensure_safe_url(url, allowed, allow_http=allow_http) == url


@pytest.mark.parametrize(
    ("url", "allowed"),
    [
        ("http://bucket.s3.amazonaws.com/a.jpg", [".amazonaws.com"]),
        ("https://evil.example.com/a.jpg", [".amazonaws.com"]),
        ("https://amazonaws.com.evil.io/a.jpg", [".amazonaws.com"]),
        ("file:///etc/passwd", []),
    ],
)
def test_url_guard_rejects(url: str, allowed: list[str]) -> None:
    with pytest.raises(UnsafeUrlError):
        ensure_safe_url(url, allowed)


def test_deep_merge_and_stable_hash() -> None:
    merged = deep_merge({"a": {"b": 1, "c": 2}, "d": [1]}, {"a": {"b": 9}, "d": [2]})
    assert merged == {"a": {"b": 9, "c": 2}, "d": [2]}
    assert stable_hash({"x": 1, "y": 2}) == stable_hash({"y": 2, "x": 1})
