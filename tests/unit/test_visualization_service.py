"""Verify concept renderings: one picture per photo, partial failures, and job delivery."""

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest

from src.core.exceptions import LLMProviderError, UnsafeUrlError
from src.models.image_model import ImageBlob
from src.services.job_service import JobService
from src.services.runtime_service import RuntimeService
from src.services.visualization_service import VisualizationService
from tests.conftest import make_settings
from tests.fakes import PNG_BYTES

PROJECT = {"address": "100 Main St, Atlanta, GA", "sqft": 1800}


def photo(name: str, kind: str = "space_photo") -> dict[str, Any]:
    return {"url": f"https://res.cloudinary.com/demo/{name}.png", "kind": kind}


@pytest.fixture
def renderer(runtime: RuntimeService) -> RuntimeService:
    """A runtime whose photo downloads succeed, except for photos named "bad"."""

    async def download_image(url: str) -> ImageBlob:
        if "bad" in url:
            raise UnsafeUrlError("URL host is not in the allowlist.")
        return ImageBlob(data=PNG_BYTES, mime_type="image/png")

    runtime.presigned = SimpleNamespace(download_image=download_image)  # type: ignore[assignment]
    runtime.llm.responses = lambda _: {  # type: ignore[attr-defined]
        "view": "interior",
        "doors": ["glass entrance door, far left", "wooden door, back wall"],
        "windows": ["two fixed panels, right"],
        "fixed_elements": ["two round columns, center left"],
        "edit_prompt": "Add a counter.",
        "architecture_description": "A bright cafe.",
    }
    return runtime


async def render(runtime: RuntimeService, images: list[dict[str, Any]]) -> Any:
    return await VisualizationService(runtime).run(
        request_id="render-1",
        project=PROJECT,
        project_ref_id=None,
        concept_id="coffee_shop",
        images=images,
        output_upload_urls=[],
        overrides=None,
    )


async def test_one_photo_gets_the_configured_versions(renderer: RuntimeService) -> None:
    outcome = await render(renderer, [photo("a")])
    assert outcome.status == "completed"
    assert len(outcome.results.images_base64) == 2
    assert outcome.results.image_sources == [0, 0]


async def test_the_edit_keeps_the_building_and_names_the_concept(renderer: RuntimeService) -> None:
    await render(renderer, [photo("a")])
    prompt = renderer.image.requests[0].prompt  # type: ignore[attr-defined]
    assert "Coffee Shop" in prompt and "Add a counter." in prompt
    assert "- two round columns, center left" in prompt
    assert "Exactly 2 building doors" in prompt
    assert "1. glass entrance door, far left" in prompt and "2. wooden door, back wall" in prompt
    assert "Window: two fixed panels, right." in prompt
    assert "No readable text" in prompt


async def test_a_plan_without_a_design_is_asked_for_again(renderer: RuntimeService) -> None:
    good = renderer.llm.responses(None)  # type: ignore[attr-defined]
    renderer.llm.responses = [{**good, "edit_prompt": ""}, good]  # type: ignore[attr-defined]
    assert (await render(renderer, [photo("a")])).status == "completed"
    assert len(renderer.llm.requests) == 2  # type: ignore[attr-defined]
    assert "Add a counter." in renderer.image.requests[0].prompt  # type: ignore[attr-defined]


async def test_the_plan_gets_the_space_but_no_private_or_deal_facts(
    renderer: RuntimeService,
) -> None:
    await VisualizationService(renderer).run(
        request_id="render-2",
        project={**PROJECT, "owner_notes": "private wish", "asking_rent_psf": 44},
        project_ref_id=None,
        concept_id="coffee_shop",
        images=[photo("a")],
        output_upload_urls=[],
        overrides=None,
    )
    plan = renderer.llm.requests[0].user_prompt  # type: ignore[attr-defined]
    assert "1800" in plan and "Counter and bar" in plan
    assert "private wish" not in plan and "asking_rent" not in plan


async def test_every_photo_is_rendered_and_floor_plans_are_skipped(
    renderer: RuntimeService,
) -> None:
    outcome = await render(renderer, [photo("a"), photo("plan", "floor_plan"), photo("b")])
    assert outcome.status == "completed"
    assert outcome.results.image_sources == [0, 2]
    assert len(outcome.results.images_base64) == 2


async def test_a_bad_photo_does_not_lose_the_others(renderer: RuntimeService) -> None:
    outcome = await render(renderer, [photo("bad"), photo("b")])
    assert outcome.status == "partial"
    assert outcome.results.image_sources == [1]
    assert [error.code for error in outcome.errors] == ["unsafe_url"]


async def test_it_fails_with_the_reason_when_no_photo_works(renderer: RuntimeService) -> None:
    async def reject(_: Any) -> Any:
        raise LLMProviderError("Vertex image returned HTTP 401.", provider="x", retryable=False)

    renderer.image.edit_image = reject  # type: ignore[method-assign]
    outcome = await render(renderer, [photo("a"), photo("b")])
    assert outcome.status == "failed"
    assert outcome.results is None
    assert outcome.errors[0].code == "llm_provider_error"


async def test_a_timed_out_job_is_still_delivered() -> None:
    service = JobService(max_concurrent=1, timeout_seconds=0.01, retention_seconds=60)
    delivered: list[dict[str, Any]] = []

    async def work(_: str) -> dict[str, Any]:
        await asyncio.sleep(5)
        return {}

    async def deliver(payload: dict[str, Any]) -> dict[str, Any]:
        delivered.append(payload)
        return payload

    job = service.start(module="visualize", request_id="slow", work=work, deliver=deliver)
    await asyncio.sleep(0.1)
    assert service.get(job.job_id).status == "failed"
    assert [item["status"] for item in delivered] == ["failed"]
    assert delivered[0]["job_id"] == job.job_id
    assert delivered[0]["request_id"] == "slow"
    assert "timed out" in delivered[0]["errors"][0]["message"]


async def test_a_rejected_image_key_shows_in_health(runtime: RuntimeService) -> None:
    assert runtime.provider_status()["vertex_image"] == "ok"
    runtime.image.credentials_rejected = True
    assert runtime.provider_status()["vertex_image"] == "error"


def test_startup_warns_when_property_photos_are_blocked(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    warnings: list[str] = []
    monkeypatch.setattr(
        "src.services.runtime_service.logger.warning",
        lambda message, *args: warnings.append(message % args),
    )
    RuntimeService.build(make_settings(ai_fetch_allowed_hosts=".amazonaws.com"))
    assert any("res.cloudinary.com" in item for item in warnings)
    warnings.clear()
    RuntimeService.build(make_settings(ai_fetch_allowed_hosts=".amazonaws.com,res.cloudinary.com"))
    assert not any("res.cloudinary.com" in item for item in warnings)
