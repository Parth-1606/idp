"""Unit tests for the preprocessing service (Stage 2)."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from app.services.preprocess import (
    PreprocessError,
    denoise,
    deskew,
    estimate_skew_angle,
    load_document_images,
    pdf_to_images,
    preprocess_document,
    preprocess_page,
)
from tests.conftest import make_test_image, write_sample_pdf


def _rotate(image: np.ndarray, angle: float) -> np.ndarray:
    """Rotate an image about its center, filling with white."""
    height, width = image.shape[:2]
    matrix = cv2.getRotationMatrix2D((width / 2, height / 2), angle, 1.0)
    return cv2.warpAffine(
        image,
        matrix,
        (width, height),
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=(255, 255, 255),
    )


# --------------------------------------------------------------------------- #
# PDF rasterization
# --------------------------------------------------------------------------- #
def test_pdf_to_images_returns_one_image_per_page(tmp_path: Path) -> None:
    pdf = write_sample_pdf(tmp_path / "sample.pdf", pages=2)

    images = pdf_to_images(pdf, dpi=72)

    assert len(images) == 2
    # At 72 DPI a 300x200pt page renders ~300x200 px.
    assert images[0].shape[1] == pytest.approx(300, abs=3)
    assert images[0].shape[0] == pytest.approx(200, abs=3)
    assert images[0].dtype == np.uint8


def test_pdf_to_images_rejects_garbage_pdf(tmp_path: Path) -> None:
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"%PDF-not actually a pdf")

    with pytest.raises(PreprocessError):
        pdf_to_images(bad)


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #
def test_load_document_images_png(tmp_path: Path) -> None:
    path = tmp_path / "page.png"
    cv2.imwrite(str(path), make_test_image())

    images = load_document_images(path)

    assert len(images) == 1
    assert images[0].shape == make_test_image().shape


def test_load_document_images_unknown_extension(tmp_path: Path) -> None:
    path = tmp_path / "notes.txt"
    path.write_bytes(b"hello")

    with pytest.raises(PreprocessError):
        load_document_images(path)


# --------------------------------------------------------------------------- #
# Denoise
# --------------------------------------------------------------------------- #
def test_denoise_preserves_shape_and_reduces_noise() -> None:
    rng = np.random.default_rng(42)
    clean = np.full((120, 160, 3), 128, dtype=np.uint8)
    noisy = clean.copy()
    mask = rng.random(noisy.shape) < 0.1
    noisy[mask] = 255  # salt noise

    result = denoise(noisy)

    assert result.shape == noisy.shape
    assert result.dtype == np.uint8
    assert np.std(result.astype(int)) < np.std(noisy.astype(int))


# --------------------------------------------------------------------------- #
# Deskew
# --------------------------------------------------------------------------- #
def test_skew_estimate_is_zero_for_level_content() -> None:
    angle = estimate_skew_angle(make_test_image())

    assert abs(angle) < 1.0


@pytest.mark.parametrize("tilt", [7.0, -7.0])
def test_deskew_corrects_known_tilt(tilt: float) -> None:
    tilted = _rotate(make_test_image(), tilt)

    estimated = estimate_skew_angle(tilted)
    assert abs(abs(estimated) - abs(tilt)) < 2.0, (
        f"expected ~{tilt}° skew, got {estimated}"
    )

    corrected = deskew(tilted)
    residual = estimate_skew_angle(corrected)
    assert abs(residual) < 1.0, f"residual skew {residual} after deskew"


def test_deskew_leaves_level_image_untouched() -> None:
    image = make_test_image()

    result = deskew(image)

    assert np.array_equal(result, image)


# --------------------------------------------------------------------------- #
# Composition
# --------------------------------------------------------------------------- #
def test_preprocess_page_runs_both_steps() -> None:
    result = preprocess_page(make_test_image())

    assert result.shape == make_test_image().shape


def test_preprocess_document_writes_numbered_pngs(tmp_path: Path) -> None:
    pdf = write_sample_pdf(tmp_path / "in.pdf", pages=3)
    out = tmp_path / "out"

    paths = preprocess_document(pdf, out, dpi=72)

    assert len(paths) == 3
    assert [p.name for p in paths] == [
        "page_001.png",
        "page_002.png",
        "page_003.png",
    ]
    assert all(p.exists() and p.stat().st_size > 0 for p in paths)
    # Saved files are valid PNGs readable by OpenCV again.
    assert cv2.imread(str(paths[0])) is not None


def test_preprocess_document_rejects_unreadable_file(tmp_path: Path) -> None:
    bad = tmp_path / "broken.png"
    bad.write_bytes(b"\x89PNG\r\n\x1a\n but not a real png")

    with pytest.raises(PreprocessError):
        preprocess_document(bad, tmp_path / "out")
