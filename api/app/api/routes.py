"""HTTP endpoints."""

from fastapi import APIRouter

from app import __version__
from app.models import HealthResponse

router = APIRouter()


@router.get("/health", tags=["system"])
async def health() -> HealthResponse:
    """Liveness check. The web app also calls it on page load to wake the API."""
    return HealthResponse(status="ok", version=__version__)
