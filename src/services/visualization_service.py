"""Async concept visualization workflow: describe, edit, upload/fallback, and callback."""

import asyncio
import base64
import json
from dataclasses import dataclass
from typing import Any

from src.core.exceptions import AppError, ValidationError
from src.llm.base import ImageEditRequest
from src.llm.structured_output import StructuredOutputRunner
from src.models.analysis_model import VisualizationNarrativeOutput, VisualizationResult
from src.models.domain_config_model import ConceptDefinition
from src.models.envelope_model import ModuleOutcome
from src.models.image_model import ImageBlob
from src.models.project_model import Project
from src.services.module_service import ModuleService

# Each photo is one Claude call plus one image call; more at once only invites rate limits.
MAX_PARALLEL_PHOTOS = 3


@dataclass(frozen=True)
class RenderedPhoto:
    """The pictures made from one source photo."""

    source_index: int
    images: list[ImageBlob]
    description: str


class VisualizationService(ModuleService):
    """Produce labelled AI concept visualizations in a bounded in-process job."""

    def submit(
        self,
        *,
        request_id: str,
        project: dict[str, Any] | None,
        project_ref_id: str | None,
        concept_id: str | None,
        images: list[dict[str, Any]],
        output_upload_urls: list[str],
        callback_url: str | None,
        overrides: dict[str, Any] | None,
    ) -> str:
        """Return an idempotent async job ID; without a callback the job is poll-only."""
        self._require_configured(
            self._runtime.llm,
            "ANTHROPIC_API_KEY and ANTHROPIC_MODEL",
        )
        self._require_configured(
            self._runtime.image,
            "GOOGLE_API_KEY and VERTEX_IMAGE_MODEL",
        )
        if callback_url:
            self._require_configured(self._runtime.callbacks, "AI_CALLBACK_SIGNING_SECRET")
            self._runtime.callbacks.check_url(callback_url)

        async def work(job_id: str) -> dict[str, Any]:
            outcome = await self.run(
                request_id=request_id,
                project=project,
                project_ref_id=project_ref_id,
                concept_id=concept_id,
                images=images,
                output_upload_urls=output_upload_urls,
                overrides=overrides,
            )
            payload = outcome.model_dump()
            payload["job_id"] = job_id
            return payload

        return self._runtime.jobs.start(
            module="visualize",
            request_id=request_id,
            work=work,
            deliver=self._delivery(callback_url),
        ).job_id

    async def run(
        self,
        *,
        request_id: str,
        project: dict[str, Any] | None,
        project_ref_id: str | None,
        concept_id: str | None,
        images: list[dict[str, Any]],
        output_upload_urls: list[str],
        overrides: dict[str, Any] | None,
    ) -> ModuleOutcome:
        """Run the visualization workflow inside the common idempotent module envelope."""

        async def work(context: object) -> VisualizationResult:
            from src.services.execution_service import ModuleContext

            ctx = context if isinstance(context, ModuleContext) else None
            if ctx is None:  # pragma: no cover
                raise RuntimeError("Visualization execution context missing")
            resolved_project = await self._project(project, project_ref_id)
            concept = self._concept(ctx, resolved_project, concept_id)
            if not images:
                raise ValidationError(
                    "At least one source image is required for visualization.",
                    module="visualize",
                )
            photos = [
                (index, image)
                for index, image in enumerate(images)
                if image.get("kind") != "floor_plan"
            ]
            if not photos:
                raise ValidationError(
                    "A photo of the space is required; a floor plan alone cannot be rendered.",
                    module="visualize",
                )
            # One photo gets the configured number of versions; several photos get one each.
            variations = self._runtime.settings.ai_render_variations if len(photos) == 1 else 1
            limit = asyncio.Semaphore(MAX_PARALLEL_PHOTOS)
            templates = ctx.config.config.zone_templates
            zones = [zone.label for zone in templates[concept.zone_template_id].zones]

            async def render(index: int, image: dict[str, Any]) -> RenderedPhoto | AppError:
                async with limit:
                    try:
                        return await self._render_photo(
                            index, image["url"], concept, zones, resolved_project, variations
                        )
                    except AppError as exc:
                        return exc

            finished = await asyncio.gather(*(render(index, image) for index, image in photos))
            rendered = [item for item in finished if isinstance(item, RenderedPhoto)]
            failures = [item for item in finished if isinstance(item, AppError)]
            if not rendered:
                raise failures[0]
            for failure in failures:
                ctx.add_error(failure)
            blobs = [blob for photo in rendered for blob in photo.images]
            if output_upload_urls and len(output_upload_urls) != len(blobs):
                raise ValidationError(
                    "output_upload_urls must contain one URL per rendered variation.",
                    module="visualize",
                )
            uploaded_count = 0
            encoded: list[str] = []
            if output_upload_urls:
                for url, blob in zip(output_upload_urls, blobs, strict=True):
                    await self._runtime.presigned.upload(url, blob)
                    uploaded_count += 1
            else:
                encoded = [base64.b64encode(blob.data).decode("ascii") for blob in blobs]
            return VisualizationResult(
                images_base64=encoded,
                uploaded_count=uploaded_count,
                architecture_description=rendered[0].description,
                image_sources=[photo.source_index for photo in rendered for _ in photo.images],
            )

        return await self._run(
            request_id=request_id, module="visualize", overrides=overrides, work=work
        )

    async def _render_photo(
        self,
        index: int,
        url: str,
        concept: ConceptDefinition,
        zones: list[str],
        project: Project,
        variations: int,
    ) -> RenderedPhoto:
        """Plan the concept for one photo, then edit that photo."""
        source = await self._runtime.presigned.download_image(url)
        description = await StructuredOutputRunner(self._runtime.llm, self._runtime.prompts).run(
            operation="visualization_architecture",
            output_model=VisualizationNarrativeOutput,
            task_template="analysis/visualization_architecture.v3.jinja",
            context={
                "input_json": json.dumps(
                    {
                        "concept_id": concept.id,
                        "concept_name": concept.name,
                        "zones": zones,
                        # Only what can be seen. The description is shown in shared reports, so
                        # the private notes and deal terms stay out.
                        "space": project.model_dump(include={"sqft", "ceiling_ft", "condition"}),
                    },
                    default=str,
                )
            },
            images=[source],
        )
        result = await self._runtime.image.edit_image(
            ImageEditRequest(
                operation="visualization_edit",
                source=source,
                prompt=self._runtime.prompts.render(
                    "analysis/visualization_edit.v2.jinja",
                    concept_name=concept.name,
                    view=description.view,
                    doors=description.doors,
                    windows=description.windows,
                    fixed_elements=description.fixed_elements,
                    edit_prompt=description.edit_prompt,
                ),
                variations=variations,
            )
        )
        return RenderedPhoto(index, result.images, description.architecture_description)
