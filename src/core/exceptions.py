"""Application exception hierarchy; HTTP mapping and feature recovery do not belong here."""


class AppError(Exception):
    """Base application error carrying a safe message."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class NotFoundError(AppError):
    """Requested resource was not found."""


class ValidationError(AppError):
    """Domain validation failed."""


class LLMProviderError(AppError):
    """Configured LLM provider failed."""


class RetrievalError(AppError):
    """Retrieval pipeline failed."""
