"""Domain exceptions for PDF document management."""

from __future__ import annotations


class DocumentError(Exception):
    """Base exception for document management errors."""


class InvalidPDFError(DocumentError):
    """Raised when an uploaded file fails PDF validation."""


class CorruptedPDFError(InvalidPDFError):
    """Raised when a PDF file is unreadable or structurally corrupted."""


class EncryptedPDFError(InvalidPDFError):
    """Raised when a PDF file is password-protected or encrypted."""


class DocumentNotFoundError(DocumentError):
    """Raised when a requested document does not exist."""


class DocumentStorageError(DocumentError):
    """Raised when storing or reading a PDF file on disk fails."""


class ExtractionError(DocumentError):
    """Raised when PDF text or metadata extraction fails unexpectedly."""


class EmptyPDFTextError(ExtractionError):
    """Raised when a PDF contains no extractable text (e.g., scanned/image-only)."""
