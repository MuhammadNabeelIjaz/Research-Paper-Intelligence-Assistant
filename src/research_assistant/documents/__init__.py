"""PDF document management package."""

from research_assistant.documents.exceptions import (
    CorruptedPDFError,
    DocumentError,
    DocumentNotFoundError,
    DocumentStorageError,
    EmptyPDFTextError,
    EncryptedPDFError,
    ExtractionError,
    InvalidPDFError,
)
from research_assistant.documents.models import (
    BatchUploadItemResult,
    BatchUploadResult,
    Document,
    DocumentPage,
    DocumentStatus,
    ExtractedPage,
    ExtractionResult,
    UploadResult,
)
from research_assistant.documents.repository import DocumentRepository
from research_assistant.documents.service import DocumentService

__all__ = [
    "BatchUploadItemResult",
    "BatchUploadResult",
    "CorruptedPDFError",
    "Document",
    "DocumentError",
    "DocumentNotFoundError",
    "DocumentPage",
    "DocumentRepository",
    "DocumentService",
    "DocumentStatus",
    "DocumentStorageError",
    "EmptyPDFTextError",
    "EncryptedPDFError",
    "ExtractedPage",
    "ExtractionError",
    "ExtractionResult",
    "InvalidPDFError",
    "UploadResult",
]
