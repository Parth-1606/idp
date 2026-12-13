"""MongoDB connection management (Motor async driver)."""

import logging
from typing import Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_client: Optional[AsyncIOMotorClient] = None


def get_client() -> AsyncIOMotorClient:
    """Return a process-wide Motor client (created lazily)."""
    global _client
    if _client is None:
        settings = get_settings()
        _client = AsyncIOMotorClient(settings.mongodb_uri)
        logger.info("MongoDB client created for db=%s", settings.mongodb_db)
    return _client


def get_db() -> AsyncIOMotorDatabase:
    """Return the application database handle."""
    return get_client()[get_settings().mongodb_db]


async def ping_db() -> bool:
    """Return True when MongoDB answers a ping, False otherwise."""
    try:
        await get_client().admin.command("ping")
        return True
    except Exception as exc:  # noqa: BLE001 - any connection error means "down"
        logger.warning("MongoDB ping failed: %s", exc)
        return False


async def close_db() -> None:
    """Close the client on shutdown."""
    global _client
    if _client is not None:
        _client.close()
        _client = None
        logger.info("MongoDB client closed")
