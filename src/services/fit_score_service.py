"""Fit-score orchestration; deterministic scoring precedes optional Claude explanation."""

import json

from src.analysis.fit_scorer import FitScorer
from src.core.exceptions import AppError
from src.llm.structured_output import StructuredOutputRunner
from src.models.analysis_model import FitNarrativeOutput, FitScoreResult, MarketSnapshot
from src.services.module_service import ModuleService


class FitScoreService(ModuleService):
    """Calculate a weighted fit score and attach only explanatory LLM output."""

    async def run(
        self,
        *,
        request_id: str,
        project: dict | None,
        project_ref_id: str | None,
        concept_id: str | None,
        market_snapshot: dict | None,
        overrides: dict | None,
    ) -> object:
        async def work(context: object) -> FitScoreResult:
            from src.services.execution_service import ModuleContext

            ctx = context if isinstance(context, ModuleContext) else None
            if ctx is None:  # pragma: no cover
                raise RuntimeError("Fit-score execution context missing")
            resolved_project = await self._project(project, project_ref_id)
            concept = self._concept(ctx, resolved_project, concept_id)
            market = MarketSnapshot.model_validate(market_snapshot) if market_snapshot else None
            result = FitScorer().score(
                project=resolved_project,
                concept=concept,
                weights=ctx.config.config.scoring_weights,
                market=market,
            )
            try:
                narrative = await StructuredOutputRunner(
                    self._runtime.llm, self._runtime.prompts
                ).run(
                    operation="fit_explanation",
                    output_model=FitNarrativeOutput,
                    task_template="analysis/fit_explanation.v1.jinja",
                    context={"input_json": json.dumps(result.model_dump())},
                )
                result.strengths = narrative.strengths
                result.weaknesses = narrative.weaknesses
                result.risks = narrative.risks
                result.reasons = narrative.reasons
            except AppError as exc:
                ctx.add_error(exc, "fit_explanation")
            return result

        return await self._run(
            request_id=request_id, module="fit_score", overrides=overrides, work=work
        )
