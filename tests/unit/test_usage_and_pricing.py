"""Verify usage collection scoping and cost estimation."""

import asyncio

from src.core.config import PROJECT_ROOT
from src.core.pricing import PricingTable, TokenPrice, load_pricing
from src.core.usage_collector import UsageRecord, record_usage, usage_scope

PRICING = load_pricing(PROJECT_ROOT / "configs" / "visionitforme" / "provider_pricing.yaml")


async def test_usage_scope_collects_from_child_tasks() -> None:
    async def child(name: str) -> None:
        record_usage(UsageRecord(provider=name, operation="op"))

    with usage_scope() as records:
        await asyncio.gather(child("a"), child("b"))
    assert sorted(r.provider for r in records) == ["a", "b"]


def test_record_outside_scope_is_ignored() -> None:
    record_usage(UsageRecord(provider="x", operation="y"))
    with usage_scope() as records:
        pass
    assert records == []


def test_llm_cost_uses_model_row_and_cache_rates() -> None:
    pricing = PricingTable(
        version="test",
        llm={
            "test-model": TokenPrice(
                input_per_mtok=4,
                output_per_mtok=20,
                cache_read_per_mtok=0.2,
            )
        },
    )
    cost = pricing.llm_cost("test-model", 1_000_000, 100_000, 0, 1_000_000)
    assert cost == round(4.0 + 2.0 + 0.20, 6)


def test_llm_cost_falls_back_to_default_row() -> None:
    assert PRICING.llm_cost("unknown-model", 1_000_000, 0) == 4.0


def test_unit_cost() -> None:
    assert PRICING.unit_cost("google_routes", "route_matrix_element", 5) == 0.025
    assert PRICING.unit_cost("census", "acs", 3) == 0.0
    assert PRICING.unit_cost("unknown", "op") == 0.0
