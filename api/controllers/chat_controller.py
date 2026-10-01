"""Chat HTTP endpoints; validate contracts and delegate only to ChatService."""

from fastapi import APIRouter, Depends

from api.dependencies import get_chat_service
from api.schemas.chat_schema import ChatRequest, ChatResponse
from src.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
async def chat(
    request: ChatRequest, service: ChatService = Depends(get_chat_service)
) -> ChatResponse:
    """Delegate a chat request to the chat service."""
    return ChatResponse(message=service.reply(request.message))
