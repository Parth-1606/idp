"""OCR service: page images -> text + per-word bounding boxes.

Engines (spec): PaddleOCR is primary, Tesseract is the fallback; the preferred
one is chosen via `OCR_ENGINE` (paddle | tesseract). When the preferred engine
cannot load or fails at runtime, the other one is tried automatically — an
OcrError is raised only when every engine failed.

All engine-specific parsing is funnelled through small pure functions
(`poly_to_bbox`, `parse_paddle_result`, `parse_tesseract_data`, `words_to_text`)
so the normalization logic is unit-testable without the engines installed.
"""

from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path
from typing import Any

import numpy as np

from app.core.config import get_settings
from app.models.ocr import OcrPage, OcrWord

logger = logging.getLogger(__name__)

ENGINE_PADDLE = "paddle"
ENGINE_TESSERACT = "tesseract"
ALL_ENGINES = (ENGINE_PADDLE, ENGINE_TESSERACT)

# Common Windows install locations for the Tesseract binary.
_TESSERACT_CANDIDATES = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    r"C:\ProgramData\chocolatey\bin\tesseract.exe",
)


class OcrError(RuntimeError):
    """Raised when no OCR engine could process the document."""


# --------------------------------------------------------------------------- #
# Pure helpers (unit tested)
# --------------------------------------------------------------------------- #
def poly_to_bbox(poly: Any) -> list[float]:
    """Convert a 4-point polygon (Nx2) or an xyxy box into [x1, y1, x2, y2]."""
    points = np.asarray(poly, dtype=np.float64).reshape(-1, 2)
    x1, y1 = points.min(axis=0)
    x2, y2 = points.max(axis=0)
    return [float(x1), float(y1), float(x2), float(y2)]


def normalize_confidence(value: Any) -> float:
    """Clamp a confidence into [0, 1].

    PaddleOCR reports 0..1; Tesseract reports 0..100 and uses -1 for
    "no confidence information".
    """
    try:
        score = float(value)
    except (TypeError, ValueError):
        return 0.0
    if score < 0:
        return 0.0
    if score > 1.0:
        score /= 100.0
    return max(0.0, min(score, 1.0))


def parse_paddle_result(result: Any) -> list[OcrWord]:
    """Convert one paddleocr `predict` result into OcrWord objects."""
    texts = list(result.get("rec_texts") or [])
    scores = list(result.get("rec_scores") or [])
    boxes = result.get("rec_polys")
    if boxes is None:
        boxes = result.get("rec_boxes")
    if boxes is None:
        raise OcrError("paddle result is missing bounding boxes")

    words: list[OcrWord] = []
    for index, raw_text in enumerate(texts):
        text = str(raw_text).strip()
        if not text:
            continue
        score = scores[index] if index < len(scores) else 1.0
        words.append(
            OcrWord(
                text=text,
                bbox=poly_to_bbox(boxes[index]),
                confidence=normalize_confidence(score),
            )
        )
    return words


def parse_tesseract_data(data: dict) -> list[OcrWord]:
    """Convert a pytesseract `image_to_data` dict into OcrWord objects."""
    words: list[OcrWord] = []
    levels = data.get("level", [])
    texts = data.get("text", [])
    for index, level in enumerate(levels):
        if int(level) != 5:  # level 5 = individual word
            continue
        text = str(texts[index]).strip()
        if not text:
            continue
        left = float(data["left"][index])
        top = float(data["top"][index])
        width = float(data["width"][index])
        height = float(data["height"][index])
        if width <= 0 or height <= 0:
            continue
        words.append(
            OcrWord(
                text=text,
                bbox=[left, top, left + width, top + height],
                confidence=normalize_confidence(data["conf"][index]),
            )
        )
    return words


def words_to_text(words: list[OcrWord]) -> str:
    """Rebuild readable page text: words grouped into lines by vertical
    proximity, ordered left-to-right, lines joined with newlines.

    (Simple single-column assumption — good enough for English business
    documents fed to the classifier/extractor.)
    """
    if not words:
        return ""

    ordered = sorted(words, key=lambda w: ((w.bbox[1] + w.bbox[3]) / 2, w.bbox[0]))
    lines: list[tuple[float, list[OcrWord]]] = []
    for word in ordered:
        center = (word.bbox[1] + word.bbox[3]) / 2
        height = word.bbox[3] - word.bbox[1]
        if lines and abs(center - lines[-1][0]) <= max(4.0, 0.5 * height):
            lines[-1][1].append(word)
        else:
            lines.append((center, [word]))

    rendered: list[str] = []
    for _, line_words in lines:
        line_words.sort(key=lambda w: w.bbox[0])
        rendered.append(" ".join(w.text for w in line_words))
    return "\n".join(rendered)


# --------------------------------------------------------------------------- #
# Engine adapters
# --------------------------------------------------------------------------- #
_paddle_engine: Any = None
_paddle_init_error: str | None = None


def _get_paddle_engine() -> Any:
    """Create (once) and return the shared PaddleOCR instance."""
    global _paddle_engine, _paddle_init_error
    if _paddle_engine is not None:
        return _paddle_engine
    if _paddle_init_error is not None:
        raise OcrError(_paddle_init_error)
    try:
        # PaddlePaddle 3.3 crashes in the oneDNN/PIR inference path on Windows
        # ("ConvertPirAttribute2RuntimeAttribute not support ..."), so disable
        # paddlex's default mkldnn run mode. Must be set before paddlex/paddle
        # are first imported (the flag is read at import time).
        os.environ.setdefault("PADDLE_PDX_ENABLE_MKLDNN_BYDEFAULT", "0")
        from paddleocr import PaddleOCR

        _paddle_engine = PaddleOCR(
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
            lang="en",
        )
    except Exception as exc:  # noqa: BLE001 - any init failure is fatal here
        _paddle_init_error = f"PaddleOCR init failed: {exc}"
        logger.error(_paddle_init_error)
        raise OcrError(_paddle_init_error) from exc
    logger.info("PaddleOCR engine initialised (lang=en)")
    return _paddle_engine


def resolve_tesseract_cmd() -> str:
    """Locate the Tesseract executable (TESSERACT_CMD env wins)."""
    configured = get_settings().tesseract_cmd.strip()
    if configured:
        return configured
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in _TESSERACT_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    raise OcrError(
        "Tesseract executable not found — install Tesseract or set TESSERACT_CMD"
    )


def _ocr_paddle(image: np.ndarray) -> list[OcrWord]:
    engine = _get_paddle_engine()
    results = engine.predict(input=image)
    if not results:
        return []
    return parse_paddle_result(results[0])


def _ocr_tesseract(image: np.ndarray) -> list[OcrWord]:
    import pytesseract

    pytesseract.pytesseract.tesseract_cmd = resolve_tesseract_cmd()
    data = pytesseract.image_to_data(
        image, lang="eng", output_type=pytesseract.Output.DICT
    )
    return parse_tesseract_data(data)


# --------------------------------------------------------------------------- #
# Public API
# --------------------------------------------------------------------------- #
def engine_order(preferred: str | None = None) -> list[str]:
    """[preferred, other] — validates the config value, falls back to paddle."""
    choice = (preferred or get_settings().ocr_engine or ENGINE_PADDLE).lower()
    if choice not in ALL_ENGINES:
        logger.warning("Unknown OCR_ENGINE '%s' — using '%s'", choice, ENGINE_PADDLE)
        choice = ENGINE_PADDLE
    return [choice, *[e for e in ALL_ENGINES if e != choice]]


def ocr_page(image: np.ndarray, engine: str = ENGINE_PADDLE, page: int = 1) -> OcrPage:
    """OCR a single page image with a specific engine."""
    if image is None or getattr(image, "size", 0) == 0:
        raise OcrError(f"page {page}: empty image")
    choice = engine.lower()
    if choice == ENGINE_PADDLE:
        words = _ocr_paddle(image)
    elif choice == ENGINE_TESSERACT:
        words = _ocr_tesseract(image)
    else:
        raise OcrError(f"unknown OCR engine: {engine}")
    return OcrPage(page=page, text=words_to_text(words), words=words)


def ocr_document(
    images: list[np.ndarray], engine: str | None = None
) -> tuple[list[OcrPage], str]:
    """OCR every page, trying the preferred engine then the fallback.

    Returns (pages, engine_used). Raises OcrError only when all engines fail.
    """
    if not images:
        raise OcrError("no pages to OCR")

    failures: list[str] = []
    for candidate in engine_order(engine):
        try:
            pages = [
                ocr_page(image, candidate, page=index + 1)
                for index, image in enumerate(images)
            ]
            word_count = sum(len(p.words) for p in pages)
            logger.info(
                "OCR ok with '%s': %d page(s), %d word(s)",
                candidate,
                len(pages),
                word_count,
            )
            return pages, candidate
        except Exception as exc:  # noqa: BLE001 - fall back on any engine error
            failures.append(f"{candidate}: {exc}")
            logger.warning("OCR engine '%s' failed — %s", candidate, exc)

    raise OcrError("all OCR engines failed — " + " | ".join(failures))
