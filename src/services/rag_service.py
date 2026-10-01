"""RAG use-case boundary; HTTP routing and provider details do not belong here."""


class RagService:
    """Orchestrate RAG queries once it is implemented."""

    def query(self, query: str) -> str:
        """Run a RAG query."""
        raise NotImplementedError("Implement RagService.query with a RAG pipeline.")
