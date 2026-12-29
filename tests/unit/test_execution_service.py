"""Verify the common envelope: status, errors, usage, versions and in-flight dedupe."""

import asyncio

import pytest

from src.core.exceptions import NotFoundError, ProviderError, ValidationError
from src.core.usage_collector import UsageRecord, record_usage
from src.models.domain_config_model import ConfigOverrides
from src.services.execution_service import ExecutionService, ModuleContext
from src.services.project_service import ProjectService
from src.services.runtime_service import RuntimeService
from tests.fakes import FakeBackend


async def test_completed_outcome_carries_usage_and_versions(runtime: RuntimeService) -> None:
    async def work(ctx: ModuleContext) -> dict[str, int]:
        record_usage(UsageRecord(provider="p", operation="o", input_tokens=120, output_tokens=30))
        record_usage(UsageRecord(provider="q", operation="o", output_tokens=7, status="error"))
        return {"score": 80}

    outcome = await ExecutionService(runtime).run(
        request_id="r1", module="m", overrides=None, work=work
    )
    assert outcome.status == "completed"
    assert outcome.results == {"score": 80}
    assert [u.provider for u in outcome.usage] == ["p", "q"]
    assert outcome.total_tokens == 157
    assert outcome.model_dump()["total_tokens"] == 157
    assert outcome.config_version == "2026.12.2-placeholder"
    assert outcome.prompt_version == "2026.12.3"


async def test_app_error_yields_failed_outcome(runtime: RuntimeService) -> None:
    async def work(ctx: ModuleContext) -> None:
        raise ProviderError("Places down", provider="google_places", module="market")

    outcome = await ExecutionService(runtime).run(
        request_id="r2", module="m", overrides=None, work=work
    )
    assert outcome.status == "failed" and outcome.results is None
    assert outcome.errors[0].module == "market" and outcome.errors[0].retryable is True


async def test_unexpected_error_is_enveloped(runtime: RuntimeService) -> None:
    async def work(ctx: ModuleContext) -> None:
        raise RuntimeError("bug")

    outcome = await ExecutionService(runtime).run(
        request_id="r3", module="m", overrides=None, work=work
    )
    assert outcome.status == "failed" and outcome.errors[0].code == "internal_error"


async def test_non_fatal_errors_make_partial(runtime: RuntimeService) -> None:
    async def work(ctx: ModuleContext) -> dict[str, str]:
        ctx.add_error(ProviderError("routes down", provider="google_routes"), module="routes")
        return {"partial": "yes"}

    outcome = await ExecutionService(runtime).run(
        request_id="r4", module="m", overrides=None, work=work
    )
    assert outcome.status == "partial" and outcome.errors[0].module == "routes"


async def test_invalid_overrides_fail_with_config_error(runtime: RuntimeService) -> None:
    async def work(ctx: ModuleContext) -> str:
        return "unreachable"

    outcome = await ExecutionService(runtime).run(
        request_id="r5", module="m", overrides=ConfigOverrides(concept_ids=["nope"]), work=work
    )
    assert outcome.status == "failed" and outcome.errors[0].code == "config_error"


async def test_override_version_echoed(runtime: RuntimeService) -> None:
    async def work(ctx: ModuleContext) -> str:
        return ctx.config.config_version

    outcome = await ExecutionService(runtime).run(
        request_id="r6", module="m", overrides=ConfigOverrides(version="admin-3"), work=work
    )
    assert outcome.results == "admin-3" and outcome.config_version == "admin-3"


async def test_duplicate_request_id_runs_once(runtime: RuntimeService) -> None:
    calls = 0
    gate = asyncio.Event()

    async def work(ctx: ModuleContext) -> int:
        nonlocal calls
        calls += 1
        await gate.wait()
        return calls

    service = ExecutionService(runtime)
    first = asyncio.create_task(
        service.run(request_id="dup", module="m", overrides=None, work=work)
    )
    second = asyncio.create_task(
        service.run(request_id="dup", module="m", overrides=None, work=work)
    )
    await asyncio.sleep(0)
    gate.set()
    outcomes = await asyncio.gather(first, second)
    assert calls == 1 and outcomes[0] == outcomes[1]


async def test_project_service_resolves_inline_and_ref(runtime: RuntimeService) -> None:
    runtime.backend = FakeBackend({"p1": {"sqft": 2400, "state_code": "GA"}})  # type: ignore[assignment]
    service = ProjectService(runtime)
    assert (await service.resolve({"sqft": 1000}, None)).sqft == 1000
    assert (await service.resolve(None, "p1")).state_code == "GA"
    with pytest.raises(NotFoundError):
        await service.resolve(None, "missing")


@pytest.mark.parametrize(
    ("inline", "message"),
    [(None, "required"), ({"sqft": -5}, "sqft"), ({"lat": 1.0}, "lat and lng")],
)
async def test_project_service_rejects_invalid(
    runtime: RuntimeService, inline: dict[str, object] | None, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        await ProjectService(runtime).resolve(inline, None)
