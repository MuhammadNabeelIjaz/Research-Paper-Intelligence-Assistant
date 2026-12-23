"""Domain models for vector indexing and semantic search results."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class IndexResult:
    """Summary of indexing a document's chunks into the vector store."""

    document_id: str
    indexed_count: int
    reused_chunks: bool


@dataclass(frozen=True)
class SearchResult:
    """A single semantic search hit with source paper and page citation metadata."""

    chunk_id: str
    document_id: str
    chunk_index: int
    filename: str
    title: str | None
    year: int | None
    page_start: int
    page_end: int
    section: str | None
    text: str
    score: float
    # Other documents containing an identical passage (collapsed duplicates, F6).
    also_in_documents: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SearchOutcome:
    """Search hits plus diagnostics the caller should surface to the user (F8/F9/F3)."""

    results: list[SearchResult]
    warnings: list[str] = field(default_factory=list)
    unindexed_document_ids: list[str] = field(default_factory=list)
