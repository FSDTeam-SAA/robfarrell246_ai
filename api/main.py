"""Create the FastAPI application and register HTTP routers; no business logic belongs here."""

from fastapi import FastAPI

from api.controllers import (
    agent_controller,
    chat_controller,
    health_controller,
    ingestion_controller,
    rag_controller,
)
from api.exception_handlers import register_exception_handlers
from src.core.config import get_settings


def create_app() -> FastAPI:
    """Build the configured API application."""
    settings = get_settings()
    app = FastAPI(title=settings.app_name)
    register_exception_handlers(app)
    for router in (
        health_controller.router,
        chat_controller.router,
        rag_controller.router,
        agent_controller.router,
        ingestion_controller.router,
    ):
        app.include_router(router, prefix="/api/v1")
    return app


app = create_app()
