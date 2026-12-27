"""Concept-generation orchestration with deterministic filtering and ranking."""

import json

from src.analysis.concept_selector import ConceptSelector
from src.analysis.cost_estimator import CostEstimator
from src.analysis.fit_scorer import FitScorer
from src.analysis.narrative_facts import plain_facts
from src.core.exceptions import AppError, LLMOutputError
from src.llm.structured_output import StructuredOutputRunner
from src.models.analysis_model import ConceptNarrativeOutput, ConceptRecommendation, MarketSnapshot
from src.models.project_model import Project
from src.services.execution_service import ModuleContext
from src.services.market_service import MILES_TO_METERS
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
            ctx = context if isinstance(context, ModuleContext) else None
            if ctx is None:  # pragma: no cover
                raise RuntimeError("Concept execution context missing")
            resolved_project = await self._project(project, project_ref_id)
            market = MarketSnapshot.model_validate(market_snapshot) if market_snapshot else None
            if market is not None and market.competitor_concept_id is not None:
                selected = await self._rank_with_own_competitors(ctx, resolved_project, market)
            else:
                selected = ConceptSelector().select(
                    project=resolved_project, config=ctx.config, market=market, limit=3
                )
            for item in selected:
                item.size_note = ConceptSelector.size_note(
                    resolved_project, ctx.config.config.concepts[item.concept_id]
                )
            if resolved_project.sqft is not None:
                for item in selected:
                    item.cost = CostEstimator().estimate(
                        project=resolved_project,
                        concept=ctx.config.config.concepts[item.concept_id],
                        config=ctx.config,
                    )
            # Only the numbers: the written parts of the fit are still empty at this point.
            candidates = [
                {
                    "concept_id": item.concept_id,
                    "name": item.name,
                    "score": item.score,
                    "subscores": item.fit.subscores,
                    "preferred": item.preferred,
                    "requirement_gaps": ConceptSelector.requirement_gaps(
                        resolved_project, ctx.config.config.concepts[item.concept_id]
                    ),
                }
                for item in selected
            ]
            facts: dict[str, object] = {"candidates": candidates}
            if resolved_project.owner_notes:
                facts["owner_notes"] = resolved_project.owner_notes
            allowed_ids = {candidate.concept_id for candidate in selected}
            try:
                narrative = await StructuredOutputRunner(
                    self._runtime.llm, self._runtime.prompts
                ).run(
                    operation="concept_rationale",
                    output_model=ConceptNarrativeOutput,
                    task_template="analysis/concept_rationale.v2.jinja",
                    context={"input_json": json.dumps(plain_facts(facts, keep_ids=True))},
                )
                written = {item.concept_id: item for item in narrative.rationales}
                unexpected = set(written) - allowed_ids
                if unexpected:
                    raise LLMOutputError(
                        "Concept rationale returned IDs outside the deterministic candidate list.",
                        retryable=True,
                    )
                for candidate in selected:
                    if text := written.get(candidate.concept_id):
                        candidate.rationale = text.rationale
                        candidate.fit.strengths = [text.strength] if text.strength else []
                        candidate.fit.risks = [text.risk] if text.risk else []
            except AppError as exc:
                ctx.add_error(exc, "concept_rationale")
            return selected

        return await self._run(
            request_id=request_id, module="concepts", overrides=overrides, work=work
        )

    async def _rank_with_own_competitors(
        self, ctx: ModuleContext, project: Project, market: MarketSnapshot
    ) -> list[ConceptRecommendation]:
        """Shortlist on comparable facts, then score each concept against its own competitors."""
        settings = self._runtime.settings
        shortlist = ConceptSelector().select(
            project=project,
            config=ctx.config,
            market=market.model_copy(update={"competitors": [], "competitor_concept_id": ""}),
            limit=3,
        )
        for candidate in shortlist:
            concept = ctx.config.config.concepts[candidate.concept_id]
            snapshot = market
            if market.competitor_concept_id != concept.id:
                try:
                    competitors = await self._runtime.poi.search_nearby(
                        market.location,
                        concept.google_place_types,
                        max(settings.competitor_radii_miles) * MILES_TO_METERS,
                        settings.places_max_results,
                        concept.excluded_place_types,
                    )
                except AppError as exc:
                    ctx.add_error(exc, "places")
                    continue
                snapshot = market.model_copy(
                    update={"competitors": competitors, "competitor_concept_id": concept.id}
                )
            candidate.fit = FitScorer().score(
                project=project,
                concept=concept,
                weights=ctx.config.config.scoring_weights,
                market=snapshot,
            )
            candidate.score = candidate.fit.overall_score
        return ConceptSelector.rank(project, shortlist)
