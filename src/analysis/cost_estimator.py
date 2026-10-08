"""Formula-based build-out estimates with transparent credits and no LLM math."""

from src.core.exceptions import ValidationError
from src.models.analysis_model import CostEstimateResult
from src.models.domain_config_model import ConceptDefinition, ResolvedConfig
from src.models.project_model import Project


class CostEstimator:
    """Apply cost-profile, condition, TI, and landlord-work facts deterministically."""

    def estimate(
        self, *, project: Project, concept: ConceptDefinition, config: ResolvedConfig
    ) -> CostEstimateResult:
        """Return a bounded low/high range after contractual project credits."""
        if project.sqft is None:
            raise ValidationError(
                "Project sqft is required for a cost estimate.",
                module="cost",
            )
        profile = config.config.cost_profiles[concept.cost_profile_id]
        condition = project.condition.value if project.condition else "shell"
        multiplier = config.config.condition_multipliers.get(condition)
        if multiplier is None:
            raise ValidationError(
                f"No cost multiplier configured for condition '{condition}'.", module="cost"
            )
        base_low = project.sqft * profile.low_per_sqft * multiplier
        base_high = project.sqft * profile.high_per_sqft * multiplier
        ti_credit = (project.ti_allowance_psf or 0.0) * project.sqft
        landlord_credit = sum(item.amount_usd for item in project.landlord_work)
        credits = ti_credit + landlord_credit
        return CostEstimateResult(
            concept_id=concept.id,
            low_usd=round(max(0.0, base_low - credits), 2),
            high_usd=round(max(0.0, base_high - credits), 2),
            base_low_usd=round(base_low, 2),
            base_high_usd=round(base_high, 2),
            credits_usd=round(credits, 2),
            condition_multiplier=multiplier,
            drivers=[
                f"{project.sqft:.0f} sqft x {concept.cost_profile_id} cost profile",
                f"{condition} condition multiplier ({multiplier:.2f})",
                f"TI and landlord-work credits (${credits:,.0f})",
            ],
        )
