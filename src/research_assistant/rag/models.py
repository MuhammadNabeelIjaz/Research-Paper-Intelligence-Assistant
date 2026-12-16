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


@dataclass(frozen=True)
class StructuredSummary:
    """Structured summary of a single research paper with evidence citations."""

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
    citations: dict[str, list[Citation]] = field(default_factory=dict)
    provider: str = "extractive"
    warnings: list[str] = field(default_factory=list)
