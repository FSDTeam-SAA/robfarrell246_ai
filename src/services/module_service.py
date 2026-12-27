"""Shared internal helpers for analysis module services; HTTP concerns stay in api/."""

from collections.abc import Awaitable, Callable
from typing import Any

from src.core.exceptions import (
    AppError,
    ConfigError,
    ProviderNotConfiguredError,
    ValidationError,
)
from src.models.domain_config_model import ConceptDefinition, ConfigOverrides
from src.models.project_model import Project
from src.services.execution_service import ExecutionService, ModuleContext, error_info
from src.services.job_service import JobDelivery
from src.services.project_service import ProjectService
from src.services.runtime_service import RuntimeService


class ModuleService:
    """Resolve common project/config inputs and delegate envelope handling consistently."""

    def __init__(self, runtime: RuntimeService) -> None:
        self._runtime = runtime
        self._execution = ExecutionService(runtime)
        self._projects = ProjectService(runtime)

    async def _project(self, inline: dict[str, Any] | None, project_ref_id: str | None) -> Project:
        return await self._projects.resolve(inline, project_ref_id)

    @staticmethod
    def _overrides(data: dict[str, Any] | None) -> ConfigOverrides | None:
        return ConfigOverrides.model_validate(data) if data else None

    @staticmethod
    def _concept(
        context: ModuleContext, project: Project, explicit_id: str | None
    ) -> ConceptDefinition:
        concept_id = explicit_id or project.concept_id
        if not concept_id:
            raise ValidationError(
                "concept_id is required for this module.",
                module=context.module,
            )
        try:
            return context.config.config.concepts[concept_id]
        except KeyError as exc:
            raise ConfigError(f"Unknown concept_id '{concept_id}'.", module=context.module) from exc

    @staticmethod
    def _require_configured(provider: object, variable_hint: str) -> None:
        """Fail early with the exact setting needed by an endpoint-required provider."""
        if not bool(getattr(provider, "is_configured", False)):
            raise ProviderNotConfiguredError(
                f"PROVIDER_NOT_CONFIGURED: set {variable_hint}.",
            )

    def _delivery(self, callback_url: str | None) -> JobDelivery | None:
        """Return the signed-callback step of an async job, or None when the caller polls."""
        if not callback_url:
            return None

        async def deliver(payload: dict[str, Any]) -> dict[str, Any]:
            try:
                await self._runtime.callbacks.send(callback_url, payload)
            except AppError as exc:
                errors = [*payload.get("errors", []), error_info(exc, "callback").model_dump()]
                status = "failed" if payload.get("results") is None else "partial"
                return {**payload, "errors": errors, "status": status}
            return payload

        return deliver

    async def _run(
        self,
        *,
        request_id: str,
        module: str,
        overrides: dict[str, Any] | None,
        work: Callable[[ModuleContext], Awaitable[Any]],
    ) -> Any:
        return await self._execution.run(
            request_id=request_id,
            module=module,
            overrides=self._overrides(overrides),
            work=work,
        )
