"""Application settings.

Reads configuration from environment variables and an optional `.env` file
(looked up in the current working directory and its parent, so the backend
works whether it is started from the repo root or from `backend/`).
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application configuration backed by env vars / .env."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App
    app_name: str = "IDP API"
    app_version: str = "0.1.0"

    # Intelligence layer (Stage 4/5)
    gemini_api_key: str = ""

    # Data layer
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db: str = "idp"

    # Processing layer
    ocr_engine: str = "paddle"  # "paddle" | "tesseract"
    tesseract_cmd: str = ""     # explicit path to tesseract.exe (optional)

    # Uploads
    max_upload_mb: int = 10
    upload_dir: str = "uploads"  # relative to backend/ unless absolute

    # CORS
    cors_origins: str = "http://localhost:5173"

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def uploads_path(self) -> Path:
        """Absolute upload storage directory (backend/uploads by default)."""
        path = Path(self.upload_dir)
        if not path.is_absolute():
            path = Path(__file__).resolve().parents[2] / path
        return path


@lru_cache
def get_settings() -> Settings:
    """Cached settings instance (one per process)."""
    return Settings()
