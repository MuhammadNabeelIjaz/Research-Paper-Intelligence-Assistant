"""Pydantic schemas for the Research Paper Intelligence Assistant API."""

from __future__ import annotations

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    embedding_provider: str
    llm_provider: str


class DocumentResponse(BaseModel):
    id: str
    filename: str
    sha256: str
    file_size_bytes: int
    page_count: int | None
    title: str | None
    authors: str | None
    year: int | None
    status: str
    error_message: str | None
    created_at: str
    updated_at: str
    quality_warnings: list[str] = []
    pages_with_text: int | None = None
    index_state: str = "unknown"
    indexed_chunk_count: int | None = None
    index_error: str | None = None
    title_source: str | None = None
    authors_source: str | None = None
    year_source: str | None = None
    possible_duplicate_of: str | None = None
    duplicate_similarity: float | None = None


class DocumentPageResponse(BaseModel):
    page_number: int
    text: str
    section_headings: list[str]
    active_section: str | None


class UploadItemResponse(BaseModel):
    filename: str
    success: bool
    is_duplicate: bool = False
    indexed_chunks: int = 0
    duplicate_kind: str | None = None
    possible_duplicate_of: str | None = None
    index_state: str | None = None
    index_error: str | None = None
    document: DocumentResponse | None = None
    error: str | None = None


class BatchUploadResponse(BaseModel):
    succeeded_count: int
    failed_count: int
    duplicate_count: int
    results: list[UploadItemResponse]


class ChunkResponse(BaseModel):
    id: str | None
    document_id: str
    chunk_index: int
    text: str
    char_count: int
    page_start: int
    page_end: int
    section: str | None


class IndexResponse(BaseModel):
    document_id: str
    indexed_count: int
    reused_chunks: bool


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=4000)
    top_k: int = Field(default=5, ge=1, le=50)
    document_ids: list[str] | None = None
    year: int | None = None


class SearchResultResponse(BaseModel):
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
    also_in_documents: list[str] = []


class SearchResponse(BaseModel):
    query: str
    results: list[SearchResultResponse]
    warnings: list[str] = []
    unindexed_document_ids: list[str] = []


class CitationResponse(BaseModel):
    document_id: str
    paper_title: str | None
    filename: str
    page_start: int
    page_end: int
    section: str | None
    excerpt: str


class QARequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)
    top_k: int = Field(default=5, ge=1, le=25)
    document_ids: list[str] | None = None


class QAResponse(BaseModel):
    question: str
    answer: str
    citations: list[CitationResponse]
    has_sufficient_evidence: bool
    provider: str
    used_fallback_mode: bool
    warnings: list[str] = []
    unindexed_document_ids: list[str] = []


class StructuredSummaryResponse(BaseModel):
    document_id: str
    title: str | None
    authors: str | None
    year: int | None
    research_problem: str
    objective: str
    method: str
    dataset: str
    key_findings: str
    limitations: str
    citations: dict[str, list[CitationResponse]]
    provider: str
    warnings: list[str] = []


class CompareRequest(BaseModel):
    document_ids: list[str] = Field(..., min_length=2)
    focus: str | None = None


class ComparisonRowResponse(BaseModel):
    dimension: str
    values_by_paper: dict[str, str]
    citations_by_paper: dict[str, list[CitationResponse]]


class ConflictResponse(BaseModel):
    kind: str
    paper_ids: list[str]
    description: str
    citations: list[CitationResponse] = []


class ComparisonResponse(BaseModel):
    paper_ids: list[str]
    paper_titles: dict[str, str]
    rows: list[ComparisonRowResponse]
    synthesis: str
    disagreements: str
    provider: str
    disagreement_status: str = "not_assessed"
    conflicts: list[ConflictResponse] = []
    warnings: list[str] = []


class ReindexResponse(BaseModel):
    reindexed: list[str]
    failed: dict[str, str]
