"""Domain models for grounded RAG answers, structured summaries, and comparisons."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Citation:
    """Verifiable source citation pointing to a paper, page range, and excerpt."""

    document_id: str
    paper_title: str | None
    filename: str
    page_start: int
    page_end: int
    section: str | None
    excerpt: str


@dataclass(frozen=True)
class RAGAnswer:
    """Grounded Q&A response with supporting citations."""

    question: str
    answer: str
    citations: list[Citation]
    has_sufficient_evidence: bool
    provider: str
    used_fallback_mode: bool = False
    warnings: list[str] = field(default_factory=list)
