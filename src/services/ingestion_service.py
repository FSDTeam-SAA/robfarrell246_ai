"""Ingestion use-case boundary; HTTP routing and loader implementation do not belong here."""


class IngestionService:
    """Orchestrate document ingestion once it is implemented."""

    def ingest(self, source: str) -> dict[str, str]:
        """Ingest a document source."""
        raise NotImplementedError(
            "Implement IngestionService.ingest with a RAG ingestion pipeline."
        )
