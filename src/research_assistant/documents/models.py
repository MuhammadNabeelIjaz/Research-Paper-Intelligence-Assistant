"""Domain models for PDF document management."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class DocumentStatus(str, Enum):
    """Processing lifecycle status for a document."""

    PENDING = "pending"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True)
class DocumentPage:
    """Extracted text and metadata for a single PDF page."""

    id: int | None
    document_id: str
    page_number: int
    text: str
    section_headings: list[str] = field(default_factory=list)
    active_section: str | None = None


@dataclass(frozen=True)
class Document:
    """Persisted research paper metadata and processing status."""

    id: str
    filename: str
    file_path: str
    sha256: str
    file_size_bytes: int
    page_count: int | None
    title: str | None
    authors: str | None
    year: int | None
    status: DocumentStatus
    error_message: str | None
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class ExtractedPage:
    """In-memory extraction output for a single page."""

    page_number: int
    text: str
    section_headings: list[str] = field(default_factory=list)
    active_section: str | None = None


@dataclass(frozen=True)
class ExtractionResult:
    """In-memory extraction output for a full PDF document."""

    page_count: int
    title: str | None
    authors: str | None
    year: int | None
    pages: list[ExtractedPage]


@dataclass(frozen=True)
class UploadResult:
    """Result of uploading a single PDF."""

    document: Document
    is_duplicate: bool = False


@dataclass(frozen=True)
class BatchUploadItemResult:
    """Outcome for one file in a batch PDF upload."""

    filename: str
    success: bool
    document: Document | None = None
    is_duplicate: bool = False
    error: str | None = None


@dataclass(frozen=True)
class BatchUploadResult:
    """Aggregated outcome for a batch PDF upload."""

    results: list[BatchUploadItemResult]

    @property
    def succeeded_count(self) -> int:
        """Number of files that succeeded (including duplicates)."""
        return sum(1 for item in self.results if item.success)

    @property
    def failed_count(self) -> int:
        """Number of files that failed."""
        return sum(1 for item in self.results if not item.success)

    @property
    def duplicate_count(self) -> int:
        """Number of files detected as duplicates."""
        return sum(1 for item in self.results if item.is_duplicate)
