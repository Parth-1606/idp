"""Upload endpoint: validation, storage and preprocessing (Stage 2).

Flow: validate extension -> size-capped read -> magic-byte check ->
store original -> preprocess every page -> return page metadata.

(From Stage 6 on, this endpoint will hand the pipeline to a background task
that also persists a MongoDB record.)
"""

from __future__ import annotations

import logging
import time
import uuid
from pathlib import Path

import cv2
from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel

from app.core.config import get_settings
from app.models.ocr import OcrPage
from app.services.ocr import OcrError, ocr_document
from app.services.preprocess import PreprocessError, preprocess_document
from app.utils.files import (
    ALLOWED_EXTENSIONS,
    EXTENSION_MIME,
    FileTooLargeError,
    read_capped,
    safe_filename,
    sniff_content_type,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["upload"])


class UploadResponse(BaseModel):
    """Metadata returned after a successful upload + preprocessing + OCR."""

    id: str
    filename: str
    mime_type: str
    page_count: int
    file_path: str
    pages: list[str]
    ocr_engine: str
    ocr: list[OcrPage]
    status: str = "processed"


@router.post("/upload", response_model=UploadResponse, status_code=201)
def upload(file: UploadFile = File(...)) -> UploadResponse:
    """Validate, store and preprocess an uploaded document."""
    started = time.perf_counter()
    settings = get_settings()

    # 1. Extension allow-list (cheap reject before reading the body).
    original = safe_filename(file.filename or "")
    extension = Path(original).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail=(
                f"Unsupported file type '{extension or 'unknown'}'. "
                "Allowed: PDF, PNG, JPG, JPEG, TIFF."
            ),
        )

    # 2. Size cap (streamed, never buffers more than the limit).
    try:
        data = read_capped(file.file, settings.max_upload_bytes)
    except FileTooLargeError:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds the {settings.max_upload_mb} MB limit.",
        )

    if not data:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")

    # 3. Magic-byte check: content must match the extension.
    mime = sniff_content_type(data)
    expected_mime = EXTENSION_MIME[extension]
    if mime is None:
        raise HTTPException(
            status_code=415,
            detail="File content does not match any supported format "
            "(unrecognized header).",
        )
    if mime != expected_mime:
        raise HTTPException(
            status_code=415,
            detail=f"File content ({mime}) does not match its extension "
            f"{extension} ({expected_mime}).",
        )

    # 4. Store the original: uploads/{id}/{filename}
    record_id = uuid.uuid4().hex
    destination_dir = settings.uploads_path / record_id
    destination_dir.mkdir(parents=True, exist_ok=True)
    source_path = destination_dir / original
    source_path.write_bytes(data)

    # 5. Preprocess every page -> uploads/{id}/page_001.png ...
    try:
        page_paths = preprocess_document(source_path, destination_dir)
    except PreprocessError as exc:
        logger.warning("Preprocess failed for %s: %s", original, exc)
        raise HTTPException(
            status_code=400, detail=f"Could not process document: {exc}"
        )
    except Exception as exc:  # noqa: BLE001 - keep the pipeline failure readable
        logger.exception("Unexpected preprocessing error for %s", original)
        raise HTTPException(
            status_code=500, detail=f"Preprocessing failed: {exc}"
        )

    # Paths are reported relative to the backend root, POSIX-style.
    root = settings.uploads_path.parent

    # 6. OCR every preprocessed page -> text + word bounding boxes.
    page_images = [cv2.imread(str(p)) for p in page_paths]
    try:
        ocr_pages, used_engine = ocr_document(page_images)
    except OcrError as exc:
        logger.error("OCR failed for %s: %s", original, exc)
        raise HTTPException(status_code=500, detail=f"OCR failed: {exc}")

    elapsed_ms = (time.perf_counter() - started) * 1000
    logger.info(
        "upload ok: %s (%s, %d page(s), ocr=%s, %d words, %.0f ms) -> %s",
        original,
        mime,
        len(page_paths),
        used_engine,
        sum(len(p.words) for p in ocr_pages),
        elapsed_ms,
        record_id,
    )

    return UploadResponse(
        id=record_id,
        filename=original,
        mime_type=mime,
        page_count=len(page_paths),
        file_path=source_path.relative_to(root).as_posix(),
        pages=[p.relative_to(root).as_posix() for p in page_paths],
        ocr_engine=used_engine,
        ocr=ocr_pages,
        status="processed",
    )
