"""Domain models (Pydantic schemas) for the records collection."""

from enum import Enum


class RecordStatus(str, Enum):
    """Lifecycle status of a document record (fixed by spec)."""

    PROCESSING = "processing"
    NEEDS_REVIEW = "needs_review"
    VERIFIED = "verified"
    FAILED = "failed"
