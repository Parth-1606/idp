"""Shared test helpers: synthetic in-memory documents."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pymupdf


def make_test_image(width: int = 400, height: int = 300) -> np.ndarray:
    """A plain white BGR image with a black bar (document-like content)."""
    image = np.full((height, width, 3), 255, dtype=np.uint8)
    cv2.rectangle(image, (40, 120), (width - 40, 160), (0, 0, 0), -1)
    return image


def make_png_bytes() -> bytes:
    """Encode a synthetic page as PNG bytes."""
    ok, buffer = cv2.imencode(".png", make_test_image())
    assert ok
    return buffer.tobytes()


def make_pdf_bytes(pages: int = 1) -> bytes:
    """Build a tiny one-or-more page PDF in memory."""
    doc = pymupdf.open()
    for i in range(pages):
        page = doc.new_page(width=300, height=200)
        page.insert_text((40, 100), f"TEST DOCUMENT PAGE {i + 1}", fontsize=14)
    data = doc.tobytes()
    doc.close()
    return data


def write_sample_pdf(path: Path, pages: int = 1) -> Path:
    path.write_bytes(make_pdf_bytes(pages))
    return path
