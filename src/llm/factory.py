"""Resolve configured LLM implementations; provider SDK calls do not belong here."""

from src.core.config import get_settings
from src.core.exceptions import LLMProviderError
from src.llm.base import BaseLLM


def get_llm() -> BaseLLM:
    """Return the configured LLM provider or explain that it is not installed."""
    provider = get_settings().llm_provider
    raise LLMProviderError(f"LLM provider '{provider}' is not implemented yet.")
