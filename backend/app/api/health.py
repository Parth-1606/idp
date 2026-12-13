"""Health check endpoint."""

import logging

from fastapi import APIRouter

from app.core.config import get_settings
from app.db.mongo import ping_db

logger = logging.getLogger(__name__)

router = APIRouter(tags=["system"])


@router.get("/health")
async def health() -> dict:
    """Liveness/readiness probe: reports app and database state."""
    settings = get_settings()
    db_ok = await ping_db()
    return {
        "status": "ok" if db_ok else "degraded",
        "database": "up" if db_ok else "down",
        "app": settings.app_name,
        "version": settings.app_version,
    }
