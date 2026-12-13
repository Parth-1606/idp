"""OCR result schemas.

Matches the spec data model:
  ocr: [ { page, text, words: [ { text, bbox:[x1,y1,x2,y2], confidence } ] } ]
"""

from pydantic import BaseModel, Field


class OcrWord(BaseModel):
    """A single recognized word with its pixel bounding box."""

    text: str
    bbox: list[float] = Field(
        description="[x1, y1, x2, y2] pixel coordinates (top-left origin)"
    )
    confidence: float = Field(ge=0.0, le=1.0, description="0.0 - 1.0")


class OcrPage(BaseModel):
    """OCR output for one page."""

    page: int = Field(ge=1, description="1-based page number")
    text: str = ""
    words: list[OcrWord] = []
