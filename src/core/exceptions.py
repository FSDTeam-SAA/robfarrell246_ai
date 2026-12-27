"""Application exception hierarchy; HTTP mapping and feature recovery do not belong here."""


class AppError(Exception):
    """Base application error carrying a safe message, a stable code, and retryability."""

    code: str = "internal_error"
    retryable: bool = False

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        retryable: bool | None = None,
        module: str | None = None,
    ) -> None:
        self.message = message
        if code is not None:
            self.code = code
        if retryable is not None:
            self.retryable = retryable
        self.module = module
        super().__init__(message)


class NotFoundError(AppError):
    """Requested resource was not found."""

    code = "not_found"


class ValidationError(AppError):
    """Domain validation failed."""

    code = "validation_error"


class UnsafeUrlError(ValidationError):
    """A caller-supplied URL failed the scheme or host allowlist."""

    code = "unsafe_url"


class AuthError(AppError):
    """The caller is not authenticated for this service."""

    code = "unauthorized"


class ConflictError(AppError):
    """The request conflicts with in-flight work."""

    code = "conflict"


class ConfigError(AppError):
    """Domain configuration or overrides are invalid."""

    code = "config_error"


class ProviderNotConfiguredError(AppError):
    """A required provider has no credentials or model configured."""

    code = "provider_not_configured"


class ProviderError(AppError):
    """An upstream provider call failed."""

    code = "provider_error"
    retryable = True

    def __init__(
        self, message: str, *, provider: str, retry_after: float | None = None, **kwargs: object
    ) -> None:
        self.provider = provider
        # Seconds the provider asked to wait before the next try, when it said so.
        self.retry_after = retry_after
        super().__init__(message, **kwargs)  # type: ignore[arg-type]


class LLMProviderError(ProviderError):
    """Configured LLM provider failed."""

    code = "llm_provider_error"


class LLMOutputError(AppError):
    """The LLM response could not be validated against the expected schema."""

    code = "llm_output_invalid"


class BackendError(ProviderError):
    """The VisionItForMe backend API failed."""

    code = "backend_error"


class JobError(AppError):
    """An asynchronous job failed or timed out."""

    code = "job_failed"


class RetrievalError(AppError):
    """Retrieval pipeline failed."""
