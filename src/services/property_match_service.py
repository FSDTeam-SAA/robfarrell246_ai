"""Select backend property listings that fit a tenant's requirements, plus similar near-misses."""

import json
from typing import Any

from pydantic import ValidationError as PydanticValidationError

from src.analysis.property_matcher import PropertyMatcher, requirements_from_reference
from src.core.exceptions import (
    AppError,
    LLMOutputError,
    ProviderNotConfiguredError,
    ValidationError,
)
from src.core.logger import get_logger
from src.llm.structured_output import StructuredOutputRunner
from src.models.property_model import (
    PropertyAnalysis,
    PropertyMatchNarrativeOutput,
    PropertyMatchResult,
    TenantRequirements,
)
from src.services.execution_service import ModuleContext
from src.services.module_service import ModuleService

logger = get_logger(__name__)
MODULE = "property_match"


class PropertyMatchService(ModuleService):
    """Fetch listings from the backend, rank them deterministically, then optionally explain."""

    async def run(
        self,
        *,
        request_id: str,
        requirements: dict[str, Any],
        reference_analysis_id: str | None,
        statuses: list[str] | None,
        limit: int,
        explain: bool,
        overrides: dict[str, Any] | None,
    ) -> object:
        self._require_configured_backend()

        async def work(ctx: ModuleContext) -> PropertyMatchResult:
            config = ctx.config.config.property_match
            explicit = self._requirements(requirements)
            if reference_analysis_id:
                reference = self._analysis(
                    await self._runtime.backend.get_property_analysis(reference_analysis_id)
                )
                effective = requirements_from_reference(reference, explicit, config)
            else:
                effective = explicit
            if not effective.model_dump(exclude_defaults=True, exclude={"notes"}):
                raise ValidationError(
                    "Provide at least one requirement or a reference_analysis_id.", module=MODULE
                )
            candidates, skipped, truncated = await self._fetch_candidates()
            allowed = {status.lower() for status in statuses} if statuses else None
            pool = [
                item
                for item in candidates
                if item.analysis_id != reference_analysis_id
                and (allowed is None or (item.status or "").lower() in allowed)
            ]
            ranked = PropertyMatcher().rank(pool, effective, config, limit)
            result = PropertyMatchResult(
                requirements=effective,
                reference_analysis_id=reference_analysis_id,
                matches=ranked.matches,
                similar=ranked.similar,
                evaluated_count=len(pool),
                excluded_count=ranked.excluded_count,
                skipped_invalid_count=skipped,
                truncated=truncated,
            )
            if explain and (result.matches or result.similar):
                await self._explain(ctx, result, {item.analysis_id: item for item in pool})
            return result

        return await self._run(request_id=request_id, module=MODULE, overrides=overrides, work=work)

    def _require_configured_backend(self) -> None:
        if not self._runtime.backend.has_base_url:
            raise ProviderNotConfiguredError("PROVIDER_NOT_CONFIGURED: set BACKEND_API_URL.")

    @staticmethod
    def _requirements(data: dict[str, Any]) -> TenantRequirements:
        try:
            return TenantRequirements.model_validate(data)
        except PydanticValidationError as exc:
            first = exc.errors()[0]
            location = ".".join(str(part) for part in first["loc"])
            raise ValidationError(
                f"Invalid requirements at '{location}': {first['msg']}", module=MODULE
            ) from exc

    @staticmethod
    def _analysis(data: dict[str, Any]) -> PropertyAnalysis:
        try:
            return PropertyAnalysis.model_validate(data)
        except PydanticValidationError as exc:
            raise ValidationError(
                "Reference property analysis has an unexpected shape.", module=MODULE
            ) from exc

    async def _fetch_candidates(self) -> tuple[list[PropertyAnalysis], int, bool]:
        """Page through the backend list; returns (valid analyses, skipped count, truncated)."""
        settings = self._runtime.settings
        analyses: list[PropertyAnalysis] = []
        skipped = 0
        page = 1
        while True:
            batch = await self._runtime.backend.list_property_analyses(
                page=page, limit=settings.backend_page_size
            )
            for item in batch.items:
                try:
                    analyses.append(PropertyAnalysis.model_validate(item))
                except PydanticValidationError:
                    skipped += 1
            if page >= batch.total_pages or not batch.items:
                return analyses, skipped, False
            if page >= settings.backend_max_pages:
                logger.warning("property list truncated at %d pages", page)
                return analyses, skipped, True
            page += 1

    async def _explain(
        self,
        ctx: ModuleContext,
        result: PropertyMatchResult,
        by_id: dict[str, PropertyAnalysis],
    ) -> None:
        """Attach Claude rationales for the returned ids only; failure leaves results partial."""
        ranked = [*result.matches, *result.similar]
        allowed_ids = {item.analysis_id for item in ranked}
        payload = {
            "tenant_requirements": result.requirements.model_dump(exclude_defaults=True),
            "properties": [
                {
                    **item.model_dump(exclude={"rationale", "formula_version"}),
                    "landlord_notes": by_id[item.analysis_id].lease_terms.landlord_notes,
                    "landlord_preferences": by_id[item.analysis_id].analysis_preferences.model_dump(
                        exclude_none=True
                    ),
                }
                for item in ranked
            ],
        }
        try:
            narrative = await StructuredOutputRunner(self._runtime.llm, self._runtime.prompts).run(
                operation="property_match_rationale",
                output_model=PropertyMatchNarrativeOutput,
                task_template="analysis/property_match_rationale.v1.jinja",
                context={"input_json": json.dumps(payload)},
            )
            rationales = {item.analysis_id: item.rationale for item in narrative.rationales}
            unexpected = set(rationales) - allowed_ids
            if unexpected:
                raise LLMOutputError(
                    "Property rationale returned ids outside the ranked list.", retryable=True
                )
            for item in ranked:
                item.rationale = rationales.get(item.analysis_id)
        except AppError as exc:
            ctx.add_error(exc, "property_match_rationale")
