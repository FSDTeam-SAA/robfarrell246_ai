"""Async full-analysis pipeline assembled from module services and common envelopes."""

import json
from typing import Any

from pydantic_core import to_jsonable_python

from src.analysis.concept_selector import ConceptSelector
from src.analysis.narrative_facts import plain_facts
from src.analysis.number_validator import allowed_numbers, validate_narrative_numbers
from src.core.exceptions import AppError, ValidationError
from src.core.logger import get_logger
from src.core.usage_collector import record_usage
from src.llm.structured_output import StructuredOutputRunner
from src.models.analysis_model import OwnerNotesReply
from src.models.envelope_model import ModuleOutcome
from src.models.project_model import Project
from src.services.concept_service import ConceptService
from src.services.cost_service import CostService
from src.services.execution_service import ModuleContext
from src.services.fit_score_service import FitScoreService
from src.services.market_service import MarketService
from src.services.module_service import ModuleService
from src.services.report_service import ReportService
from src.services.space_plan_service import SpacePlanService

logger = get_logger(__name__)


class PipelineService(ModuleService):
    """Run the full pipeline, retaining partial module results and aggregated usage."""

    def submit(
        self,
        *,
        request_id: str,
        project: dict[str, Any] | None,
        project_ref_id: str | None,
        concept_id: str | None,
        callback_url: str | None,
        overrides: dict[str, Any] | None,
    ) -> str:
        """Accept or reuse an async full-analysis job; without a callback the job is poll-only."""
        self._require_configured(self._runtime.geocoder, "GOOGLE_API_KEY")
        self._require_configured(self._runtime.poi, "GOOGLE_API_KEY")
        self._require_configured(self._runtime.routing, "GOOGLE_API_KEY")
        self._require_configured(
            self._runtime.llm,
            "ANTHROPIC_API_KEY and ANTHROPIC_MODEL",
        )
        if callback_url:
            self._require_configured(self._runtime.callbacks, "AI_CALLBACK_SIGNING_SECRET")
            self._runtime.callbacks.check_url(callback_url)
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
            return payload

        return self._runtime.jobs.start(
            module="analysis_run",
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

            # The market search needs a concept to know which businesses compete, so without a
            # requested one the best match on the property facts alone is used.
            resolved_project = await self._project(project, project_ref_id)
            preferences = ConceptSelector().preferences(
                project=resolved_project, config=context.config
            )
            if preferences:
                results["preferences"] = preferences.model_dump()
            market_concept_id = concept_id or resolved_project.concept_id
            if not market_concept_id:
                selector = ConceptSelector()
                best = selector.select(project=resolved_project, config=context.config, limit=1)
                if not best:
                    raise ValidationError(
                        selector.no_match_reason(project=resolved_project, config=context.config),
                        module="concepts",
                    )
                market_concept_id = best[0].concept_id
            market_outcome = await MarketService(self._runtime).run(
                **common,
                concept_id=market_concept_id,
            )
            market = collect("market", market_outcome)
            concept_outcome = await ConceptService(self._runtime).run(
                **common, market_snapshot=market
            )
            concepts = collect("concepts", concept_outcome) or []
            if preferences:
                preferences.also_fit = ConceptSelector().also_fit(
                    project=resolved_project,
                    config=context.config,
                    recommended_ids=[item["concept_id"] for item in concepts],
                )
                results["preferences"] = preferences.model_dump()
            chosen_id = concept_id or (
                concepts[0].get("concept_id") if concepts else market_concept_id
            )
            if market and chosen_id != market_concept_id:
                # Market facts can change the ranking; show the competitors of the final concept.
                market_outcome = await MarketService(self._runtime).run(
                    **common, concept_id=chosen_id
                )
                if market_outcome.results is not None:
                    market = collect("market", market_outcome)
            fit_outcome = await FitScoreService(self._runtime).run(
                **common, concept_id=chosen_id, market_snapshot=market
            )
            fit = collect("fit_score", fit_outcome)
            if fit and concepts and concepts[0].get("concept_id") == chosen_id:
                # Same score, now with its written strengths and risks.
                concepts[0]["fit"] = fit
            cost_outcome = await CostService(self._runtime).run(**common, concept_id=chosen_id)
            cost = collect("cost", cost_outcome)
            for item in concepts:
                if cost and item.get("concept_id") == chosen_id:
                    # Same range, now with its written drivers.
                    item["cost"] = cost
            space_outcome = await SpacePlanService(self._runtime).run(
                **common, concept_id=chosen_id, images=[]
            )
            collect("space_plan", space_outcome)
            report_outcome = await ReportService(self._runtime).run(
                **common, report_inputs=dict(results)
            )
            collect("report", report_outcome)
            if resolved_project.owner_notes:
                # Kept out of the report, which the owner can share with others.
                results["owner_notes_reply"] = await self._reply_to_notes(resolved_project, results)
            return results

        return await self._run(
            request_id=request_id, module="analysis_run", overrides=overrides, work=work
        )

    async def _reply_to_notes(self, project: Project, results: dict[str, Any]) -> str | None:
        """Tell the owner how the result answers their notes; None when no valid reply came."""
        facts = {
            "space": project.model_dump(
                include={"sqft", "ceiling_ft", "condition", "infrastructure", "parking_spaces"}
            ),
            "recommended_concepts": [
                {
                    "name": item["name"],
                    "score": item["score"],
                    "rationale": item["rationale"],
                    "size_note": item["size_note"],
                }
                for item in results.get("concepts") or []
            ],
            "preferences": results.get("preferences"),
            "space_plan": results.get("space_plan"),
        }
        payload = json.dumps(
            {"owner_notes": project.owner_notes, **plain_facts(facts)}, default=str
        )
        try:
            answer = await StructuredOutputRunner(self._runtime.llm, self._runtime.prompts).run(
                operation="owner_notes_reply",
                output_model=OwnerNotesReply,
                task_template="analysis/owner_notes_reply.v1.jinja",
                context={"input_json": payload},
            )
            validate_narrative_numbers(answer.model_dump(), allowed_numbers(payload))
        except AppError as exc:
            # An extra: the analysis itself is complete without it.
            logger.warning("owner notes reply skipped: %s", exc.message)
            return None
        return answer.reply
