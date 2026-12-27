"""Hard-filter and rank tenant concepts using the deterministic fit scorer."""

from src.analysis.fit_scorer import FitScorer
from src.models.analysis_model import (
    ConceptPreferences,
    ConceptRecommendation,
    ConceptRejection,
    MarketSnapshot,
)
from src.models.domain_config_model import ConceptDefinition, ResolvedConfig
from src.models.project_model import Project

# A space this much smaller or larger than the usual range can still work, with a note.
SIZE_TOLERANCE = 0.1


def _allowed_size(concept: ConceptDefinition) -> tuple[float, float]:
    return concept.min_sqft * (1 - SIZE_TOLERANCE), concept.max_sqft * (1 + SIZE_TOLERANCE)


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
        """Return at most ``limit`` valid candidates: what the owner asked for, then by score."""
        candidates = [
            concept
            for concept in config.config.concepts.values()
            if (
                concept.id not in project.excluded_concept_ids
                and self._hard_filter_reason(project, concept) is None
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
                preferred=self._tier(project, concept.id) < 2,
            )
            for concept in candidates
        ]
        return self.rank(project, ranked)[:limit]

    @classmethod
    def rank(
        cls, project: Project, candidates: list[ConceptRecommendation]
    ) -> list[ConceptRecommendation]:
        """Order by the owner's preference first and by score within each group."""
        return sorted(
            candidates,
            key=lambda item: (cls._tier(project, item.concept_id), -item.score, item.concept_id),
        )

    @staticmethod
    def _tier(project: Project, concept_id: str) -> int:
        """0: named by the owner, 1: in a preferred category, 2: anything else."""
        if concept_id in project.priority_concept_ids:
            return 0
        return 1 if concept_id in project.preferred_concept_ids else 2

    def preferences(self, *, project: Project, config: ResolvedConfig) -> ConceptPreferences | None:
        """Say which requested concepts cannot go here and why; None when nothing was requested."""
        requested = self._requested(project, config)
        if not requested:
            return None
        return ConceptPreferences(
            requested=[concept.name for concept in requested],
            not_fitting=[
                ConceptRejection(concept_id=concept.id, name=concept.name, reason=reason)
                for concept in requested
                if (reason := self._hard_filter_reason(project, concept))
            ],
        )

    def also_fit(
        self, *, project: Project, config: ResolvedConfig, recommended_ids: list[str]
    ) -> list[ConceptRejection]:
        """List requested concepts that fit but were not recommended, and what came before them."""
        if not recommended_ids:
            return []
        last_tier = max(self._tier(project, concept_id) for concept_id in recommended_ids)
        return [
            ConceptRejection(
                concept_id=concept.id,
                name=concept.name,
                reason=(
                    "Fits this space, but the businesses you named come first."
                    if self._tier(project, concept.id) > last_tier
                    else "Fits this space, but other concepts you asked for scored higher."
                ),
            )
            for concept in self._requested(project, config)
            if concept.id not in recommended_ids
            and self._hard_filter_reason(project, concept) is None
        ]

    @staticmethod
    def _requested(project: Project, config: ResolvedConfig) -> list[ConceptDefinition]:
        """Return the concepts the owner asked for, named ones first, without excluded ones."""
        return [
            config.config.concepts[concept_id]
            for concept_id in dict.fromkeys(
                [*project.priority_concept_ids, *project.preferred_concept_ids]
            )
            if concept_id in config.config.concepts
            and concept_id not in project.excluded_concept_ids
        ]

    @staticmethod
    def requirement_gaps(project: Project, concept: ConceptDefinition) -> list[str]:
        """List building systems the concept needs that the space lacks or has not confirmed."""
        needs = concept.requirements
        checks = (
            ("a grease trap", needs.grease_trap, project.infrastructure.has_grease_trap),
            ("a kitchen hood", needs.hood, project.infrastructure.has_hood),
            ("heavy plumbing", needs.heavy_plumbing, project.infrastructure.has_heavy_plumbing),
            ("a drive-thru", needs.drive_thru, project.drive_thru),
        )
        size_note = ConceptSelector.size_note(project, concept)
        return ([size_note] if size_note else []) + [
            f"Needs {label}: " + ("not in the space" if actual is False else "not confirmed")
            for label, required, actual in checks
            if required and not actual
        ]

    @staticmethod
    def size_note(project: Project, concept: ConceptDefinition) -> str | None:
        """Say so when the space is a little outside the usual size; None when it is inside."""
        if project.sqft is None or concept.min_sqft <= project.sqft <= concept.max_sqft:
            return None
        side = "smaller" if project.sqft < concept.min_sqft else "larger"
        return (
            f"Slightly {side} than usual: {concept.name} spaces are typically "
            f"{concept.min_sqft:,.0f} to {concept.max_sqft:,.0f} sq ft."
        )

    @staticmethod
    def no_match_reason(*, project: Project, config: ResolvedConfig) -> str:
        """Explain in plain words why ``select`` returned nothing for this space."""
        concepts = [
            concept
            for concept in config.config.concepts.values()
            if concept.id not in project.excluded_concept_ids
        ]
        if project.sqft is not None and concepts:
            smallest = min(_allowed_size(concept)[0] for concept in concepts)
            largest = max(_allowed_size(concept)[1] for concept in concepts)
            if not smallest <= project.sqft <= largest:
                return (
                    f"No tenant concept fits a {project.sqft:,.0f} sq ft space. Supported sizes "
                    f"are {smallest:,.0f} to {largest:,.0f} sq ft. Check the square footage and "
                    "run the analysis again."
                )
        return (
            "No tenant concept fits this space. Check the square footage, ceiling height, "
            "electrical service and excluded categories, then run the analysis again."
        )

    @staticmethod
    def _hard_filter_reason(project: Project, concept: ConceptDefinition) -> str | None:
        """Say why the concept cannot go in this space, or None when it can."""
        # Only what a build-out cannot change is a hard filter. A missing grease trap, hood or
        # plumbing lowers the physical score instead: the restaurant cost profile includes them.
        needs = concept.requirements
        amps = project.infrastructure.electrical_amps
        smallest, largest = _allowed_size(concept)
        if project.sqft is not None and not smallest <= project.sqft <= largest:
            return (
                f"Needs {concept.min_sqft:,.0f} to {concept.max_sqft:,.0f} sq ft; "
                f"this space has {project.sqft:,.0f}."
            )
        if project.ceiling_ft is not None and project.ceiling_ft < concept.min_ceiling_ft:
            return (
                f"Needs a ceiling of at least {concept.min_ceiling_ft:g} ft; "
                f"this space has {project.ceiling_ft:g} ft."
            )
        if amps is not None and amps < needs.min_amps:
            return f"Needs {needs.min_amps} amps of electrical service; this space has {amps}."
        if needs.drive_thru and project.drive_thru is False:
            return "Needs a drive-thru, which this space does not have."
        return None
