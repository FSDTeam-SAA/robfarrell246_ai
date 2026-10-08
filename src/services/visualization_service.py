"""Async concept visualization workflow: describe, edit, upload/fallback, and callback."""

import base64
import json
from typing import Any

from src.core.exceptions import AppError, ValidationError
from src.llm.base import ImageEditRequest
from src.llm.structured_output import StructuredOutputRunner
from src.models.analysis_model import VisualizationNarrativeOutput, VisualizationResult
from src.models.envelope_model import ModuleOutcome
from src.services.execution_service import error_info
from src.services.module_service import ModuleService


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
        callback_url: str,
        overrides: dict[str, Any] | None,
    ) -> str:
        """Validate the callback target and return an idempotent async job ID."""
        self._require_configured(
            self._runtime.llm,
            "ANTHROPIC_API_KEY and ANTHROPIC_MODEL",
        )
        self._require_configured(
            self._runtime.image,
            "GOOGLE_CLOUD_PROJECT, GOOGLE_CLOUD_LOCATION, "
            "GOOGLE_APPLICATION_CREDENTIALS, and VERTEX_IMAGE_MODEL",
        )
        self._require_configured(
            self._runtime.callbacks,
            "AI_CALLBACK_SIGNING_SECRET",
        )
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
            return await self._callback(job_id, callback_url, outcome)

        return self._runtime.jobs.start(
            module="visualize",
            request_id=request_id,
            work=work,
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
            source = await self._runtime.presigned.download_image(images[0]["url"])
            description = await StructuredOutputRunner(
                self._runtime.llm, self._runtime.prompts
            ).run(
                operation="visualization_architecture",
                output_model=VisualizationNarrativeOutput,
                task_template="analysis/visualization_architecture.v1.jinja",
                context={
                    "input_json": json.dumps(
                        {
                            "concept_id": concept.id,
                            "concept_name": concept.name,
                            "project": resolved_project.model_dump(),
                            "preserve_existing_structure": True,
                        },
                        default=str,
                    )
                },
                images=[source],
            )
            rendered = await self._runtime.image.edit_image(
                ImageEditRequest(
                    operation="visualization_edit",
                    source=source,
                    prompt=description.edit_prompt,
                    variations=self._runtime.settings.ai_render_variations,
                )
            )
            if output_upload_urls and len(output_upload_urls) != len(rendered.images):
                raise ValidationError(
                    "output_upload_urls must contain one URL per rendered variation.",
                    module="visualize",
                )
            uploaded_count = 0
            encoded: list[str] = []
            if output_upload_urls:
                for url, image in zip(output_upload_urls, rendered.images, strict=True):
                    await self._runtime.presigned.upload(url, image)
                    uploaded_count += 1
            else:
                encoded = [
                    base64.b64encode(image.data).decode("ascii") for image in rendered.images
                ]
            return VisualizationResult(
                images_base64=encoded,
                uploaded_count=uploaded_count,
                architecture_description=description.architecture_description,
            )

        return await self._run(
            request_id=request_id, module="visualize", overrides=overrides, work=work
        )

    async def _callback(
        self, job_id: str, callback_url: str, outcome: ModuleOutcome
    ) -> dict[str, Any]:
        payload = outcome.model_dump()
        payload["job_id"] = job_id
        try:
            await self._runtime.callbacks.send(callback_url, payload)
        except AppError as exc:
            outcome.errors.append(error_info(exc, "callback"))
            if outcome.results is not None:
                outcome.status = "partial"
            payload = outcome.model_dump()
            payload["job_id"] = job_id
        return payload
