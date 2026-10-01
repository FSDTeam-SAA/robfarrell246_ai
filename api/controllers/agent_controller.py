"""Agent HTTP endpoints; no tools, prompts, or workflows belong in this controller."""

from fastapi import APIRouter, Depends

from api.dependencies import get_agent_service
from api.schemas.agent_schema import AgentRunRequest, AgentRunResponse
from src.services.agent_service import AgentService

router = APIRouter(prefix="/agent", tags=["agent"])


@router.post("/run", response_model=AgentRunResponse)
async def run(
    request: AgentRunRequest, service: AgentService = Depends(get_agent_service)
) -> AgentRunResponse:
    """Delegate an agent run to the agent service."""
    return AgentRunResponse(result=service.run(request.task))
