"""Deterministic, explainable concept fit scoring; LLMs never enter this calculation."""

from src.models.analysis_model import FitScoreResult, MarketSnapshot
from src.models.domain_config_model import ConceptDefinition, ScoringWeights
from src.models.project_model import Project
from src.utils.geo_math import miles_between

# How much one competitor counts, by its distance in miles; one further away does not count.
COMPETITOR_WEIGHTS = ((0.5, 1.0), (1.0, 0.6), (3.0, 0.25))


def _clamp(value: float) -> float:
    return round(max(0.0, min(100.0, value)), 2)


def _band_score(value: float | int | None, lower: float | None, upper: float | None) -> float:
    """Score a value against a target band; unknown data is explicitly neutral."""
    if value is None:
        return 50.0
    if (lower is None or value >= lower) and (upper is None or value <= upper):
        return 100.0
    if lower is not None and value < lower:
        spread = max(lower * 0.5, 1.0)
        return _clamp(100.0 * (1.0 - (lower - value) / spread))
    if upper is not None and value > upper:
        spread = max(upper * 0.5, 1.0)
        return _clamp(100.0 * (1.0 - (value - upper) / spread))
    return 50.0


def _competitor_weight(miles: float) -> float:
    return next((weight for limit, weight in COMPETITOR_WEIGHTS if miles <= limit), 0.0)


class FitScorer:
    """Compute documented weighted subscores with no network or LLM dependency."""

    def score(
        self,
        *,
        project: Project,
        concept: ConceptDefinition,
        weights: ScoringWeights,
        market: MarketSnapshot | None = None,
    ) -> FitScoreResult:
        """Return an immutable numeric score; Claude adds explanation fields later."""
        subscores = {
            "demographic_match": self._demographic_score(concept, market),
            "competition": self._competition_score(concept, market),
            "physical_fit": self._physical_score(project, concept),
            "financial_fit": self._financial_score(project, concept),
            "access_visibility": self._access_score(project, concept),
        }
        raw_weights = weights.model_dump()
        total_weight = sum(raw_weights.values())
        normalized = {key: round(value / total_weight, 6) for key, value in raw_weights.items()}
        overall = sum(subscores[key] * normalized[key] for key in subscores)
        return FitScoreResult(
            concept_id=concept.id,
            overall_score=round(overall, 2),
            subscores=subscores,
            normalized_weights=normalized,
        )

    @staticmethod
    def _demographic_score(concept: ConceptDefinition, market: MarketSnapshot | None) -> float:
        if market is None or market.demographics is None:
            return 50.0
        stats = market.demographics.tract
        target = concept.target_demographics
        scores = [
            _band_score(
                stats.median_household_income,
                target.median_household_income.min,
                target.median_household_income.max,
            ),
            _band_score(stats.median_age, target.median_age.min, target.median_age.max),
            _band_score(stats.total_population, target.min_population, None),
        ]
        return round(sum(scores) / len(scores), 2)

    @staticmethod
    def _competition_score(concept: ConceptDefinition, market: MarketSnapshot | None) -> float:
        if market is None:
            return 50.0
        if market.competitor_concept_id not in (None, concept.id):
            # Those businesses compete with another concept, so this one's count is unknown.
            return 50.0
        origin = market.location
        weighted_count = sum(
            _competitor_weight(
                miles_between(origin.lat, origin.lng, place.location.lat, place.location.lng)
            )
            for place in market.competitors
        )
        # Falls steadily and never reaches zero, so two crowded markets can still be compared.
        return _clamp(100.0 / (1.0 + weighted_count / concept.benchmarks.competition_saturation))

    @staticmethod
    def _physical_score(project: Project, concept: ConceptDefinition) -> float:
        requirement = concept.requirements
        dimensions = [
            _band_score(project.sqft, concept.min_sqft, concept.max_sqft),
            _band_score(project.ceiling_ft, concept.min_ceiling_ft, None),
        ]
        requirement_pairs = (
            (project.infrastructure.has_grease_trap, requirement.grease_trap),
            (project.infrastructure.has_hood, requirement.hood),
            (project.infrastructure.has_heavy_plumbing, requirement.heavy_plumbing),
            (project.drive_thru, requirement.drive_thru),
        )
        for actual, required in requirement_pairs:
            if not required:
                dimensions.append(100.0)
            elif actual is None:
                dimensions.append(50.0)
            else:
                dimensions.append(100.0 if actual else 0.0)
        dimensions.append(
            _band_score(project.infrastructure.electrical_amps, requirement.min_amps, None)
        )
        return round(sum(dimensions) / len(dimensions), 2)

    @staticmethod
    def _financial_score(project: Project, concept: ConceptDefinition) -> float:
        if project.asking_rent_psf is None and project.nnn_psf is None:
            return 50.0
        occupancy_cost = (project.asking_rent_psf or 0.0) + (project.nnn_psf or 0.0)
        ratio = occupancy_cost / concept.benchmarks.est_sales_psf
        target = concept.benchmarks.target_occupancy_cost_ratio
        if ratio <= target:
            return 100.0
        return _clamp(100.0 * (1.0 - (ratio - target) / max(target, 0.01)))

    @staticmethod
    def _access_score(project: Project, concept: ConceptDefinition) -> float:
        parking_need = concept.requirements.parking_per_1000sf * (project.sqft or 0.0) / 1000
        parking = _band_score(project.parking_spaces, parking_need, None) if parking_need else 100.0
        visibility = [
            50.0 if project.frontage_ft is None else _clamp(project.frontage_ft / 2),
            50.0 if project.corner_lot is None else (100.0 if project.corner_lot else 35.0),
            50.0 if project.signage is None else (100.0 if project.signage else 20.0),
            parking,
        ]
        return round(sum(visibility) / len(visibility), 2)
