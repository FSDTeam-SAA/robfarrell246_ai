"""Run one module request inside the common envelope: dedupe, config, usage, errors."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from src.core.exceptions import AppError, ProviderNotConfiguredError
from src.core.logger import bind_request_id, get_logger
from src.core.usage_collector import usage_scope
from src.models.domain_config_model import ConfigOverrides, ResolvedConfig
from src.models.envelope_model import ModuleErrorInfo, ModuleOutcome
from src.services.runtime_service import RuntimeService

logger = get_logger(__name__)


@dataclass
class ModuleContext:
    """Per-request state handed to module work; append non-fatal errors to `errors`."""

    request_id: str
    module: str
    config: ResolvedConfig
    errors: list[ModuleErrorInfo] = field(default_factory=list)

    def add_error(self, exc: AppError, module: str | None = None) -> None:
        """Record a non-fatal module failure (the outcome becomes `partial`)."""
        self.errors.append(error_info(exc, module or exc.module or self.module))


def error_info(exc: AppError, module: str) -> ModuleErrorInfo:
    """Convert an application error into the public error item."""
    return ModuleErrorInfo(
        module=module, code=exc.code, message=exc.message, retryable=exc.retryable
    )


ModuleWork = Callable[[ModuleContext], Awaitable[Any]]


class ExecutionService:
    """Envelope every module call identically for sync responses and async callbacks."""

    def __init__(self, runtime: RuntimeService) -> None:
        self._runtime = runtime

    async def run(
        self,
        *,
        request_id: str,
        module: str,
        overrides: ConfigOverrides | None,
        work: ModuleWork,
    ) -> ModuleOutcome:
        """Run `work` once per (module, request_id); concurrent duplicates share the result."""
        return await self._runtime.inflight.run(
            f"{module}:{request_id}", lambda: self.execute(request_id, module, overrides, work)
        )

    async def execute(
        self,
        request_id: str,
        module: str,
        overrides: ConfigOverrides | None,
        work: ModuleWork,
    ) -> ModuleOutcome:
        """Run `work` without deduplication (used by in-process jobs that already deduped)."""
        bind_request_id(request_id)
        registry = self._runtime.config_registry
        config_version = registry.base_version
        results: Any = None
        errors: list[ModuleErrorInfo] = []
        with usage_scope() as usage:
            try:
                resolved = registry.resolve(overrides)
                config_version = resolved.config_version
                context = ModuleContext(request_id=request_id, module=module, config=resolved)
                results = await work(context)
                errors = context.errors
            except ProviderNotConfiguredError:
                raise
            except AppError as exc:
                errors = [error_info(exc, exc.module or module)]
            except Exception:  # noqa: BLE001 - last-resort envelope for unexpected failures
                logger.exception("unhandled error in module=%s", module)
                errors = [
                    ModuleErrorInfo(
                        module=module,
                        code="internal_error",
                        message="Unexpected internal error.",
                        retryable=True,
                    )
                ]
        if results is None:
            status = "failed"
        else:
            status = "partial" if errors else "completed"
        logger.info("module=%s status=%s usage_items=%d", module, status, len(usage))
        return ModuleOutcome(
            request_id=request_id,
            status=status,
            results=results,
            errors=errors,
            usage=list(usage),
            config_version=config_version,
            prompt_version=self._runtime.prompts.prompt_version,
        )
