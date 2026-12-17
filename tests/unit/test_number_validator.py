"""Verify the narrative number guardrail compares values, not spellings."""

import json

import pytest

from src.analysis.number_validator import allowed_numbers, validate_narrative_numbers
from src.core.exceptions import LLMOutputError

COST = json.dumps(
    {"low_usd": 122500.0, "high_usd": 269500.0, "sqft": 2450, "multiplier": 1.0, "weight": 0.25}
)


@pytest.mark.parametrize(
    "text",
    [
        "A range of $122,500 to $269,500 for 2,450 sq ft.",
        "The multiplier of 1.00 leaves the base unchanged.",
        "Demographics carry 25% of the score.",
        "122500.0 and 269500 are the bounds.",
    ],
)
def test_supplied_values_pass_in_any_spelling(text: str) -> None:
    validate_narrative_numbers(text, allowed_numbers(COST))


def test_rounded_supplied_values_pass() -> None:
    allowed = allowed_numbers(json.dumps({"score": 67.43}))
    validate_narrative_numbers("A fit of 67.4, roughly 67.", allowed)


@pytest.mark.parametrize(
    ("text", "invented"),
    [
        ("A range of $125,000.", "$125,000"),
        ("Expect 30% savings.", "30%"),
        ("About 3,000 sq ft.", "3,000"),
    ],
)
def test_invented_numbers_are_rejected(text: str, invented: str) -> None:
    with pytest.raises(LLMOutputError) as caught:
        validate_narrative_numbers(text, allowed_numbers(COST))
    assert invented in caught.value.message


def test_raw_tokens_are_still_accepted_as_allowed_numbers() -> None:
    validate_narrative_numbers({"a": ["$122,500"]}, {"122500.0"})
