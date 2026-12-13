"""FastAPI application entry point."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api import health, upload
from app.core.config import get_settings
from app.core.logging import setup_logging
from app.db.mongo import close_db

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    settings = get_settings()
    logger.info("Starting %s v%s", settings.app_name, settings.app_version)
    yield
    await close_db()
    logger.info("Shutdown complete")


def create_app() -> FastAPI:
    """Application factory (used by uvicorn and by tests)."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Intelligent Document Processing (IDP): "
            "upload -> preprocess -> OCR -> classify -> extract -> review."
        ),
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(upload.router)

    # Serve stored files (originals + preprocessed page images) so the
    # frontend can render pages and OCR overlays. Starlette's StaticFiles
    # blocks path traversal; the directory only contains our own uploads.
    settings.uploads_path.mkdir(parents=True, exist_ok=True)
    app.mount("/uploads", StaticFiles(directory=settings.uploads_path), name="uploads")
    return app


app = create_app()
