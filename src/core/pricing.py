"""Estimate provider call cost from the versioned pricing table; billing does not belong here."""

from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from src.core.exceptions import ConfigError

PRICING_FILE = "provider_pricing.yaml"


class TokenPrice(BaseModel):
    """USD per million tokens for one LLM model."""

    input_per_mtok: float = Field(ge=0)
    output_per_mtok: float = Field(ge=0)
    cache_write_per_mtok: float | None = Field(default=None, ge=0)
    cache_read_per_mtok: float | None = Field(default=None, ge=0)


class PricingTable(BaseModel):
    """Token prices per LLM model and unit prices per provider operation."""

    version: str
    llm: dict[str, TokenPrice]
    units: dict[str, dict[str, float]] = {}

    def llm_cost(
        self,
        model: str,
        input_tokens: int,
        output_tokens: int,
        cache_write_tokens: int = 0,
        cache_read_tokens: int = 0,
    ) -> float:
        """Return the estimated USD cost of one LLM call, falling back to the default row."""
        price = self.llm.get(model) or self.llm.get("default")
        if price is None:
            return 0.0
        write = price.cache_write_per_mtok
        read = price.cache_read_per_mtok
        total = (
            input_tokens * price.input_per_mtok
            + output_tokens * price.output_per_mtok
            + cache_write_tokens * (write if write is not None else price.input_per_mtok * 1.25)
            + cache_read_tokens * (read if read is not None else price.input_per_mtok * 0.1)
        )
        return round(total / 1_000_000, 6)

    def unit_cost(self, provider: str, operation: str, units: int = 1) -> float:
        """Return the estimated USD cost of `units` billable units of one provider operation."""
        return round(self.units.get(provider, {}).get(operation, 0.0) * units, 6)


def load_pricing(path: Path) -> PricingTable:
    """Read and validate a pricing YAML file."""
    try:
        return PricingTable.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (OSError, ValueError, yaml.YAMLError) as exc:
        raise ConfigError(f"Invalid pricing table at {path.name}: {exc}") from exc
