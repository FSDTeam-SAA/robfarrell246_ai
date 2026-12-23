"""Create the FastAPI application and register HTTP routers; no business logic belongs here."""

import utils.session
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from api.controllers import (
    analysis_controller,
    async_controller,
    health_controller,
    meta_controller,
    property_match_controller,
)
from api.dependencies import internal_secret_header
from api.exception_handlers import register_exception_handlers
from api.middleware.internal_auth_middleware import InternalAuthMiddleware
from src.core.config import Settings, get_settings
from src.core.logger import configure_logging
from src.services.runtime_service import RuntimeService

RuntimeFactory = Callable[[Settings], RuntimeService]

# Docs convenience only: remember the "Authorize" secret in the browser across reloads and
# open every operation ready to execute with its example body.
SWAGGER_UI_PARAMETERS = {
    "persistAuthorization": True,
    "tryItOutEnabled": True,
    "displayRequestDuration": True,
}


def _secrets(settings: Settings) -> list[str]:
    return [
        value.get_secret_value()
        for value in (
            settings.anthropic_api_key,
            settings.google_api_key,
            settings.vertex_api_key,
            settings.gemini_api_key,
            settings.census_api_key,
            settings.ai_service_internal_secret,
            settings.ai_callback_signing_secret,
            settings.backend_api_token,
        )
    ]


def create_app(
    settings: Settings | None = None, runtime_factory: RuntimeFactory = RuntimeService.build
) -> FastAPI:
    """Build the API application; `runtime_factory` lets tests inject fake providers."""
    settings = settings or get_settings()
    configure_logging(settings.log_level, _secrets(settings))

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.runtime = runtime_factory(settings)
        try:
            yield
        finally:
            await app.state.runtime.aclose()

    app = FastAPI(
        title="VisionItForMe AI Service",
        version=settings.app_version,
        lifespan=lifespan,
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url="/redoc" if settings.docs_enabled else None,
        openapi_url="/openapi.json" if settings.docs_enabled else None,
        swagger_ui_parameters=SWAGGER_UI_PARAMETERS,
    )
    app.add_middleware(
        InternalAuthMiddleware,
        secret=settings.ai_service_internal_secret.get_secret_value(),
        docs_public=settings.docs_enabled,
    )
    register_exception_handlers(app)
    app.include_router(health_controller.router)
    for router in (
        meta_controller.router,
        analysis_controller.router,
        async_controller.router,
        property_match_controller.router,
    ):
        app.include_router(router, dependencies=[Depends(internal_secret_header)])
    return app


app = create_app()
