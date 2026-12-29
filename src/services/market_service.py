"""Market and geo orchestration; provider data is normalized before Claude sees it."""

import json

from src.analysis.narrative_facts import plain_facts
from src.core.exceptions import AppError, ValidationError
from src.llm.structured_output import StructuredOutputRunner
from src.models.analysis_model import MarketNarrativeOutput, MarketSnapshot
from src.models.domain_config_model import ConceptDefinition
from src.models.geo_model import GeoPoint, PlaceResult
from src.services.module_service import ModuleService
from src.services.runtime_service import RuntimeService
from src.utils.geo_math import miles_between

MILES_TO_METERS = 1609.344


async def with_competitors_of(
    runtime: RuntimeService, market: MarketSnapshot, concept: ConceptDefinition
) -> MarketSnapshot:
    """Return the same market with the businesses that compete with `concept`."""
    if market.competitor_concept_id in (None, concept.id):
        return market
    radii = runtime.settings.competitor_radii_miles
    limit = runtime.settings.places_max_results
    # Nearest first, so one search of the widest ring also counts the smaller ones.
    competitors = await runtime.poi.search_nearby(
        market.location,
        concept.google_place_types,
        max(radii) * MILES_TO_METERS,
        limit,
        concept.excluded_place_types,
    )
    origin = market.location
    miles = [
        miles_between(origin.lat, origin.lng, place.location.lat, place.location.lng)
        for place in competitors
    ]
    return market.model_copy(
        update={
            "competitor_concept_id": concept.id,
            "competitors": competitors,
            "competitor_counts_by_radius": {
                f"{radius:g}_miles": sum(distance <= radius for distance in miles)
                for radius in radii
            },
            "competitor_count_limit": limit,
            "routes": [],
            "summary": None,
        }
    )


class MarketService(ModuleService):
    """Build a normalized market snapshot from geospatial providers."""

    async def run(
        self,
        *,
        request_id: str,
        project: dict | None,
        project_ref_id: str | None,
        concept_id: str | None,
        overrides: dict | None,
    ) -> object:
        """Run market work once per in-flight request and return the common outcome."""

        async def work(context: object) -> MarketSnapshot:
            from src.services.execution_service import ModuleContext

            ctx = context if isinstance(context, ModuleContext) else None
            if ctx is None:  # pragma: no cover - protected by ExecutionService's contract
                raise RuntimeError("Market execution context missing")
            self._require_configured(self._runtime.geocoder, "GOOGLE_API_KEY")
            self._require_configured(self._runtime.poi, "GOOGLE_API_KEY")
            self._require_configured(self._runtime.routing, "GOOGLE_API_KEY")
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
            self._require_configured(
                self._runtime.llm,
                "ANTHROPIC_API_KEY and ANTHROPIC_MODEL",
            )
            resolved_project = await self._project(project, project_ref_id)
            selected_concept = self._concept(ctx, resolved_project, concept_id)
            point, formatted_address = await self._resolve_point(resolved_project)
            demographics = None
            try:
                demographics = await self._runtime.demographics.demographics(point)
            except AppError as exc:
                ctx.add_error(exc, "census")

            counts: dict[str, int] = {}
            by_id: dict[str, PlaceResult] = {}
            for radius in self._runtime.settings.competitor_radii_miles:
                try:
                    matches = await self._runtime.poi.search_nearby(
                        point,
                        selected_concept.google_place_types,
                        radius * MILES_TO_METERS,
                        self._runtime.settings.places_max_results,
                        selected_concept.excluded_place_types,
                    )
                    counts[f"{radius:g}_miles"] = len(matches)
                    by_id.update({place.place_id: place for place in matches})
                except AppError as exc:
                    ctx.add_error(exc, "places")
                    break
            competitors = list(by_id.values())
            routes = []
            if competitors:
                try:
                    max_targets = self._runtime.settings.competitor_drive_time_count
                    route_targets = competitors[:max_targets]
                    routes = await self._runtime.routing.drive_times(
                        point, [place.location for place in route_targets]
                    )
                except AppError as exc:
                    ctx.add_error(exc, "routes")
            snapshot = MarketSnapshot(
                location=point,
                formatted_address=formatted_address,
                competitor_concept_id=selected_concept.id if counts else "",
                demographics=demographics,
                competitors=competitors,
                routes=routes,
                competitor_counts_by_radius=counts,
                competitor_count_limit=self._runtime.settings.places_max_results,
            )
            try:
                narrative = await StructuredOutputRunner(
                    self._runtime.llm, self._runtime.prompts
                ).run(
                    operation="market_summary",
                    output_model=MarketNarrativeOutput,
                    task_template="analysis/market_summary.v1.jinja",
                    context={
                        "input_json": json.dumps(plain_facts(snapshot.model_dump()), default=str)
                    },
                )
                snapshot.summary = narrative.summary
            except AppError as exc:
                ctx.add_error(exc, "market_summary")
            return snapshot

        return await self._run(
            request_id=request_id, module="market", overrides=overrides, work=work
        )

    async def _resolve_point(self, project: object) -> tuple[GeoPoint, str]:
        from src.models.project_model import Project

        if not isinstance(project, Project):  # pragma: no cover - defensive typing boundary
            raise RuntimeError("Resolved project has an unexpected type")
        if project.lat is not None and project.lng is not None:
            return (
                GeoPoint(lat=project.lat, lng=project.lng),
                project.address or "Provided coordinates",
            )
        if not project.address:
            raise ValidationError(
                "Project address or latitude/longitude is required.", module="market"
            )
        geocoded = await self._runtime.geocoder.geocode(project.address)
        return geocoded.location, geocoded.formatted_address
