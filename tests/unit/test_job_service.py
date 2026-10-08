"""Verify process-local async job state and request-id coalescing."""

import asyncio

from src.services.job_service import JobService


async def test_job_service_coalesces_duplicates_and_retains_result() -> None:
    service = JobService(max_concurrent=1, timeout_seconds=1, retention_seconds=60)
    calls = 0

    async def work(_: str) -> dict:
        nonlocal calls
        calls += 1
        await asyncio.sleep(0)
        return {
            "status": "completed",
            "request_id": "request-1",
            "results": {"ok": True},
            "errors": [],
            "usage": [],
            "config_version": "test",
            "prompt_version": "test",
        }

    first = service.start(module="analysis_run", request_id="request-1", work=work)
    second = service.start(module="analysis_run", request_id="request-1", work=work)
    assert first.job_id == second.job_id
    await asyncio.sleep(0.01)
    stored = service.get(first.job_id)
    assert calls == 1 and stored.status == "completed" and stored.result["results"] == {"ok": True}
