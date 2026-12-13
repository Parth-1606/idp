"""Tests for POST /upload: validation, storage, preprocessing (Stage 2)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.conftest import make_png_bytes, make_pdf_bytes


@pytest.fixture()
def client() -> TestClient:
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def upload_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Point upload storage at a temp directory for the whole test module."""
    settings = Settings(upload_dir=str(tmp_path / "uploads"))
    monkeypatch.setattr("app.api.upload.get_settings", lambda: settings)
    return settings


@pytest.fixture(autouse=True)
def fake_ocr(monkeypatch: pytest.MonkeyPatch):
    """Upload tests exercise the endpoint, not the OCR engines.

    OCR itself is covered by tests/test_ocr.py (including real engines).
    """
    from app.models.ocr import OcrPage

    def _fake(images, engine=None):
        pages = [
            OcrPage(page=i + 1, text="MOCK TEXT", words=[])
            for i in range(len(images))
        ]
        return pages, engine or "paddle"

    monkeypatch.setattr("app.api.upload.ocr_document", _fake)


def _post_file(client: TestClient, name: str, content: bytes, mime: str):
    return client.post(
        "/upload",
        files={"file": (name, content, mime)},
    )


# --------------------------------------------------------------------------- #
# Happy paths
# --------------------------------------------------------------------------- #
def test_upload_png_returns_metadata_and_page_image(
    client: TestClient, upload_settings: Settings
) -> None:
    res = _post_file(client, "scan.png", make_png_bytes(), "image/png")

    assert res.status_code == 201, res.text
    body = res.json()
    assert body["filename"] == "scan.png"
    assert body["mime_type"] == "image/png"
    assert body["page_count"] == 1
    assert body["status"] == "processed"
    assert body["ocr_engine"] in ("paddle", "tesseract")
    assert len(body["ocr"]) == 1
    assert len(body["id"]) == 32  # uuid4 hex

    root = upload_settings.uploads_path
    file_path = root.parent / body["file_path"]
    page_path = root.parent / body["pages"][0]
    assert file_path.exists()
    assert page_path.exists()
    assert page_path.suffix == ".png"


def test_upload_pdf_processes_every_page(
    client: TestClient, upload_settings: Settings
) -> None:
    res = _post_file(client, "doc.pdf", make_pdf_bytes(pages=2), "application/pdf")

    assert res.status_code == 201, res.text
    body = res.json()
    assert body["page_count"] == 2
    assert len(body["pages"]) == 2
    root = upload_settings.uploads_path.parent
    for page in body["pages"]:
        assert (root / page).exists()


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #
def test_upload_rejects_disallowed_extension(client: TestClient) -> None:
    res = _post_file(client, "notes.txt", b"plain text", "text/plain")

    assert res.status_code == 415
    assert "Unsupported file type" in res.json()["detail"]


def test_upload_rejects_content_extension_mismatch(client: TestClient) -> None:
    # PNG bytes with a .pdf extension.
    res = _post_file(client, "fake.pdf", make_png_bytes(), "application/pdf")

    assert res.status_code == 415
    assert "does not match" in res.json()["detail"]


def test_upload_rejects_unrecognized_content(client: TestClient) -> None:
    res = _post_file(client, "weird.png", b"NOT_A_REAL_IMAGE_AT_ALL", "image/png")

    assert res.status_code == 415


def test_upload_rejects_empty_file(client: TestClient) -> None:
    res = _post_file(client, "empty.png", b"", "image/png")

    assert res.status_code == 400
    assert "empty" in res.json()["detail"]


def test_upload_rejects_oversize_file(
    client: TestClient, upload_settings: Settings
) -> None:
    # Force a 0-byte limit for this test only; any real content then trips it.
    upload_settings.max_upload_mb = 0
    res = _post_file(client, "big.png", make_png_bytes(), "image/png")

    assert res.status_code == 413
    assert "limit" in res.json()["detail"]


def test_upload_requires_file_field(client: TestClient) -> None:
    res = client.post("/upload")

    assert res.status_code == 422
