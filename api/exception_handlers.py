"""Translate application errors into HTTP responses; business decisions do not belong here."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from src.core.exceptions import AppError, NotFoundError, ValidationError


def register_exception_handlers(app: FastAPI) -> None:
    """Attach standard application-error handlers."""

    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        status_code = (
            404
            if isinstance(exc, NotFoundError)
            else 422
            if isinstance(exc, ValidationError)
            else 500
        )
        return JSONResponse(status_code=status_code, content={"detail": exc.message})
