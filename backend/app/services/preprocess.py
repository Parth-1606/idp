"""Preprocessing service: document -> cleaned page images.

- PDF pages are rasterized with PyMuPDF at `PDF_DPI`.
- TIFF/multi-page TIFF and plain images are loaded with OpenCV.
- Every page is denoised (median filter) and deskewed (min-area-rect skew
  estimation + affine rotation).

Each function is small and independently testable; `preprocess_document`
composes them and writes `page_001.png`, `page_002.png`, ... into the output
directory.
"""

from __future__ import annotations

import logging
from pathlib import Path

import cv2
import numpy as np
import pymupdf

logger = logging.getLogger(__name__)

PDF_DPI = 200                 # rasterization resolution for PDF pages
_SKEW_MIN_AREA = 500          # min foreground pixels before skew is trusted
_SKEW_MAX_ANGLE = 15.0        # give up correcting beyond this (degrees)
_SKEW_MIN_ANGLE = 0.3         # ignore sub-degree skew
_DENOISE_KERNEL = 3


class PreprocessError(RuntimeError):
    """Raised when a document/image cannot be read or processed."""


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #
def pdf_to_images(pdf_path: str | Path, dpi: int = PDF_DPI) -> list[np.ndarray]:
    """Rasterize every page of a PDF into BGR numpy images."""
    try:
        doc = pymupdf.open(str(pdf_path))
    except Exception as exc:  # noqa: BLE001 - pymupdf raises many types
        raise PreprocessError(f"could not open PDF: {exc}") from exc

    try:
        if doc.page_count == 0:
            return []
        matrix = pymupdf.Matrix(dpi / 72.0, dpi / 72.0)
        images: list[np.ndarray] = []
        for page in doc:
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(
                pix.height, pix.width, pix.n
            )
            if pix.n == 3:
                arr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
            elif pix.n == 4:
                arr = cv2.cvtColor(arr, cv2.COLOR_RGBA2BGR)
            elif pix.n == 1:
                arr = cv2.cvtColor(arr, cv2.COLOR_GRAY2BGR)
            images.append(arr)
        return images
    finally:
        doc.close()


def load_document_images(src_path: str | Path, dpi: int = PDF_DPI) -> list[np.ndarray]:
    """Load all pages of a supported document (PDF, TIFF, PNG/JPG)."""
    path = Path(src_path)
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        return pdf_to_images(path, dpi=dpi)

    if suffix in {".tif", ".tiff"}:
        ok, pages = cv2.imreadmulti(str(path))
        if ok and pages:
            return list(pages)
        raise PreprocessError(f"could not read TIFF image: {path.name}")

    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise PreprocessError(f"could not read image: {path.name}")
    return [image]


# --------------------------------------------------------------------------- #
# Denoise
# --------------------------------------------------------------------------- #
def denoise(image: np.ndarray) -> np.ndarray:
    """Remove speckle noise with a median filter (shape preserving)."""
    if image.ndim not in (2, 3) or min(image.shape[:2]) < _DENOISE_KERNEL + 1:
        return image
    return cv2.medianBlur(image, _DENOISE_KERNEL)


# --------------------------------------------------------------------------- #
# Deskew
# --------------------------------------------------------------------------- #
def estimate_skew_angle(image: np.ndarray) -> float:
    """Estimate content skew in degrees, normalized to (-45, 45].

    Uses the min-area rectangle of the foreground (dark) pixels: a document
    whose text lines are perfectly horizontal yields ~0.
    """
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY) if image.ndim == 3 else image
    _, thresh = cv2.threshold(
        gray, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU
    )
    coords = np.column_stack(np.where(thresh > 0))
    if len(coords) < _SKEW_MIN_AREA:
        return 0.0

    angle = float(cv2.minAreaRect(coords)[-1])
    # OpenCV reports the rectangle angle in [0, 90) or [-90, 0] depending on
    # version; normalize either convention to a signed (-45, 45] content tilt.
    if angle > 45.0:
        angle -= 90.0
    elif angle < -45.0:
        angle += 90.0
    return angle


def deskew(image: np.ndarray, max_angle: float = _SKEW_MAX_ANGLE) -> np.ndarray:
    """Rotate the image to level its content; unchanged if skew is negligible."""
    angle = estimate_skew_angle(image)
    if abs(angle) < _SKEW_MIN_ANGLE or abs(angle) > max_angle:
        return image

    height, width = image.shape[:2]
    center = (width / 2.0, height / 2.0)
    # `angle` is the content's visual tilt; rotate by its inverse to level it.
    matrix = cv2.getRotationMatrix2D(center, -angle, 1.0)

    border = 255 if image.ndim == 2 or image.shape[2] == 1 else (255, 255, 255)
    rotated = cv2.warpAffine(
        image,
        matrix,
        (width, height),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=border,
    )
    logger.debug("deskew: corrected %.2f degrees", angle)
    return rotated


# --------------------------------------------------------------------------- #
# Composition
# --------------------------------------------------------------------------- #
def preprocess_page(image: np.ndarray) -> np.ndarray:
    """Full per-page pipeline: denoise, then deskew."""
    return deskew(denoise(image))


def preprocess_document(
    src_path: str | Path,
    out_dir: str | Path,
    dpi: int = PDF_DPI,
) -> list[Path]:
    """Process every page of `src_path` and save PNGs into `out_dir`.

    Returns the list of written page image paths (`page_001.png`, ...).
    Raises PreprocessError when the document cannot be read.
    """
    images = load_document_images(src_path, dpi=dpi)
    if not images:
        raise PreprocessError("document has no readable pages")

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)

    written: list[Path] = []
    for index, image in enumerate(images, start=1):
        processed = preprocess_page(image)
        target = out / f"page_{index:03d}.png"
        if not cv2.imwrite(str(target), processed):
            raise PreprocessError(f"failed to write page image: {target.name}")
        written.append(target)

    logger.info(
        "preprocessed %s: %d page(s) -> %s",
        Path(src_path).name,
        len(written),
        out,
    )
    return written
