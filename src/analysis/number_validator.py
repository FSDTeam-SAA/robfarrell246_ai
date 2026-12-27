"""Guardrail for LLM narratives that must not invent numeric or currency facts."""

import re
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from src.core.exceptions import LLMOutputError

NUMBER_PATTERN = re.compile(r"(?<![A-Za-z])\$?\d[\d,]*(?:\.\d+)?%?")

# A narrative may round a supplied value to this many decimal places (67.43 -> 67 or 67.4).
_ROUNDING_PLACES = (0, 1, 2)
# A ratio is only rounded to two: 0.25 written as 0.3 would let an invented "30%" through.
_RATIO_ROUNDING_PLACES = (2,)


def _value(token: str) -> Decimal | None:
    """Numeric value of a matched token, ignoring `$`, thousands separators and `%`."""
    cleaned = token.replace(",", "").lstrip("$").rstrip("%").rstrip(".")
    try:
        return Decimal(cleaned)
    except InvalidOperation:
        return None


def _canonical(value: Decimal) -> str:
    """One spelling per value, so 122500, 122500.0 and 122,500 compare equal."""
    text = format(value.normalize(), "f")
    return "0" if text in {"-0", ""} else text


def _rounded(value: Decimal) -> set[str]:
    """The value plus its roundings: restating a supplied number less precisely adds no fact."""
    forms = {_canonical(value)}
    for places in _ROUNDING_PLACES if abs(value) >= 1 else _RATIO_ROUNDING_PLACES:
        forms.add(_canonical(value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)))
    return forms


def _forms(value: Decimal) -> set[str]:
    """Plain forms, plus `N%` forms so a supplied ratio such as 0.25 may be written as 25%."""
    return _rounded(value) | {f"{form}%" for form in _rounded(value * 100)}


def allowed_numbers(source: str) -> set[str]:
    """Canonical values a narrative may cite, taken from the deterministic input text."""
    allowed: set[str] = set()
    for token in NUMBER_PATTERN.findall(source):
        value = _value(token)
        if value is not None:
            allowed |= _forms(value)
    return allowed


def _is_allowed(token: str, allowed: set[str]) -> bool:
    value = _value(token)
    if value is None:
        return False
    if _canonical(value) in allowed:
        return True
    return token.endswith("%") and (
        f"{_canonical(value)}%" in allowed or _canonical(value / 100) in allowed
    )


def validate_narrative_numbers(value: Any, allowed_numbers: set[str]) -> None:
    """Reject numbers absent from the input; pass `allowed_numbers()` output as the allowlist."""
    allowed = {form for token in allowed_numbers for form in _token_forms(token)}
    _validate(value, allowed)


def _token_forms(token: str) -> set[str]:
    """Respell an allowed entry canonically without widening it (no extra rounding)."""
    value = _value(token)
    if value is None:
        return {token}
    return {f"{_canonical(value)}%" if token.endswith("%") else _canonical(value)}


def _validate(value: Any, allowed: set[str]) -> None:
    if isinstance(value, str):
        invalid = [
            token for token in NUMBER_PATTERN.findall(value) if not _is_allowed(token, allowed)
        ]
        if invalid:
            raise LLMOutputError(
                "Narrative introduced numbers not present in the deterministic input: "
                + ", ".join(invalid[:5]),
                retryable=True,
            )
        return
    if isinstance(value, dict):
        for item in value.values():
            _validate(item, allowed)
    elif isinstance(value, list):
        for item in value:
            _validate(item, allowed)
