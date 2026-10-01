"""Provider-neutral LLM contract; concrete SDK integration belongs in providers."""

from abc import ABC, abstractmethod
from collections.abc import Iterator


class BaseLLM(ABC):
    """Abstract LLM provider interface."""

    @abstractmethod
    def generate(self, prompt: str) -> str:
        """Generate one complete response."""

    @abstractmethod
    def stream(self, prompt: str) -> Iterator[str]:
        """Yield a response incrementally."""
