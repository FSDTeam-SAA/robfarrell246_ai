"""Translate application errors into HTTP responses; business decisions do not belong here."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.core.exceptions import (
    AppError,
    AuthError,
    ConfigError,
    ConflictError,
    NotFoundError,
    ProviderError,
    ProviderNotConfiguredError,
    ValidationError,
)

STATUS_BY_ERROR: tuple[tuple[type[AppError], int], ...] = (
    (NotFoundError, 404),
    (ValidationError, 422),
    (ConfigError, 422),
    (AuthError, 401),
    (ConflictError, 409),
    (ProviderNotConfiguredError, 503),
    (ProviderError, 502),
)


def status_for(exc: AppError) -> int:
    """Return the HTTP status for an application error."""
    for error_type, status_code in STATUS_BY_ERROR:
        if isinstance(exc, error_type):
            return status_code
    return 500


def register_exception_handlers(app: FastAPI) -> None:
    """Attach standard application-error handlers."""

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=status_for(exc),
            content={
                "status": "failed",
                "errors": [
                    {
                        "module": exc.module or "service",
                        "code": exc.code,
                        "message": exc.message,
                        "retryable": exc.retryable,
                    }
                ],
            },
        )
