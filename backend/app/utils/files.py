"""File validation helpers for the upload endpoint.

Everything here is pure and independently testable: extension allow-listing,
magic-byte content sniffing, safe filename construction and size-capped reads.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import BinaryIO

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"}

EXTENSION_MIME: dict[str, str] = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
}

# Magic-byte signatures checked against the first bytes of the file.
_MAGIC_PREFIXES: tuple[tuple[bytes, str], ...] = (
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"II*\x00", "image/tiff"),
    (b"MM\x00*", "image/tiff"),
    (b"II+\x00", "image/tiff"),  # BigTIFF, little-endian
    (b"MM\x00+", "image/tiff"),  # BigTIFF, big-endian
)

_CHUNK_SIZE = 1024 * 1024  # 1 MiB


class FileTooLargeError(Exception):
    """Raised when a stream exceeds the configured size limit."""


def sniff_content_type(header: bytes) -> str | None:
    """Return the MIME type implied by the file's magic bytes, or None."""
    for prefix, mime in _MAGIC_PREFIXES:
        if header.startswith(prefix):
            return mime
    return None


def safe_filename(name: str) -> str:
    """Reduce an arbitrary client filename to a safe basename."""
    base = Path(name.replace("\\", "/")).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base).strip("._")
    return (cleaned or "document")[:120]


def read_capped(fileobj: BinaryIO, max_bytes: int) -> bytes:
    """Read a binary stream in chunks, raising FileTooLargeError past the cap."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = fileobj.read(_CHUNK_SIZE)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise FileTooLargeError(f"file exceeds {max_bytes} bytes")
        chunks.append(chunk)
    return b"".join(chunks)
