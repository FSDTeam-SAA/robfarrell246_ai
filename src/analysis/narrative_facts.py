"""Reader-friendly copies of computed facts for LLM prompts; stored results keep exact values."""

import re
from typing import Any

from src.utils.geo_math import miles_between

METERS_PER_MILE = 1609.344
CODE_WORD = re.compile(r"\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b")

# Internal bookkeeping that has no place in a text for owners.
_DROPPED = {
    "formula_version",
    "template_id",
    "place_id",
    "primary_type",
    "types",
    "location",
    "state_fips",
    "county_fips",
    "tract_fips",
    "tract_geoid",
}
_WHOLE_NUMBERS = {"score", "overall_score", "sqft", "total_sqft"}
_SCORES_BY_NAME = {"subscores"}
_SHARES_BY_NAME = {"normalized_weights"}
_COUNTS_BY_DISTANCE = {"competitor_counts_by_radius", "counts_by_radius"}


def _whole(value: float) -> int:
    """Round halves up, as the dashboards do."""
    return int(value + 0.5)


def _percent(value: float) -> str:
    return f"{_whole(value * 100)}%"


def _words(text: str) -> str:
    """Turn code words such as `retail_light` into plain words."""
    return CODE_WORD.sub(lambda match: match.group().replace("_", " "), text)


def _market(value: dict[str, Any]) -> dict[str, Any]:
    """Replace raw competitor and route records by names, miles and minutes."""
    competitors = value.get("competitors") or []
    origin = value["location"]
    facts = {key: item for key, item in value.items() if key not in {"competitors", "routes"}}
    facts["competitors"] = [
        {
            "name": place.get("name"),
            "miles": round(
                miles_between(
                    origin["lat"], origin["lng"], place["location"]["lat"], place["location"]["lng"]
                ),
                1,
            ),
        }
        for place in competitors
    ]
    facts["drive_times"] = [
        {
            "name": competitors[route["destination_index"]].get("name"),
            "minutes": max(1, _whole(route["duration_seconds"] / 60)),
            "miles": round((route.get("distance_meters") or 0) / METERS_PER_MILE, 1),
        }
        for route in value.get("routes") or []
        if route.get("duration_seconds") is not None
        and route["destination_index"] < len(competitors)
    ]
    return facts


def plain_facts(value: Any, *, keep_ids: bool = False) -> Any:
    """Return a copy without code names, with whole scores, whole dollars and percentages.

    `keep_ids` leaves `concept_id` as it is, for answers that must return it.
    """
    if isinstance(value, str):
        return _words(value)
    if isinstance(value, list):
        return [plain_facts(item, keep_ids=keep_ids) for item in value]
    if not isinstance(value, dict):
        return value
    if isinstance(value.get("location"), dict) and "competitors" in value:
        value = _market(value)
    facts: dict[str, Any] = {}
    for key, item in value.items():
        number = isinstance(item, int | float) and not isinstance(item, bool)
        if key in _DROPPED or (key == "floor_plan_confidence" and item == "not_requested"):
            continue
        if key == "concept_id" and keep_ids:
            facts[key] = item
        elif key in _SCORES_BY_NAME and isinstance(item, dict):
            facts[key] = {_words(name): _whole(score) for name, score in item.items()}
        elif key in _SHARES_BY_NAME and isinstance(item, dict):
            facts["weights"] = {_words(name): _percent(share) for name, share in item.items()}
        elif key in _COUNTS_BY_DISTANCE and isinstance(item, dict):
            facts[key] = {name.replace("_", " "): count for name, count in item.items()}
        elif number and key in _WHOLE_NUMBERS:
            facts[key] = _whole(item)
        elif number and key.endswith("_usd"):
            facts[key] = f"${_whole(item):,}"
        elif number and key == "ratio":
            facts["share"] = _percent(item)
        elif number and key == "condition_multiplier":
            facts["share_of_full_build_out_cost"] = _percent(item)
        else:
            facts[key] = plain_facts(item, keep_ids=keep_ids)
    return facts
