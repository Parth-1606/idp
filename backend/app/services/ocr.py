"""OCR service (Stage 3).

Planned API:
- ocr_page(image, engine) -> PageOcr(text, words[{text, bbox, confidence}])
- ocr_document(images, engine) -> list[PageOcr]

Engine selection via config `ocr_engine`: "paddle" (primary), "tesseract"
(fallback).
"""
