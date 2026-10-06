"""Provider-neutral embedding contract (scaffold only); retrieval logic does not belong here."""

from abc import ABC, abstractmethod


class EmbeddingProvider(ABC):
    """Turn texts into vectors. Not used by any module yet; reserved for future RAG."""

    name: str

    @property
    @abstractmethod
    def is_configured(self) -> bool:
        """Return whether credentials and a model are present."""

    @abstractmethod
    async def embed(self, texts: list[str], *, operation: str = "embed") -> list[list[float]]:
        """Return one vector per input text, in order."""
