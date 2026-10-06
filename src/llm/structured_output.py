"""Run a schema-validated LLM call with one retry; module-specific prompts do not belong here."""

from collections.abc import Sequence
from typing import Any, TypeVar

from pydantic import BaseModel
from pydantic import ValidationError as PydanticValidationError

from src.core.exceptions import LLMOutputError
from src.core.logger import get_logger
from src.llm.base import LLMProvider, LLMRequest
from src.llm.prompt_loader import PromptLoader
from src.models.image_model import ImageBlob

T = TypeVar("T", bound=BaseModel)
logger = get_logger(__name__)
BASE_SYSTEM_TEMPLATE = "analysis/system_base.v1.jinja"


class StructuredOutputRunner:
    """Render prompts, call the LLM with a JSON schema, and validate with Pydantic."""

    def __init__(self, provider: LLMProvider, prompts: PromptLoader) -> None:
        self._provider = provider
        self._prompts = prompts

    @property
    def prompt_version(self) -> str:
        """Return the version of the prompt set in use."""
        return self._prompts.prompt_version

    async def run(
        self,
        *,
        operation: str,
        output_model: type[T],
        task_template: str,
        context: dict[str, Any],
        system_templates: Sequence[str] = (),
        images: Sequence[ImageBlob] = (),
        max_attempts: int = 2,
    ) -> T:
        """Return a validated `output_model`; one retry on invalid output, then LLMOutputError."""
        request = LLMRequest(
            operation=operation,
            system_prompts=[
                self._prompts.render(BASE_SYSTEM_TEMPLATE),
                *(self._prompts.render(name) for name in system_templates),
            ],
            user_prompt=self._prompts.render(task_template, **context),
            json_schema=output_model.model_json_schema(),
            images=list(images),
        )
        last_error = "unknown"
        for attempt in range(1, max_attempts + 1):
            try:
                response = await self._provider.generate_json(request)
                return output_model.model_validate(response.data)
            except PydanticValidationError as exc:
                last_error = f"schema validation failed ({exc.error_count()} errors)"
            except LLMOutputError as exc:
                if not exc.retryable:
                    raise
                last_error = exc.message
            logger.warning(
                "llm output invalid operation=%s attempt=%d: %s", operation, attempt, last_error
            )
        raise LLMOutputError(f"LLM output invalid after {max_attempts} attempts: {last_error}")
