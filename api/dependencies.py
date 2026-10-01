"""FastAPI dependency providers; only API, services, and core imports belong here."""

from src.services.agent_service import AgentService
from src.services.chat_service import ChatService
from src.services.ingestion_service import IngestionService
from src.services.rag_service import RagService


def get_chat_service() -> ChatService:
    """Provide the chat service."""
    return ChatService()


def get_rag_service() -> RagService:
    """Provide the RAG service."""
    return RagService()


def get_agent_service() -> AgentService:
    """Provide the agent service."""
    return AgentService()


def get_ingestion_service() -> IngestionService:
    """Provide the ingestion service."""
    return IngestionService()
