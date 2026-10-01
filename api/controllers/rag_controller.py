"""RAG HTTP endpoints; this layer contains contracts and service delegation only."""

from fastapi import APIRouter, Depends

from api.dependencies import get_rag_service
from api.schemas.rag_schema import RagQueryRequest, RagQueryResponse
from src.services.rag_service import RagService

router = APIRouter(prefix="/rag", tags=["rag"])


@router.post("/query", response_model=RagQueryResponse)
async def query(
    request: RagQueryRequest, service: RagService = Depends(get_rag_service)
) -> RagQueryResponse:
    """Delegate a RAG query to the RAG service."""
    return RagQueryResponse(answer=service.query(request.query))
