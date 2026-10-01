"""RAG and ingestion HTTP contracts; retrieval implementation does not belong here."""

from pydantic import BaseModel, Field


class RagQueryRequest(BaseModel):
    """Input contract for a retrieval query."""

    query: str = Field(min_length=1)


class RagQueryResponse(BaseModel):
    """Output contract for a retrieval query."""

    answer: str


class IngestionRequest(BaseModel):
    """Input contract for a source to ingest."""

    source: str = Field(min_length=1)
