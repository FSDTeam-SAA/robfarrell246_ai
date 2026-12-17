"""Async full-analysis pipeline assembled from module services and common envelopes."""

from typing import Any

from pydantic_core import to_jsonable_python

from src.core.exceptions import AppError
from src.core.usage_collector import record_usage
from src.models.envelope_model import ModuleOutcome
from src.services.concept_service import ConceptService
from src.services.cost_service import CostService
from src.services.execution_service import ModuleContext, error_info
from src.services.fit_score_service import FitScoreService
from src.services.market_service import MarketService
from src.services.module_service import ModuleService
from src.services.report_service import ReportService
from src.services.space_plan_service import SpacePlanService


class PipelineService(ModuleService):
    """Run the full pipeline, retaining partial module results and aggregated usage."""

    def submit(
        self,
        *,
        request_id: str,
        project: dict[str, Any] | None,
        project_ref_id: str | None,
        concept_id: str | None,
        callback_url: str,
        overrides: dict[str, Any] | None,
    ) -> str:
        """Accept or reuse an async full-analysis job for the request ID."""
        self._require_configured(self._runtime.geocoder, "GOOGLE_API_KEY")
        self._require_configured(self._runtime.poi, "GOOGLE_API_KEY")
        self._require_configured(self._runtime.routing, "GOOGLE_API_KEY")
        self._require_configured(
            self._runtime.llm,
            "ANTHROPIC_API_KEY and ANTHROPIC_MODEL",
        )
        self._require_configured(
            self._runtime.callbacks,
            "AI_CALLBACK_SIGNING_SECRET",
        )
        if not bool(
            getattr(
                self._runtime.demographics,
                "acs_is_configured",
                self._runtime.demographics.is_configured,
            )
        ):
            from src.core.exceptions import ProviderNotConfiguredError

            raise ProviderNotConfiguredError(
                "PROVIDER_NOT_CONFIGURED: set CENSUS_API_KEY for Census ACS."
            )
        self._runtime.callbacks.check_url(callback_url)

        async def work(job_id: str) -> dict[str, Any]:
            outcome = await self.run(
                request_id=request_id,
                project=project,
                project_ref_id=project_ref_id,
                concept_id=concept_id,
                overrides=overrides,
            )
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

        return self._runtime.jobs.start(
            module="analysis_run", request_id=request_id, work=work
        ).job_id

    async def run(
        self,
        *,
        request_id: str,
        project: dict[str, Any] | None,
        project_ref_id: str | None,
        concept_id: str | None,
        overrides: dict[str, Any] | None,
    ) -> ModuleOutcome:
        """Run each module independently so a provider failure returns a partial aggregate."""
        common = {
            "request_id": request_id,
            "project": project,
            "project_ref_id": project_ref_id,
            "overrides": overrides,
        }

        async def work(context: ModuleContext) -> dict[str, Any]:
            results: dict[str, Any] = {}

            def collect(name: str, outcome: ModuleOutcome) -> Any:
                # Plain JSON for every shape (a model, a list of models such as concepts, None),
                # because later modules read these values as dicts and the report json.dumps them.
                value = to_jsonable_python(outcome.results)
                results[name] = value
                context.errors.extend(outcome.errors)
                for usage in outcome.usage:
                    record_usage(usage)
                return value

            # Market searches competitors of one concept, so it needs a concept id. Without
            # one from the caller or the project, rank concepts first, then study the top one.
            known_id = concept_id
            if not known_id:
                try:
                    known_id = (await self._project(project, project_ref_id)).concept_id
                except AppError:
                    pass  # each module resolves the project again and reports its own error
            market: Any = None
            if known_id:
                market = collect(
                    "market",
                    await MarketService(self._runtime).run(**common, concept_id=known_id),
                )
            concept_outcome = await ConceptService(self._runtime).run(
                **common, market_snapshot=market
            )
            concepts = collect("concepts", concept_outcome) or []
            chosen_id = known_id or (concepts[0].get("concept_id") if concepts else None)
            if not known_id:
                market = collect(
                    "market",
                    await MarketService(self._runtime).run(**common, concept_id=chosen_id),
                )
            fit_outcome = await FitScoreService(self._runtime).run(
                **common, concept_id=chosen_id, market_snapshot=market
            )
            collect("fit_score", fit_outcome)
            cost_outcome = await CostService(self._runtime).run(**common, concept_id=chosen_id)
            collect("cost", cost_outcome)
            space_outcome = await SpacePlanService(self._runtime).run(
                **common, concept_id=chosen_id, images=[]
            )
            collect("space_plan", space_outcome)
            report_outcome = await ReportService(self._runtime).run(**common, report_inputs=results)
            collect("report", report_outcome)
            return results

        return await self._run(
            request_id=request_id, module="analysis_run", overrides=overrides, work=work
        )
