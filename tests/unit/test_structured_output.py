"""Verify schema validation with exactly one retry."""

import pytest
from pydantic import BaseModel

from src.core.exceptions import LLMOutputError
from src.llm.prompt_loader import PromptLoader
from src.llm.structured_output import StructuredOutputRunner
from tests.fakes import FakeLLM

TASK = "analysis/system_base.v1.jinja"  # any existing template works as the task prompt here


class Summary(BaseModel):
    summary: str
    points: list[str]


def runner(llm: FakeLLM) -> StructuredOutputRunner:
    return StructuredOutputRunner(llm, PromptLoader())


async def test_valid_first_try() -> None:
    llm = FakeLLM([{"summary": "s", "points": ["a"]}])
    result = await runner(llm).run(
        operation="t", output_model=Summary, task_template=TASK, context={}
    )
    assert result == Summary(summary="s", points=["a"])
    request = llm.requests[0]
    assert "explain results" in request.system_prompts[0]
    assert request.json_schema["required"] == ["summary", "points"]


async def test_retries_once_on_schema_failure() -> None:
    llm = FakeLLM([{"summary": 1}, {"summary": "s", "points": []}])
    result = await runner(llm).run(
        operation="t", output_model=Summary, task_template=TASK, context={}
    )
    assert result.summary == "s"
    assert len(llm.requests) == 2


async def test_gives_up_after_second_failure() -> None:
    llm = FakeLLM([{"summary": 1}, {"points": "x"}])
    with pytest.raises(LLMOutputError):
        await runner(llm).run(operation="t", output_model=Summary, task_template=TASK, context={})
    assert len(llm.requests) == 2


async def test_non_retryable_output_error_propagates_immediately() -> None:
    llm = FakeLLM([LLMOutputError("declined", retryable=False)])
    with pytest.raises(LLMOutputError, match="declined"):
        await runner(llm).run(operation="t", output_model=Summary, task_template=TASK, context={})
    assert len(llm.requests) == 1


def test_prompt_version_exposed() -> None:
    assert runner(FakeLLM()).prompt_version == "2026.12.1"
