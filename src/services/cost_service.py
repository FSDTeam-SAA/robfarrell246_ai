"""Cost-estimate orchestration; deterministic price range with validated narrative drivers."""

import json

from src.analysis.cost_estimator import CostEstimator
from src.analysis.narrative_facts import plain_facts
from src.analysis.number_validator import allowed_numbers, validate_narrative_numbers
from src.core.exceptions import AppError, LLMOutputError
from src.llm.structured_output import StructuredOutputRunner
from src.models.analysis_model import CostEstimateResult, CostNarrativeOutput
from src.services.module_service import ModuleService


class CostService(ModuleService):
    """Estimate cost first, then regenerate once if an LLM driver invents a dollar figure."""

    async def run(
        self,
        *,
        request_id: str,
        project: dict | None,
        project_ref_id: str | None,
        concept_id: str | None,
        overrides: dict | None,
    ) -> object:
        async def work(context: object) -> CostEstimateResult:
            from src.services.execution_service import ModuleContext

            ctx = context if isinstance(context, ModuleContext) else None
            if ctx is None:  # pragma: no cover
                raise RuntimeError("Cost execution context missing")
            resolved_project = await self._project(project, project_ref_id)
            concept = self._concept(ctx, resolved_project, concept_id)
            result = CostEstimator().estimate(
                project=resolved_project, concept=concept, config=ctx.config
            )
            payload = plain_facts(result.model_dump())
            allowed = allowed_numbers(json.dumps(payload))
            rejection: LLMOutputError | None = None
            for _ in range(2):
                try:
                    runner = StructuredOutputRunner(
                        self._runtime.llm,
                        self._runtime.prompts,
                    )
                    narrative = await runner.run(
                        operation="cost_drivers",
                        output_model=CostNarrativeOutput,
                        task_template="analysis/cost_drivers.v1.jinja",
                        context={"input_json": json.dumps(payload)},
                        max_attempts=1,
                    )
                    validate_narrative_numbers(narrative.model_dump(), allowed)
                    result.drivers = narrative.drivers
                    return result
                except LLMOutputError as exc:
                    rejection = exc
                    continue
                except AppError as exc:
                    ctx.add_error(exc, "cost_drivers")
                    return result
            ctx.add_error(
                LLMOutputError(
                    "Cost explanation rejected; deterministic drivers retained. "
                    f"Last reason: {rejection.message if rejection else 'unknown'}",
                    retryable=False,
                ),
                "cost_drivers",
            )
            return result

        return await self._run(
            request_id=request_id,
            module="cost",
            overrides=overrides,
            work=work,
        )
