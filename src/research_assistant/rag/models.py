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
    # Stage 6: diagnostics (unindexed papers skipped, why evidence was judged insufficient, ...)
    warnings: list[str] = field(default_factory=list)
    unindexed_document_ids: list[str] = field(default_factory=list)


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


@dataclass(frozen=True)
class PaperComparisonRow:
    """One comparison dimension across selected papers with per-paper citations."""

    dimension: str
    values_by_paper: dict[str, str]
    citations_by_paper: dict[str, list[Citation]] = field(default_factory=dict)


@dataclass(frozen=True)
class ConflictItem:
    """A possible or reported conflict between papers, with the evidence it rests on."""

    kind: str  # 'cross_reference_cue' (deterministic heuristic) | 'llm_validated'
    paper_ids: list[str]
    description: str
    citations: list[Citation] = field(default_factory=list)


@dataclass(frozen=True)
class ComparisonResult:
    """Multi-paper comparison table, synthesis, and noted disagreements."""

    paper_ids: list[str]
    paper_titles: dict[str, str]
    rows: list[PaperComparisonRow]
    synthesis: str
    disagreements: str
    provider: str = "extractive"
    # not_assessed | possible_conflicts | llm_conflicts_found | llm_none_found.
    # "none found" is only ever reported for a validated LLM analysis, never by the extractive path.
    disagreement_status: str = "not_assessed"
    conflicts: list[ConflictItem] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
