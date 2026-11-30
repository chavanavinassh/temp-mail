"""Health check router."""
from fastapi import APIRouter

from config import get_settings
from schemas import HealthResponse

router = APIRouter()
settings = get_settings()


@router.get("/health", response_model=HealthResponse, summary="Health check")
async def health_check() -> HealthResponse:
    return HealthResponse(status="ok", region=settings.region)
