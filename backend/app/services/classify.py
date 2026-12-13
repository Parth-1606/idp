"""Document classification service (Stage 4).

Planned API:
- classify(ocr_text) -> (doc_type, confidence, source)
  where doc_type is one of: invoice | receipt | form | id
  Uses Gemini with a keyword-heuristic fallback when the call fails.
"""
