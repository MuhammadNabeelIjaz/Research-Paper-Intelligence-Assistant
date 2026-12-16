"""RAG question answering with page citations."""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence

from research_assistant.chunking.service import ChunkingService
from research_assistant.documents.repository import DocumentRepository
from research_assistant.rag.exceptions import LLMProviderError
from research_assistant.rag.llm import GroundedExtractiveFallbackProvider, LLMProvider
from research_assistant.rag import evidence as ev
from research_assistant.rag.grounding import Passage, supporting_passages
from research_assistant.rag.models import (
    Citation,
    RAGAnswer,
)
from research_assistant.rag.prompts import (
    QA_SYSTEM_PROMPT,
)
from research_assistant.search.models import SearchResult
from research_assistant.search.service import SearchService

logger = logging.getLogger(__name__)


_UNSUPPORTED = "was not supported by the passages it cited, so extracted text is shown instead"


def _excerpt(text: str, focus: str = "", max_len: int = 240) -> str:
    """Excerpt around the cited text. A second cited sentence that would be cut off is added (D11-01)."""
    excerpt = _excerpt_span(text, focus, max_len)
    cleaned = " ".join(text.split())
    claim = " ".join(re.sub(r"\[pp?\.[^\]]*\]", " ", focus).split())
    quoted = [s for s in re.split(r"(?<=[.!?])\s+", claim) if len(s) >= 30 and s[:40] in cleaned]
    if all(s[:40] in excerpt for s in quoted):
        return excerpt
    head = _excerpt_span(text, focus, max_len // 2)
    missing = next(s for s in quoted if s[:40] not in head)
    tail = _excerpt_span(cleaned[cleaned.find(missing[:40]):], max_len=max_len - len(head) - 5)
    return f"{head} ... {tail}"


def _excerpt_span(text: str, focus: str = "", max_len: int = 240) -> str:
    cleaned = " ".join(text.split()).strip()
    wanted = set(ev.tokens(focus)) - ev.STOPWORDS
    if wanted and len(cleaned) > max_len:  # D11-01: start at the sentence being cited
        opening = " ".join(focus.split())[:50]
        if (found := cleaned.find(opening)) >= 0:  # quoted text: show it from where it begins
            return cleaned[:max_len] if found == 0 else "..." + _excerpt_span(cleaned[found:], max_len=max_len - 3)
        sentences = re.split(r"(?<=[.!?])\s+", cleaned)
        best = max(sentences, key=lambda s: len(wanted & set(ev.tokens(s))) / (len(set(ev.tokens(s))) + 3))
        start = cleaned.find(best)
        if start > 0 and wanted & set(ev.tokens(best)):
            return "..." + _excerpt_span(cleaned[start:], max_len=max_len - 3)
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 3].rstrip() + "..."


def _citation_from_search(hit: SearchResult, focus: str = "") -> Citation:
    return Citation(
        document_id=hit.document_id,
        paper_title=hit.title,
        filename=hit.filename,
        page_start=hit.page_start,
        page_end=hit.page_end,
        section=hit.section,
        excerpt=_excerpt(hit.text, focus),
    )


def _format_page_label(page_start: int, page_end: int) -> str:
    return f"p. {page_start}" if page_start == page_end else f"pp. {page_start}-{page_end}"


class RAGService:
    """Grounded question answering over indexed papers."""

    def __init__(
        self,
        document_repository: DocumentRepository,
        chunking_service: ChunkingService,
        search_service: SearchService,
        llm_provider: LLMProvider,
    ) -> None:
        self._doc_repo = document_repository
        self._chunking = chunking_service
        self._search = search_service
        self._llm = llm_provider

    def answer_question(
        self,
        question: str,
        *,
        top_k: int = 5,
        document_ids: Sequence[str] | None = None,
        min_score: float | None = None,
    ) -> RAGAnswer:
        """Retrieve relevant passages and generate a strictly grounded, cited answer."""
        cleaned_q = question.strip()
        if not cleaned_q:
            raise ValueError("Question must not be empty.")

        if min_score is None:
            emb_name = getattr(getattr(self._search, "_embeddings", None), "name", "")
            min_score = ev.min_score_for(emb_name)

        hits = self._search.search(cleaned_q, top_k=top_k, document_ids=document_ids)
        is_extractive = isinstance(self._llm, GroundedExtractiveFallbackProvider)
        relevant = [h for h in hits if h.score >= min_score]
        if not relevant:
            msg = "Insufficient evidence in the uploaded papers to answer this question. "
            msg += "No sufficiently relevant passages were retrieved."
            return RAGAnswer(
                question=cleaned_q,
                answer=msg,
                citations=[],
                has_sufficient_evidence=False,
                provider=self._llm.name,
                used_fallback_mode=is_extractive,
            )

        terms = ev.content_terms(cleaned_q)
        citations = [_citation_from_search(h, ev.best_sentences(h.text, terms) if terms else "") for h in relevant]

        if is_extractive:
            return RAGAnswer(
                question=cleaned_q,
                answer=self._synthesize_extractive_qa(relevant, cleaned_q),
                citations=citations,
                has_sufficient_evidence=True,
                provider=self._llm.name,
                used_fallback_mode=True,
            )

        context_blocks = []
        for idx, hit in enumerate(relevant, start=1):
            label = hit.title or hit.filename
            pages = _format_page_label(hit.page_start, hit.page_end)
            sec = f" | Section: {hit.section}" if hit.section else ""
            context_blocks.append(f"[{idx}] {label} ({pages}{sec}):\n{hit.text}")

        user_prompt = (
            f"Question: {cleaned_q}\n\n"
            "Retrieved Passages:\n" + "\n\n".join(context_blocks)
        )
        try:
            answer_text = self._llm.generate(QA_SYSTEM_PROMPT, user_prompt)
        except LLMProviderError:
            logger.warning("LLM provider '%s' failed; falling back to extractive Q&A.", self._llm.name)
            return RAGAnswer(
                question=cleaned_q,
                answer=self._synthesize_extractive_qa(relevant, cleaned_q),
                citations=citations,
                has_sufficient_evidence=True,
                provider="extractive-fallback",  # D10-13: the model wrote none of this
                used_fallback_mode=True,
                warnings=["The language model request failed; extracted text is shown."],
            )
        if ev.looks_like_refusal(answer_text):
            # The model itself says the passages do not answer the question: report that consistently.
            return RAGAnswer(
                question=cleaned_q,
                answer="Insufficient evidence in the uploaded papers.",  # model text is unchecked (D9-01)
                citations=[],
                has_sufficient_evidence=False,
                provider=self._llm.name,
                used_fallback_mode=False,
            )
        used = supporting_passages(
            answer_text,
            [Passage(h.text, h.page_start, h.page_end, (h.title or "", h.filename)) for h in relevant],
        )
        if used is None:  # D9-01 (also covers an empty reply, D12-04)
            logger.warning("Unsupported answer from '%s' replaced by extractive Q&A.", self._llm.name)
            return RAGAnswer(
                question=cleaned_q,
                answer=self._synthesize_extractive_qa(relevant, cleaned_q),
                citations=citations,
                has_sufficient_evidence=True,
                provider=self._llm.name,
                used_fallback_mode=True,
                warnings=[f"The model's answer {_UNSUPPORTED}."],
            )
        return RAGAnswer(
            question=cleaned_q,
            answer=answer_text,
            citations=[_citation_from_search(relevant[i], answer_text) for i in used],
            has_sufficient_evidence=True,
            provider=self._llm.name,
            used_fallback_mode=False,
        )

    @staticmethod
    def _synthesize_extractive_qa(
        hits: Sequence[SearchResult], question: str = ""
    ) -> str:
        terms = ev.content_terms(question)
        lines = ["Based on the retrieved passages from the uploaded papers:"]
        for hit in hits[:3]:
            label = hit.title or hit.filename
            pages = _format_page_label(hit.page_start, hit.page_end)
            snippet = ev.best_sentences(hit.text, terms) if terms else _excerpt(hit.text, max_len=220)
            lines.append(f"- {snippet} [{label}, {pages}]")
        return "\n".join(lines)
