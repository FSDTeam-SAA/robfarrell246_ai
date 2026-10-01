"""Ingestion HTTP endpoint; validation and delegation only, never loading logic."""

from fastapi import APIRouter, Depends

from api.dependencies import get_ingestion_service
from api.schemas.rag_schema import IngestionRequest
from src.services.ingestion_service import IngestionService

router = APIRouter(prefix="/ingestion", tags=["ingestion"])


@router.post("")
async def ingest(
    request: IngestionRequest, service: IngestionService = Depends(get_ingestion_service)
) -> dict[str, str]:
    """Delegate an ingestion request to the ingestion service."""
    return service.ingest(request.source)
