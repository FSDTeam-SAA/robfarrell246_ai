"""Report narrative orchestration with a strict supplied-number guardrail."""

import json
from typing import Any

from src.analysis.narrative_facts import plain_facts
from src.analysis.number_validator import allowed_numbers, validate_narrative_numbers
from src.core.exceptions import AppError, LLMOutputError
from src.llm.structured_output import StructuredOutputRunner
from src.models.analysis_model import ReportNarrative
from src.services.module_service import ModuleService


class ReportService(ModuleService):
    """Generate structured report prose solely from caller-provided facts."""

    async def run(
        self,
        *,
        request_id: str,
        project: dict | None,
        project_ref_id: str | None,
        report_inputs: dict[str, Any],
        overrides: dict | None,
    ) -> object:
        async def work(context: object) -> ReportNarrative:
            from src.services.execution_service import ModuleContext

            ctx = context if isinstance(context, ModuleContext) else None
            if ctx is None:  # pragma: no cover
                raise RuntimeError("Report execution context missing")
            # Resolve project ownership even though the narrative may be precomputed.
            await self._project(project, project_ref_id)
            payload = json.dumps(plain_facts(report_inputs), sort_keys=True)
            allowed = allowed_numbers(payload)
            rejection: LLMOutputError | None = None
            for _ in range(2):
                try:
                    narrative = await StructuredOutputRunner(
                        self._runtime.llm, self._runtime.prompts
                    ).run(
                        operation="report_narrative",
                        output_model=ReportNarrative,
                        task_template="analysis/report_narrative.v3.jinja",
                        context={"input_json": payload},
                        max_attempts=1,
                    )
                    validate_narrative_numbers(narrative.model_dump(), allowed)
                    return narrative
                except LLMOutputError as exc:
                    rejection = exc
                    continue
                except AppError as exc:
                    ctx.add_error(exc, "report_narrative")
                    break
            fallback = "Narrative unavailable; review the supplied analysis facts directly."
            if not ctx.errors or ctx.errors[-1].module != "report_narrative":
                ctx.add_error(
                    LLMOutputError(
                        "Report narrative rejected; safe fallback returned. "
                        f"Last reason: {rejection.message if rejection else 'unknown'}",
                        retryable=False,
                    ),
                    "report_narrative",
                )
            return ReportNarrative(
                executive_summary=fallback,
                market=fallback,
                fit=fallback,
                cost=fallback,
                space_plan=fallback,
                risks=fallback,
            )

        return await self._run(
            request_id=request_id, module="report", overrides=overrides, work=work
        )
