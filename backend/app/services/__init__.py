"""Processing & intelligence services.

Each pipeline step lives in its own module as an independently testable
function/service:

- preprocess.py  : PDF -> page images, deskew + denoise (OpenCV/PyMuPDF)  [Stage 2]
- ocr.py         : text + bounding boxes per word/line (PaddleOCR / Tesseract)  [Stage 3]
- classify.py    : document type: invoice / receipt / form / ID  [Stage 4]
- extract.py     : prompt building + Gemini field extraction + validation  [Stage 5]
"""
