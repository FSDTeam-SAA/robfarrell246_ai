"""Resolve the project for a request from inline data or a backend reference."""

from typing import Any

from pydantic import ValidationError as PydanticValidationError

from src.core.exceptions import ValidationError
from src.models.project_model import Project
from src.services.runtime_service import RuntimeService


class ProjectService:
    """Inline `project` wins; otherwise fetch `project_ref` through the BackendClient."""

    def __init__(self, runtime: RuntimeService) -> None:
        self._runtime = runtime

    async def resolve(self, inline: dict[str, Any] | None, project_ref_id: str | None) -> Project:
        """Return a validated Project or raise ValidationError / NotFoundError."""
        if inline is not None:
            data = inline
        elif project_ref_id:
            data = await self._runtime.backend.get_project(project_ref_id)
        else:
            raise ValidationError("Either project or project_ref is required.", module="project")
        try:
            return Project.model_validate(data)
        except PydanticValidationError as exc:
            first = exc.errors()[0]
            location = ".".join(str(part) for part in first["loc"])
            raise ValidationError(
                f"Invalid project data at '{location}': {first['msg']}", module="project"
            ) from exc
