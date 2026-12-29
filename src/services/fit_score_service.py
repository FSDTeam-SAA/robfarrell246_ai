"""Fit-score orchestration; deterministic scoring precedes optional Claude explanation."""

import json

from src.analysis.fit_scorer import FitScorer
from src.analysis.narrative_facts import plain_facts
from src.core.exceptions import AppError
from src.llm.structured_output import StructuredOutputRunner
from src.models.analysis_model import FitNarrativeOutput, FitScoreResult, MarketSnapshot
from src.services.market_service import with_competitors_of
from src.services.module_service import ModuleService
from src.utils.geo_math import miles_between

NEAREST_COMPETITORS = 8


def explanation_facts(score: FitScoreResult, market: MarketSnapshot | None) -> dict[str, object]:
    """Return the score plus, when known, the competitors behind its competition part."""
    facts: dict[str, object] = {"score": score.model_dump()}
    not_known = []
    if market is None or market.demographics is None:
        not_known.append("demographic_match")
    if market is None or market.competitor_concept_id not in (None, score.concept_id):
        not_known.append("competition")
    if not_known:
        facts["not_known"] = not_known
    if market is None or "competition" in not_known:
        return facts
    origin = market.location
    nearest = sorted(
        (
            round(miles_between(origin.lat, origin.lng, place.location.lat, place.location.lng), 2),
            place.name,
        )
        for place in market.competitors
        if place.name
    )
    facts["competitors"] = {
        "counts_by_radius": market.competitor_counts_by_radius,
        "count_limit": market.competitor_count_limit,
        "nearest": [
            {"name": name, "miles": miles} for miles, name in nearest[:NEAREST_COMPETITORS]
        ],
    }
    return facts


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
            if market is not None:
                try:
                    market = await with_competitors_of(self._runtime, market, concept)
                except AppError as exc:
                    ctx.add_error(exc, "places")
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
                    task_template="analysis/fit_explanation.v3.jinja",
                    context={
                        "input_json": json.dumps(plain_facts(explanation_facts(result, market)))
                    },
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
