"""Process-local async job registry with bounded concurrency and in-flight idempotency."""

import asyncio
import time
from collections.abc import Awaitable, Callable
from uuid import uuid4

from src.core.exceptions import JobError, NotFoundError
from src.core.logger import get_logger
from src.models.job_model import JobRecord

JobWork = Callable[[str], Awaitable[dict]]
# Sends a finished payload to the caller and returns it, with any delivery error added.
JobDelivery = Callable[[dict], Awaitable[dict]]
logger = get_logger(__name__)


class JobService:
    """Keep short-lived async job state in memory; never write user/job data to disk."""

    def __init__(
        self, *, max_concurrent: int, timeout_seconds: float, retention_seconds: int
    ) -> None:
        self._semaphore = asyncio.Semaphore(max_concurrent)
        self._timeout_seconds = timeout_seconds
        self._retention_seconds = retention_seconds
        self._jobs: dict[str, JobRecord] = {}
        self._keys: dict[str, str] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}

    def start(
        self,
        *,
        module: str,
        request_id: str,
        work: JobWork,
        deliver: JobDelivery | None = None,
    ) -> JobRecord:
        """Accept a job or return the retained job for the same module/request pair.

        `deliver` runs after the job ends for any reason, so a timeout is reported too.
        """
        self._purge_expired()
        key = f"{module}:{request_id}"
        existing_id = self._keys.get(key)
        if existing_id and (existing := self._jobs.get(existing_id)):
            return existing
        job = JobRecord(
            job_id=uuid4().hex,
            request_id=request_id,
            module=module,
            created_at=time.time(),
        )
        self._jobs[job.job_id] = job
        self._keys[key] = job.job_id
        self._tasks[job.job_id] = asyncio.create_task(self._execute(job.job_id, work, deliver))
        return job

    def get(self, job_id: str) -> JobRecord:
        """Return current job state or a typed not-found error."""
        self._purge_expired()
        try:
            return self._jobs[job_id]
        except KeyError as exc:
            raise NotFoundError("Async job was not found or has expired.") from exc

    async def _execute(self, job_id: str, work: JobWork, deliver: JobDelivery | None) -> None:
        job = self._jobs[job_id]
        job.status = "running"
        try:
            async with self._semaphore:
                result = await asyncio.wait_for(work(job_id), timeout=self._timeout_seconds)
        except TimeoutError:
            result = self._error_result(job, "Async job timed out.", retryable=True)
        except Exception as exc:  # noqa: BLE001 - keep background errors observable to clients
            error = exc if isinstance(exc, JobError) else JobError("Async job failed.")
            result = self._error_result(job, error.message, retryable=error.retryable)
        try:
            if deliver:
                result = await deliver(result)
        except Exception:  # noqa: BLE001 - the result stays readable through GET /v1/jobs
            logger.exception("job delivery failed module=%s", job.module)
        finally:
            job.result = result
            job.status = result.get("status", "failed")
            self._tasks.pop(job_id, None)

    @staticmethod
    def _error_result(job: JobRecord, message: str, *, retryable: bool) -> dict:
        return {
            "request_id": job.request_id,
            "job_id": job.job_id,
            "status": "failed",
            "results": None,
            "errors": [
                {
                    "module": job.module,
                    "code": "job_failed",
                    "message": message,
                    "retryable": retryable,
                }
            ],
            "usage": [],
            "total_tokens": 0,
            "config_version": "unknown",
            "prompt_version": "unknown",
        }

    def _purge_expired(self) -> None:
        cutoff = time.time() - self._retention_seconds
        expired = [job_id for job_id, job in self._jobs.items() if job.created_at < cutoff]
        for job_id in expired:
            job = self._jobs.pop(job_id)
            self._keys.pop(f"{job.module}:{job.request_id}", None)
            task = self._tasks.pop(job_id, None)
            if task and not task.done():
                task.cancel()
