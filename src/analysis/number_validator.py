"""Guardrail for LLM narratives that must not invent numeric or currency facts."""

import re
from typing import Any

from src.core.exceptions import LLMOutputError

NUMBER_PATTERN = re.compile(r"(?<![A-Za-z])\$?\d[\d,]*(?:\.\d+)?%?")


def validate_narrative_numbers(value: Any, allowed_numbers: set[str]) -> None:
    """Reject any numeric token not represented in deterministic input context."""
    if isinstance(value, str):
        found = NUMBER_PATTERN.findall(value)
        invalid = [
            number for number in found if number.replace(",", "").lstrip("$") not in allowed_numbers
        ]
        if invalid:
            raise LLMOutputError(
                "Narrative introduced numbers not present in the deterministic input.",
                retryable=True,
            )
        return
    if isinstance(value, dict):
        for item in value.values():
            validate_narrative_numbers(item, allowed_numbers)
    elif isinstance(value, list):
        for item in value:
            validate_narrative_numbers(item, allowed_numbers)
