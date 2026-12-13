"""Intelligence service: prompt building + Gemini field extraction (Stage 5).

Planned API:
- build_prompt(ocr_text, doc_type) -> str
- extract_fields(ocr_text, doc_type) -> dict          # strict JSON via Gemini
- validate_and_normalize(fields, doc_type) -> dict    # ISO dates, numeric amounts
"""
