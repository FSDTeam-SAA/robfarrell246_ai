"""Space-plan orchestration with deterministic zones and low-confidence image notes."""

import json
from typing import Any

from src.analysis.narrative_facts import plain_facts
from src.analysis.space_planner import SpacePlanner
from src.core.exceptions import AppError
from src.llm.structured_output import StructuredOutputRunner
from src.models.analysis_model import SpaceNarrativeOutput, SpacePlanResult
from src.services.module_service import ModuleService


class SpacePlanService(ModuleService):
    """Create treemap-ready zones and label floor-plan observations as advisory."""

    async def run(
        self,
        *,
        request_id: str,
        project: dict | None,
        project_ref_id: str | None,
        concept_id: str | None,
        images: list[dict[str, Any]],
        overrides: dict | None,
    ) -> object:
        async def work(context: object) -> SpacePlanResult:
            from src.services.execution_service import ModuleContext

            ctx = context if isinstance(context, ModuleContext) else None
            if ctx is None:  # pragma: no cover
                raise RuntimeError("Space-plan execution context missing")
            resolved_project = await self._project(project, project_ref_id)
            concept = self._concept(ctx, resolved_project, concept_id)
            result = SpacePlanner().plan(
                project=resolved_project, concept=concept, config=ctx.config
            )
            floor_plan_images = []
            for image in images:
                if image.get("kind") != "floor_plan":
                    continue
                result.floor_plan_confidence = "low"
                try:
                    floor_plan_images.append(
                        await self._runtime.presigned.download_image(image["url"])
                    )
                except AppError as exc:
                    ctx.add_error(exc, "floor_plan_vision")
            if result.floor_plan_confidence == "low":
                result.floor_plan_notes = [
                    "Floor-plan image review is advisory and low confidence; "
                    "verify dimensions and code constraints."
                ]
            try:
                runner = StructuredOutputRunner(
                    self._runtime.llm,
                    self._runtime.prompts,
                )
                narrative = await runner.run(
                    operation="space_workflow",
                    output_model=SpaceNarrativeOutput,
                    task_template="analysis/space_workflow.v1.jinja",
                    context={"input_json": json.dumps(plain_facts(result.model_dump()))},
                    images=floor_plan_images,
                )
                result.workflow_notes = narrative.workflow_notes
                if floor_plan_images and narrative.floor_plan_notes:
                    result.floor_plan_notes = narrative.floor_plan_notes
            except AppError as exc:
                ctx.add_error(exc, "space_workflow")
            return result

        return await self._run(
            request_id=request_id, module="space_plan", overrides=overrides, work=work
        )
