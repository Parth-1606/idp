"""Tests for the OCR service (Stage 3).

- Pure unit tests for the normalization helpers (no engines required).
- Engine integration tests: Tesseract always runs; PaddleOCR runs when its
  models are available (skips with a reason otherwise).
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pymupdf
import pytest

from app.models.ocr import OcrWord
from app.services.ocr import (
    OcrError,
    engine_order,
    normalize_confidence,
    ocr_document,
    ocr_page,
    parse_paddle_result,
    parse_tesseract_data,
    poly_to_bbox,
    words_to_text,
)

SAMPLE_TEXT_LINES = [
    "INVOICE INV-2026-0042",
    "Acme Corp 123 Main Street",
    "TOTAL 1234.56 USD",
]


def render_sample_page(lines: list[str] | None = None, dpi: int = 200) -> np.ndarray:
    """Render clean black-on-white text via PyMuPDF and rasterize it."""
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=200)
    y = 60
    for line in lines or SAMPLE_TEXT_LINES:
        page.insert_text((40, y), line, fontsize=18)
        y += 40
    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(dpi / 72, dpi / 72), alpha=False)
    doc.close()
    image = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
        pixmap.height, pixmap.width, pixmap.n
    )
    return cv2.cvtColor(image, cv2.COLOR_RGB2BGR)


# --------------------------------------------------------------------------- #
# Pure helpers
# --------------------------------------------------------------------------- #
def test_poly_to_bbox_from_quad() -> None:
    quad = [[10, 20], [50, 20], [50, 80], [10, 80]]
    assert poly_to_bbox(quad) == [10.0, 20.0, 50.0, 80.0]


def test_poly_to_bbox_from_xyxy_box() -> None:
    assert poly_to_bbox([3, 4, 30, 40]) == [3.0, 4.0, 30.0, 40.0]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (0.87, 0.87),
        (95.4, 0.954),
        (100, 1.0),
        (-1, 0.0),        # tesseract "no confidence"
        (-5, 0.0),
        (150, 1.0),       # clamped
        ("n/a", 0.0),
        (None, 0.0),
    ],
)
def test_normalize_confidence(raw: object, expected: float) -> None:
    assert normalize_confidence(raw) == pytest.approx(expected)


def test_parse_tesseract_data_filters_non_word_rows() -> None:
    data = {
        "level": [1, 5, 5, 5, 5],
        "text": ["", "Hello", "", "World", "95"],
        "left": [0, 10, 0, 100, 200],
        "top": [0, 20, 0, 20, 20],
        "width": [400, 60, 0, 70, 40],
        "height": [200, 30, 0, 30, 30],
        "conf": ["-1", "95.4", "-1", "-1", "88"],
    }
    words = parse_tesseract_data(data)

    assert [w.text for w in words] == ["Hello", "World", "95"]
    assert words[0].bbox == [10.0, 20.0, 70.0, 50.0]
    assert words[0].confidence == pytest.approx(0.954)
    assert words[1].confidence == 0.0  # conf -1 -> 0


def test_parse_paddle_result_with_polys() -> None:
    result = {
        "rec_texts": ["INVOICE", "", "TOTAL"],
        "rec_scores": [0.98, 0.5, 0.91],
        "rec_polys": np.array(
            [
                [[10, 10], [80, 10], [80, 30], [10, 30]],
                [[0, 0], [5, 0], [5, 5], [0, 5]],
                [[10, 60], [60, 60], [60, 80], [10, 80]],
            ],
            dtype=np.float32,
        ),
    }
    words = parse_paddle_result(result)

    assert [w.text for w in words] == ["INVOICE", "TOTAL"]  # empty skipped
    assert words[0].bbox == [10.0, 10.0, 80.0, 30.0]
    assert words[0].confidence == pytest.approx(0.98)


def test_parse_paddle_result_with_xyxy_boxes() -> None:
    result = {
        "rec_texts": ["OK"],
        "rec_scores": [0.5],
        "rec_boxes": np.array([[5, 6, 25, 36]], dtype=np.float32),
    }
    words = parse_paddle_result(result)
    assert words[0].bbox == [5.0, 6.0, 25.0, 36.0]


def test_parse_paddle_result_requires_boxes() -> None:
    with pytest.raises(OcrError):
        parse_paddle_result({"rec_texts": ["x"], "rec_scores": [0.9]})


def test_words_to_text_groups_lines() -> None:
    words = [
        OcrWord(text="World", bbox=[100, 20, 160, 50], confidence=0.9),
        OcrWord(text="Hello", bbox=[10, 20, 70, 50], confidence=0.9),
        OcrWord(text="Line2", bbox=[10, 90, 70, 120], confidence=0.9),
    ]
    assert words_to_text(words) == "Hello World\nLine2"


def test_words_to_text_empty() -> None:
    assert words_to_text([]) == ""


def test_engine_order_prefers_configured_engine(monkeypatch) -> None:
    assert engine_order("tesseract") == ["tesseract", "paddle"]
    assert engine_order("paddle") == ["paddle", "tesseract"]
    assert engine_order("bogus") == ["paddle", "tesseract"]  # invalid -> default


# --------------------------------------------------------------------------- #
# Engine integration (sample documents)
# --------------------------------------------------------------------------- #
def test_tesseract_reads_sample_document() -> None:
    image = render_sample_page()

    pages, used = ocr_document([image], engine="tesseract")

    assert used == "tesseract"
    assert len(pages) == 1
    text = pages[0].text.lower()
    assert "invoice" in text
    assert "2026" in text or "inv-2026-0042" in text
    # Every word box must be inside the image and well-formed.
    height, width = image.shape[:2]
    for word in pages[0].words:
        x1, y1, x2, y2 = word.bbox
        assert 0 <= x1 < x2 <= width
        assert 0 <= y1 < y2 <= height
        assert 0.0 <= word.confidence <= 1.0


def test_falls_back_when_preferred_engine_fails(monkeypatch) -> None:
    import app.services.ocr as ocr_module

    def broken_paddle(_image):
        raise OcrError("simulated paddle failure")

    monkeypatch.setattr(ocr_module, "_ocr_paddle", broken_paddle)

    pages, used = ocr_document([render_sample_page()], engine="paddle")

    assert used == "tesseract"
    assert pages[0].words, "fallback should still produce words"


def test_all_engines_failing_raises(monkeypatch) -> None:
    import app.services.ocr as ocr_module

    def broken(_image):
        raise OcrError("boom")

    monkeypatch.setattr(ocr_module, "_ocr_paddle", broken)
    monkeypatch.setattr(ocr_module, "_ocr_tesseract", broken)

    with pytest.raises(OcrError, match="all OCR engines failed"):
        ocr_document([render_sample_page()], engine="paddle")


def test_paddle_reads_sample_document() -> None:
    """Primary engine end-to-end; skips if models cannot be loaded."""
    image = render_sample_page()
    try:
        page = ocr_page(image, engine="paddle", page=1)
    except OcrError as exc:
        pytest.skip(f"PaddleOCR unavailable: {exc}")

    assert page.words, "paddle produced no words"
    assert "invoice" in page.text.lower()
