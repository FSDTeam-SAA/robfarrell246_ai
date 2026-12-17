"""Guardrail for LLM narratives that must not invent numeric or currency facts."""

import re
from decimal import Decimal
from typing import Any

from src.core.exceptions import LLMOutputError

NUMBER_PATTERN = re.compile(r"(?<![A-Za-z])\$?\d[\d,]*(?:\.\d+)?%?")


def validate_narrative_numbers(value: Any, allowed_numbers: set[str]) -> None:
    """Reject any number not in the deterministic input; "$250,000" equals 250000.0."""
    allowed = {_amount(number) for number in allowed_numbers}
    invalid = [token for token in _tokens(value) if not _is_allowed(token, allowed)]
    if invalid:
        raise LLMOutputError(
            "Narrative introduced numbers not present in the deterministic input.",
            retryable=True,
        )


def _tokens(value: Any) -> list[str]:
    if isinstance(value, str):
        return NUMBER_PATTERN.findall(value)
    if isinstance(value, dict):
        return [token for item in value.values() for token in _tokens(item)]
    if isinstance(value, list):
        return [token for item in value for token in _tokens(item)]
    return []


def _amount(token: str) -> Decimal:
    return Decimal(token.strip("$%").replace(",", ""))


def _is_allowed(token: str, allowed: set[Decimal]) -> bool:
    amount = _amount(token)
    # A supplied ratio of 0.25 may be written as 25%.
    return amount in allowed or (token.endswith("%") and amount / 100 in allowed)
