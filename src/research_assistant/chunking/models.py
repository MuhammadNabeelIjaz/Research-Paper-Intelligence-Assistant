"""Domain models for document chunks."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class DocumentChunk:
    """Immutable representation of a text chunk with page and section metadata."""

    document_id: str
    chunk_index: int
    text: str
    char_count: int
    page_start: int
    page_end: int
    section: str | None = None
    id: str | None = None
    created_at: str | None = None
    kind: str = "body"  # 'body' or 'references' (references are stored but never indexed)


@dataclass(frozen=True)
class ChunkingResult:
    """Result of a document chunking operation."""

    document_id: str
    chunks: list[DocumentChunk]
    reused_existing: bool = False
