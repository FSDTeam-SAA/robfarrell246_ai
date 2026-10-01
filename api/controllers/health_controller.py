"""Health HTTP endpoint; operational status only, no service or AI workflow."""

from fastapi import APIRouter

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    """Return basic process health."""
    return {"status": "ok"}
