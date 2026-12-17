"""Hard-filter and rank tenant concepts using the deterministic fit scorer."""

from src.analysis.fit_scorer import FitScorer
from src.models.analysis_model import ConceptRecommendation, MarketSnapshot
from src.models.domain_config_model import ConceptDefinition, ResolvedConfig
from src.models.project_model import Project


class ConceptSelector:
    """Reject impossible concepts before ranking the remaining candidates."""

    def __init__(self, scorer: FitScorer | None = None) -> None:
        self._scorer = scorer or FitScorer()

    def select(
        self,
        *,
        project: Project,
        config: ResolvedConfig,
        market: MarketSnapshot | None = None,
        limit: int = 3,
    ) -> list[ConceptRecommendation]:
        """Return at most ``limit`` valid candidates ordered by deterministic score."""
        candidates = [
            concept
            for concept in config.config.concepts.values()
            if (
                concept.id not in project.excluded_concept_ids
                and self._passes_hard_filters(project, concept)
            )
        ]
        ranked = [
            ConceptRecommendation(
                concept_id=concept.id,
                name=concept.name,
                score=(
                    fit := self._scorer.score(
                        project=project,
                        concept=concept,
                        weights=config.config.scoring_weights,
                        market=market,
                    )
                ).overall_score,
                fit=fit,
            )
            for concept in candidates
        ]
        return sorted(
            ranked,
            key=lambda candidate: (-candidate.score, candidate.concept_id),
        )[:limit]

    @staticmethod
    def no_match_reason(*, project: Project, config: ResolvedConfig) -> str:
        """Explain in plain words why ``select`` returned nothing for this space."""
        concepts = [
            concept
            for concept in config.config.concepts.values()
            if concept.id not in project.excluded_concept_ids
        ]
        if project.sqft is not None and concepts:
            smallest = min(concept.min_sqft for concept in concepts)
            largest = max(concept.max_sqft for concept in concepts)
            if not smallest <= project.sqft <= largest:
                return (
                    f"No tenant concept fits a {project.sqft:,.0f} sq ft space. Supported sizes "
                    f"are {smallest:,.0f} to {largest:,.0f} sq ft. Check the square footage and "
                    "run the analysis again."
                )
        return (
            "No tenant concept fits this space. Check the square footage, ceiling height, "
            "electrical service and plumbing answers, then run the analysis again."
        )

    @staticmethod
    def _passes_hard_filters(project: Project, concept: ConceptDefinition) -> bool:
        req = concept.requirements
        if project.sqft is not None and not concept.min_sqft <= project.sqft <= concept.max_sqft:
            return False
        if project.ceiling_ft is not None and project.ceiling_ft < concept.min_ceiling_ft:
            return False
        checks = (
            (req.grease_trap, project.infrastructure.has_grease_trap),
            (req.hood, project.infrastructure.has_hood),
            (req.heavy_plumbing, project.infrastructure.has_heavy_plumbing),
            (req.drive_thru, project.drive_thru),
        )
        if any(required and actual is False for required, actual in checks):
            return False
        if (
            project.infrastructure.electrical_amps is not None
            and project.infrastructure.electrical_amps < req.min_amps
        ):
            return False
        return True
