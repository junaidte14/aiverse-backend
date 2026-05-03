"""
Health check endpoints
"""

from fastapi import APIRouter, Depends
from app.models.common import HealthCheck
from app.core.config import Settings, get_settings
from app.db.utils import check_database_connection
import datetime

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthCheck)
async def health_check(settings: Settings = Depends(get_settings)):
    """
    Health check endpoint

    Returns current system status and version information
    """
    return HealthCheck(
        status="healthy", version=settings.APP_VERSION, environment=settings.ENVIRONMENT
    )


@router.get("/health/database")
async def database_health():
    """DB health check endpoint"""
    from app.db.utils import check_database_connection, get_database_info

    is_connected = await check_database_connection()
    info = await get_database_info()

    return {"status": "healthy" if is_connected else "unhealthy", "database": info}


@router.get("/")
async def root(settings: Settings = Depends(get_settings)):
    """Root endpoint"""
    return {
        "message": f"Welcome to {settings.APP_NAME}",
        "version": settings.APP_VERSION,
        "docs": "/docs",
        "health": "/api/v1/health",
    }
