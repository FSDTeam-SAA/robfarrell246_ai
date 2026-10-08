"""Concept-generation orchestration with deterministic filtering and ranking."""

import json

from src.analysis.concept_selector import ConceptSelector
from src.core.exceptions import AppError, LLMOutputError
from src.llm.structured_output import StructuredOutputRunner
from src.models.analysis_model import ConceptNarrativeOutput, ConceptRecommendation, MarketSnapshot
from src.services.module_service import ModuleService


class ConceptService(ModuleService):
    """Return top-ranked valid concepts and optional explanations for those IDs only."""

    async def run(
        self,
        *,
        request_id: str,
        project: dict | None,
        project_ref_id: str | None,
        market_snapshot: dict | None,
        overrides: dict | None,
    ) -> object:
        async def work(context: object) -> list[ConceptRecommendation]:
            from src.services.execution_service import ModuleContext

            ctx = context if isinstance(context, ModuleContext) else None
            if ctx is None:  # pragma: no cover
                raise RuntimeError("Concept execution context missing")
            resolved_project = await self._project(project, project_ref_id)
            market = MarketSnapshot.model_validate(market_snapshot) if market_snapshot else None
            selected = ConceptSelector().select(
                project=resolved_project, config=ctx.config, market=market, limit=3
            )
            allowed_ids = {candidate.concept_id for candidate in selected}
            try:
                narrative = await StructuredOutputRunner(
                    self._runtime.llm, self._runtime.prompts
                ).run(
                    operation="concept_rationale",
                    output_model=ConceptNarrativeOutput,
                    task_template="analysis/concept_rationale.v1.jinja",
                    context={"input_json": json.dumps([item.model_dump() for item in selected])},
                )
                unexpected = set(narrative.rationales) - allowed_ids
                if unexpected:
                    raise LLMOutputError(
                        "Concept rationale returned IDs outside the deterministic candidate list.",
                        retryable=True,
                    )
                for candidate in selected:
                    candidate.rationale = narrative.rationales.get(candidate.concept_id)
            except AppError as exc:
                ctx.add_error(exc, "concept_rationale")
            return selected

        return await self._run(
            request_id=request_id, module="concepts", overrides=overrides, work=work
        )
