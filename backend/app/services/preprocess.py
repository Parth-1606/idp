"""Preprocessing service (Stage 2).

Planned API:
- pdf_to_images(pdf_bytes) -> list[page_image]      # PyMuPDF
- deskew(image) -> image                            # OpenCV
- denoise(image) -> image                           # OpenCV
- preprocess_document(path) -> list[page_image]     # composed pipeline
"""
