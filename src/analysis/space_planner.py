"""Deterministic, treemap-ready concept space planning."""

from src.core.exceptions import ValidationError
from src.models.analysis_model import SpacePlanResult, ZoneAllocation
from src.models.domain_config_model import ConceptDefinition, ResolvedConfig
from src.models.project_model import Project


class SpacePlanner:
    """Allocate all project square footage according to a versioned zone template."""

    def plan(
        self, *, project: Project, concept: ConceptDefinition, config: ResolvedConfig
    ) -> SpacePlanResult:
        """Return exact-total zone allocations that can directly drive a treemap."""
        if project.sqft is None:
            raise ValidationError(
                "Project sqft is required for a space plan.",
                module="space_plan",
            )
        template = config.config.zone_templates[concept.zone_template_id]
        zones = [
            ZoneAllocation(
                id=zone.id,
                label=zone.label,
                sqft=round(project.sqft * zone.ratio, 2),
                ratio=zone.ratio,
            )
            for zone in template.zones
        ]
        rounding_delta = round(project.sqft - sum(zone.sqft for zone in zones), 2)
        zones[-1].sqft = round(zones[-1].sqft + rounding_delta, 2)
        return SpacePlanResult(
            concept_id=concept.id,
            template_id=concept.zone_template_id,
            total_sqft=project.sqft,
            zones=zones,
            workflow_notes=[
                "Validate code-required egress, accessibility, and MEP clearances "
                "with a licensed designer.",
                "Use this concept allocation as a planning baseline, not construction documents.",
            ],
        )
