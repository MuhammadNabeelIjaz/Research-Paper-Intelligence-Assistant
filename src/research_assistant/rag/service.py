"""RAG Q&A, structured paper summary, and multi-paper comparison service."""

from __future__ import annotations

import json
import logging
import math
import re
from collections import Counter
from collections.abc import Sequence

from research_assistant.chunking.exceptions import DocumentNotReadyError
from research_assistant.chunking.models import DocumentChunk
from research_assistant.chunking.service import ChunkingService
from research_assistant.documents.exceptions import DocumentNotFoundError
from research_assistant.documents.models import Document, DocumentStatus
from research_assistant.documents.repository import DocumentRepository
from research_assistant.rag.exceptions import InsufficientPapersError, LLMProviderError
from research_assistant.rag.llm import GroundedExtractiveFallbackProvider, LLMProvider
from research_assistant.rag import evidence as ev
from research_assistant.rag.grounding import Passage, supporting_passages
from research_assistant.rag.verifier import LLMClaimVerifier
from research_assistant.rag.models import (
    Citation,
    ComparisonResult,
    ConflictItem,
    PaperComparisonRow,
    RAGAnswer,
    StructuredSummary,
)
from research_assistant.rag.prompts import delimit
from research_assistant.rag.prompts import (
    COMPARISON_SYSTEM_PROMPT,
    QA_SYSTEM_PROMPT,
    SUMMARY_SYSTEM_PROMPT,
)
from research_assistant.search.models import SearchResult
from research_assistant.search.service import SearchService, sharing_words

logger = logging.getLogger(__name__)

_SUMMARY_FIELDS: tuple[str, ...] = (
    "research_problem",
    "objective",
    "method",
    "dataset",
    "key_findings",
    "limitations",
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_CROSS_PAPER_QUERY_RE = re.compile(
    r"(?i)\b(?:compare|comparison|difference|differ|versus|vs\.?|both|across|between|"
    r"which (?:papers?|studies|study|documents?)|in the library)\b"
)

_UNSUPPORTED = "was not supported by the passages it cited, so extracted text is shown instead"
_UNCONFIRMED = "could not be confirmed by the second-model check, so extracted text is shown instead"
_MISSING = ("Not found in paper", "Not specified")


_MODEL_PASSAGES = 24  # most passages per paper given to a language model
_EXTRACTIVE_BUDGET_CHARS = 1600  # total length of an extractive answer (all passages share it)
_RERANK_POOL = 20
_RERANK_WEIGHT = 0.3


def _best_passage_per_paper_first(hits: Sequence[SearchResult]) -> list[SearchResult]:
    """Move the highest-ranked passage of each paper to the front, keeping the ranking otherwise."""
    seen: set[str] = set()
    leaders: list[SearchResult] = []
    rest: list[SearchResult] = []
    for hit in hits:
        if hit.document_id in seen:
            rest.append(hit)
        else:
            seen.add(hit.document_id)
            leaders.append(hit)
    return leaders + rest


_LISTING_QUERY_RE = re.compile(r"(?i)\b(?:which (?:papers?|studies|study|documents?)|in the library|across)\b")
_MAX_COMPARED_PAPERS = 4
_TITLE_MATCH_WEIGHT = 0.3


def _rerank_by_terms(question: str, results: Sequence[SearchResult]) -> list[SearchResult]:
    """Order candidates by similarity plus the share of rare question terms they contain (D9-04)."""
    wanted = set(ev.content_terms(question))
    pool = [wanted & set(ev.tokens(h.text)) for h in results]
    idf = {t: math.log((len(pool) + 1) / (sum(t in p for p in pool) + 0.5)) for t in wanted}
    total = sum(idf.values()) or 1.0
    order = sorted(range(len(pool)), key=lambda i: -(results[i].score + _RERANK_WEIGHT * sum(idf[t] for t in pool[i]) / total))
    return [results[i] for i in order]


def _passage(doc: Document, chunk: DocumentChunk) -> Passage:
    return Passage(chunk.text, chunk.page_start, chunk.page_end, (doc.title or "", doc.filename))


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


def _citation_from_chunk(doc: Document, chunk: DocumentChunk, focus: str = "") -> Citation:
    return Citation(
        document_id=doc.id,
        paper_title=doc.title,
        filename=doc.filename,
        page_start=chunk.page_start,
        page_end=chunk.page_end,
        section=chunk.section,
        excerpt=_excerpt(chunk.text, focus),
    )


_AGREEMENT_RE = re.compile(r"(?i)\b(?:agree[sd]?|agreement|consistent|consensus|concur\w*|no (?:conflict|disagreement))\b")


def _quote_citations(item: dict, docs: Sequence[Document], sources: dict[str, list[DocumentChunk]]) -> list[Citation]:
    """The passage that holds each quoted side of a reported conflict."""
    found = []
    for side in ("a", "b"):
        doc = next(d for d in docs if d.id == item[f"paper_{side}"])
        quote = " ".join(re.findall(r"\w+", item[f"evidence_{side}"].lower()))
        for chunk in sources[doc.id]:
            if quote in " ".join(re.findall(r"\w+", chunk.text.lower())):
                found.append(_citation_from_chunk(doc, chunk, item[f"evidence_{side}"]))
                break
    return found


def _labels(library: Sequence[Document]) -> dict[str, str]:
    """A display name per paper; papers sharing a title also get their filename (CI-01)."""
    base = {d.id: d.title or d.filename for d in library}
    shared = Counter(v.casefold() for v in base.values())
    labels = {d.id: base[d.id] if shared[base[d.id].casefold()] < 2 else f"{base[d.id]} ({d.filename})" for d in library}
    repeated = Counter(labels.values())
    return {k: v if repeated[v] < 2 else f"{v} #{k[:8]}" for k, v in labels.items()}


def _format_page_label(page_start: int, page_end: int) -> str:
    return f"p. {page_start}" if page_start == page_end else f"pp. {page_start}-{page_end}"


def _extract_json_object(raw: str) -> dict | None:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            return None
        try:
            parsed = json.loads(match.group(0))
            return parsed if isinstance(parsed, dict) else None
        except json.JSONDecodeError:
            return None


def _keyword_score(text: str, query_tokens: set[str]) -> int:
    if not query_tokens:
        return 0
    tokens = set(_TOKEN_RE.findall(text.lower()))
    return len(tokens & query_tokens)


class RAGService:
    """Grounded Q&A, structured summarization, and multi-paper comparison service."""

    def __init__(
        self,
        document_repository: DocumentRepository,
        chunking_service: ChunkingService,
        search_service: SearchService,
        llm_provider: LLMProvider,
        verifier: LLMClaimVerifier | None = None,
    ) -> None:
        self._doc_repo = document_repository
        self._chunking = chunking_service
        self._search = search_service
        self._llm = llm_provider
        self._verifier = verifier

    def _require_ready_doc(self, document_id: str) -> Document:
        doc = self._doc_repo.get_by_id(document_id)
        if doc is None:
            raise DocumentNotFoundError(f"Document '{document_id}' was not found.")
        if doc.status != DocumentStatus.READY:
            raise DocumentNotReadyError(
                f"Document '{document_id}' is not READY (status={doc.status.value})."
            )
        return doc

    def _scope_vocabulary(self, doc_ids: Sequence[str], include_references: bool = False) -> frozenset[str]:
        """Union of stemmed tokens of all non-reference chunks of the given documents (cached per document version)."""
        cache = self.__dict__.setdefault("_vocab_cache", {})
        vocab: set[str] = set()
        for doc_id in doc_ids:
            doc = self._doc_repo.get_by_id(doc_id)
            if doc is None:
                continue
            key = (doc_id, doc.updated_at, doc.indexed_at, include_references)
            if key not in cache:
                words: set[str] = set()
                for chunk in self._chunking.get_chunks(doc_id):
                    if include_references or chunk.kind != "references":
                        words.update(ev.tokens(chunk.text))
                for stale in [k for k in cache if k[0] == doc_id]:
                    del cache[stale]
                cache[key] = frozenset(words)
            vocab |= cache[key]
        return frozenset(vocab)

    def _cross_paper_passages(self, question: str, scope_ids: Sequence[str], min_score: float) -> list[SearchResult]:
        """Fetch passages paper by paper, so one paper cannot fill the whole candidate pool.

        Papers are ranked by their best passage score plus the share of question terms found in their title.
        A listing question keeps up to five papers; otherwise the papers named by title (2-4) are kept.
        Returns each kept paper's best passage first, then each one's second passage.
        """
        terms = set(ev.content_terms(question))
        titles = {}
        for doc_id in scope_ids:
            doc = self._doc_repo.get_by_id(doc_id)
            titles[doc_id] = set(ev.tokens(f"{doc.title or ''}")) if doc else set()
        rare = {t for t in terms if sum(t in words for words in titles.values()) <= max(1, len(titles) // 2)}
        ranked: list[tuple[float, int, list[SearchResult]]] = []
        for doc_id in scope_ids:
            found = self._search.search_with_diagnostics(
                question, top_k=4, document_ids=[doc_id], require_shared_word=False
            ).results
            found = [h for h in _rerank_by_terms(question, found) if h.score >= min_score]
            if not found:
                continue
            named = len(rare & titles[doc_id])
            score = max(h.score for h in found) + _TITLE_MATCH_WEIGHT * named / max(len(rare), 1)
            ranked.append((score, named, found))
        ranked.sort(key=lambda item: -item[0])
        if _LISTING_QUERY_RE.search(question):
            keep = ranked[:5]
        else:
            keep = ranked[: min(max(2, sum(1 for r in ranked if r[1])), _MAX_COMPARED_PAPERS)]
        return [r[2][i] for i in range(2) for r in keep if i < len(r[2])]

    def _answer_reference(
        self, question: str, number: int, document_ids: Sequence[str] | None
    ) -> RAGAnswer | None:
        """Quote entry [number] of each searched paper's reference list; None when no paper has it (D9-05)."""
        scope_ids, _, _ = self._search.resolve_scope(document_ids)
        labels = _labels(self._doc_repo.list_all())
        lines, citations = ["Reference list entries in the uploaded papers:"], []
        for doc_id in scope_ids:
            found = ev.find_reference_entry(self._chunking.get_chunks(doc_id), number)
            doc = self._doc_repo.get_by_id(doc_id)
            if found is None or doc is None:
                continue
            text, chunk = found
            pages = _format_page_label(chunk.page_start, chunk.page_end)
            lines.append(f"- [{number}] {text} [{labels[doc_id]}, {pages}]")
            citations.append(_citation_from_chunk(doc, chunk, text))
        if not citations:
            return None
        return RAGAnswer(
            question=question,
            answer="\n".join(lines),
            citations=citations,
            has_sufficient_evidence=True,
            provider="extractive-fallback",
            used_fallback_mode=True,
        )

    def answer_question(
        self,
        question: str,
        *,
        top_k: int = 5,
        document_ids: Sequence[str] | None = None,
        min_score: float | None = None,
    ) -> RAGAnswer:
        """Retrieve relevant passages and generate a strictly grounded, cited answer.

        Explicit ``document_ids`` are validated strictly (404 unknown / 409 not ready or not indexed, F9).
        """
        cleaned_q = question.strip()
        if not cleaned_q:
            raise ValueError("Question must not be empty.")

        if min_score is None:
            emb_name = getattr(getattr(self._search, "_embeddings", None), "name", "")
            min_score = ev.min_score_for(emb_name)

        if (number := ev.asked_reference(cleaned_q)) is not None:
            if (listed := self._answer_reference(cleaned_q, number, document_ids)) is not None:
                return listed

        emb_name = str(getattr(getattr(self._search, "_embeddings", None), "name", ""))
        rerank = emb_name.startswith("hash-")  # D9-04: measured with hash embeddings only
        outcome = self._search.search_with_diagnostics(
            cleaned_q,
            top_k=max(top_k, _RERANK_POOL) if rerank else top_k,
            document_ids=document_ids,
            require_shared_word=False,  # filtered below, so the rerank's term weights are unaffected
        )
        hits = sharing_words(cleaned_q, _rerank_by_terms(cleaned_q, outcome.results)[:top_k]) if rerank else outcome.results
        warnings = list(outcome.warnings)
        is_extractive = isinstance(self._llm, GroundedExtractiveFallbackProvider)
        scope_ids, _, _ = self._search.resolve_scope(document_ids)
        _vocab = self._scope_vocabulary(scope_ids, include_references=ev.is_bibliographic_query(cleaned_q)) if scope_ids else None
        _terms = ev.content_terms(cleaned_q)
        if _vocab is not None and len(_terms) >= 3 and all(t in _vocab for t in _terms):
            min_score = min_score * ev.full_coverage_factor_for(getattr(getattr(self._search, "_embeddings", None), "name", ""))
        cross_paper = len(scope_ids) > 1 and bool(_CROSS_PAPER_QUERY_RE.search(cleaned_q))
        if cross_paper and (per_paper := self._cross_paper_passages(cleaned_q, scope_ids, min_score)):
            hits = per_paper
        assessment = ev.assess_question_evidence(
            cleaned_q,
            [h.text for h in hits],
            [h.score for h in hits],
            min_score=min_score,
            corpus_vocab=self._scope_vocabulary(scope_ids, include_references=ev.is_bibliographic_query(cleaned_q)) if scope_ids else None,
        )
        relevant = [h for h in hits if h.score >= min_score]
        if assessment.sufficient and scope_ids and (
            absent := ev.missing_identifiers(
                cleaned_q, (c.text for d in scope_ids for c in self._chunking.get_chunks(d))
            )
        ):
            assessment = ev.EvidenceAssessment(
                False, "the uploaded papers never mention: " + ", ".join(absent), missing_terms=absent
            )
        # D9-03: at library scope, a single-fact question must not pass solely by combining terms
        # scattered across unrelated papers (e.g. "kelpwise" in S01 + "gpu" in R01).
        if assessment.sufficient and relevant and len(scope_ids) > 1 and not _CROSS_PAPER_QUERY_RE.search(cleaned_q):
            include_refs = ev.is_bibliographic_query(cleaned_q)
            per_paper_ok = any(
                ev.assess_question_evidence(
                    cleaned_q,
                    [h.text for h in relevant if h.document_id == doc_id],
                    [h.score for h in relevant if h.document_id == doc_id],
                    min_score=min_score,
                    corpus_vocab=self._scope_vocabulary([doc_id], include_references=include_refs),
                ).sufficient
                for doc_id in {h.document_id for h in relevant}
            )
            if not per_paper_ok:
                assessment = ev.EvidenceAssessment(
                    False,
                    "no single paper in the retrieved results covers all key terms of the question",
                )
        if not relevant or not assessment.sufficient:
            msg = "Insufficient evidence in the uploaded papers to answer this question. "
            msg += (
                "No sufficiently relevant passages were retrieved."
                if not relevant
                else f"Related passages were found, but {assessment.reason}."
            )
            if outcome.unindexed_document_ids:
                msg += " Note: some papers are not indexed and were not searched (see warnings)."
            return RAGAnswer(
                question=cleaned_q,
                answer=msg,
                citations=[],
                has_sufficient_evidence=False,
                provider=self._llm.name,
                used_fallback_mode=is_extractive,
                warnings=warnings,
                unindexed_document_ids=outcome.unindexed_document_ids,
            )

        if cross_paper:
            relevant = _best_passage_per_paper_first(relevant)  # each paper's best passage leads
        if unseen := ev.unseen_quantities(cleaned_q, (c.text for d in scope_ids for c in self._chunking.get_chunks(d))):
            warnings.append(
                f"The question mentions {', '.join(unseen)}, which does not appear in the searched papers. "
                "Check the question's premise against the cited passages."
            )
        warnings.extend(self._disagreement_warnings(relevant))

        terms = ev.content_terms(cleaned_q)
        extractive_text, extractive_hits = self._extractive_answer(
            relevant, cleaned_q, _labels(self._doc_repo.list_all())
        )
        extractive_citations = [
            _citation_from_search(h, ev.best_sentences(h.text, terms) if terms else "") for h in extractive_hits
        ]
        common = {"warnings": warnings, "unindexed_document_ids": outcome.unindexed_document_ids}

        if is_extractive:
            return RAGAnswer(
                question=cleaned_q,
                answer=extractive_text,
                citations=extractive_citations,
                has_sufficient_evidence=True,
                provider=self._llm.name,
                used_fallback_mode=True,
                **common,
            )

        labels = _labels(self._doc_repo.list_all())
        context_blocks = []
        for idx, hit in enumerate(relevant, start=1):
            label = labels.get(hit.document_id, hit.title or hit.filename)
            pages = _format_page_label(hit.page_start, hit.page_end)
            sec = f" | Section: {hit.section}" if hit.section else ""
            context_blocks.append(f"[{idx}] {label} ({pages}{sec}):\n{delimit(hit.text)}")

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
                answer=extractive_text,
                citations=extractive_citations,
                has_sufficient_evidence=True,
                provider="extractive-fallback",  # D10-13: the model wrote none of this
                used_fallback_mode=True,
                warnings=warnings + ["The language model request failed; extracted text is shown."],
                unindexed_document_ids=outcome.unindexed_document_ids,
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
                **common,
            )
        used = supporting_passages(
            answer_text,
            [Passage(h.text, h.page_start, h.page_end, (h.title or "", h.filename)) for h in relevant],
        )
        reason = _UNSUPPORTED
        if used is not None and self._verifier is not None:
            if not self._verifier.verify([(answer_text, [relevant[i].text for i in used])])[0]:
                used, reason = None, _UNCONFIRMED
        if used is None:  # D9-01 (also covers an empty reply, D12-04)
            logger.warning("Unsupported answer from '%s' replaced by extractive Q&A.", self._llm.name)
            return RAGAnswer(
                question=cleaned_q,
                answer=extractive_text,
                citations=extractive_citations,
                has_sufficient_evidence=True,
                provider=self._llm.name,
                used_fallback_mode=True,
                warnings=warnings + [f"The model's answer {reason}."],
                unindexed_document_ids=outcome.unindexed_document_ids,
            )
        return RAGAnswer(
            question=cleaned_q,
            answer=answer_text,
            citations=[_citation_from_search(relevant[i], answer_text) for i in used],
            has_sufficient_evidence=True,
            provider=self._llm.name,
            used_fallback_mode=False,
            **common,
        )

    @staticmethod
    def _extractive_answer(
        hits: Sequence[SearchResult], question: str = "", labels: dict[str, str] | None = None
    ) -> tuple[str, list[SearchResult]]:
        """Assemble an extractive answer from the best passages within a total length budget.

        Passages are taken in ranking order, not only the first few. A passage whose snippet shares no
        question term is skipped, so the answer does not quote unrelated text. Returns the answer text
        and the passages it actually quotes, so the citations match the answer.
        """
        terms = ev.content_terms(question)
        header = "Based on the retrieved passages from the uploaded papers:"
        lines = [header]
        quoted: list[SearchResult] = []
        size = len(header)
        for hit in hits:
            snippet = ev.best_sentences(hit.text, terms) if terms else _excerpt(hit.text, max_len=220)
            if terms and not set(terms) & set(ev.tokens(snippet)):
                continue
            label = (labels or {}).get(hit.document_id, hit.title or hit.filename)
            pages = _format_page_label(hit.page_start, hit.page_end)
            line = f"- {snippet} [{label}, {pages}]"
            if quoted and size + 1 + len(line) > _EXTRACTIVE_BUDGET_CHARS:
                break
            lines.append(line)
            quoted.append(hit)
            size += 1 + len(line)
        if not quoted and hits:  # no snippet shared a term: show the top passage rather than nothing
            hit = hits[0]
            label = (labels or {}).get(hit.document_id, hit.title or hit.filename)
            snippet = ev.best_sentences(hit.text, terms) if terms else _excerpt(hit.text, max_len=220)
            lines.append(f"- {snippet} [{label}, {_format_page_label(hit.page_start, hit.page_end)}]")
            quoted.append(hit)
        return "\n".join(lines), quoted

    @staticmethod
    def _synthesize_extractive_qa(
        hits: Sequence[SearchResult], question: str = "", labels: dict[str, str] | None = None
    ) -> str:
        return RAGService._extractive_answer(hits, question, labels)[0]

    def summarize_paper(self, document_id: str) -> StructuredSummary:
        """Generate a structured summary with per-field citations and honest missing markers."""
        doc = self._require_ready_doc(document_id)
        chunks = self._chunking.get_chunks(document_id)
        if not chunks:
            chunks = self._chunking.chunk_document(document_id).chunks

        field_values, field_citations, selected = self._extractive_summary(doc, chunks)
        used_provider = "extractive-fallback"
        warnings: list[str] = []

        if not isinstance(self._llm, GroundedExtractiveFallbackProvider) and chunks:
            # Opening chunks plus the best-evidence chunk per field (never references / author blocks).
            body_chunks = [c for c in chunks if c.kind != "references"]
            chosen: dict[int, DocumentChunk] = {c.chunk_index: c for c in body_chunks[:3]}
            for fe in selected.values():
                chosen[fe.chunk.chunk_index] = fe.chunk
            for field_key in _SUMMARY_FIELDS:  # D11-02: runner-up passages for each field
                for c in ev.top_field_chunks(chunks, field_key):
                    if len(chosen) < _MODEL_PASSAGES:
                        chosen.setdefault(c.chunk_index, c)
            selected_chunks = [chosen[k] for k in sorted(chosen)]

            context = "\n\n".join(
                f"[{_format_page_label(c.page_start, c.page_end)}"
                f"{f', {c.section}' if c.section else ''}] {delimit(c.text)}"
                for c in selected_chunks
            )
            try:
                raw = self._llm.generate(
                    SUMMARY_SYSTEM_PROMPT,
                    f"Paper: {doc.title or doc.filename}\n\nPassages:\n{context}",
                )
                parsed = _extract_json_object(raw)
                if parsed:
                    passages = [_passage(doc, c) for c in selected_chunks]
                    rejected, omitted, unconfirmed = [], [], []
                    extracted = (dict(field_values), dict(field_citations))
                    accepted: dict[str, list[str]] = {}
                    for key in _SUMMARY_FIELDS:
                        val = parsed.get(key)
                        val = val.strip() if isinstance(val, str) else ""
                        if val.rstrip(".") in _MISSING:
                            field_values[key], field_citations[key] = val.rstrip("."), []
                        elif val:
                            used = supporting_passages(val, passages)
                            if used is None:
                                rejected.append(key)
                                continue
                            field_values[key] = val
                            field_citations[key] = [_citation_from_chunk(doc, selected_chunks[i], val) for i in used]
                            accepted[key] = [selected_chunks[i].text for i in used]
                        else:
                            omitted.append(key)
                            continue
                        used_provider = self._llm.name
                    if self._verifier is not None and accepted:
                        verdicts = self._verifier.verify([(field_values[k], p) for k, p in accepted.items()])
                        for key, ok in zip(list(accepted), verdicts):
                            if not ok:
                                field_values[key], field_citations[key] = extracted[0][key], extracted[1][key]
                                unconfirmed.append(key)
                        if not any(verdicts) and not any(field_values[k].rstrip(".") in _MISSING and not field_citations[k]
                                                         and extracted[0][k] != field_values[k] for k in _SUMMARY_FIELDS):
                            used_provider = "extractive-fallback"  # nothing from the model is shown
                    if unconfirmed:
                        warnings.append(f"Model text for {', '.join(unconfirmed)} {_UNCONFIRMED}.")
                    if rejected:
                        warnings.append(f"Model text for {', '.join(rejected)} {_UNSUPPORTED}.")
                    if omitted:
                        warnings.append(f"The model gave no usable value for {', '.join(omitted)}; extracted text is shown.")
                else:
                    warnings.append("The model's reply could not be read; this is the extractive summary.")
            except LLMProviderError:
                warnings.append("The language model request failed; this is the extractive summary.")
                logger.warning("LLM summary failed; using extractive summary for '%s'.", document_id)

        return StructuredSummary(
            document_id=doc.id,
            title=doc.title,
            authors=doc.authors,
            year=doc.year,
            research_problem=field_values["research_problem"],
            objective=field_values["objective"],
            method=field_values["method"],
            dataset=field_values["dataset"],
            key_findings=field_values["key_findings"],
            limitations=field_values["limitations"],
            citations=field_citations,
            provider=used_provider,
            warnings=warnings,
        )

    @staticmethod
    def _extractive_summary(
        doc: Document, chunks: Sequence[DocumentChunk]
    ) -> tuple[dict[str, str], dict[str, list[Citation]], dict[str, ev.FieldEvidence]]:
        values: dict[str, str] = {}
        citations: dict[str, list[Citation]] = {}
        selected: dict[str, ev.FieldEvidence] = {}
        for field_name in _SUMMARY_FIELDS:
            fe = ev.select_field_evidence(chunks, field_name)
            if fe is not None:
                pages = _format_page_label(fe.chunk.page_start, fe.chunk.page_end)
                values[field_name] = f"{fe.text} [{pages}]"
                citations[field_name] = [_citation_from_chunk(doc, fe.chunk, fe.text)]
                selected[field_name] = fe
            else:
                values[field_name] = "Not found in paper"
                citations[field_name] = []
        return values, citations, selected

    def _disagreement_warnings(self, hits: Sequence[SearchResult]) -> list[str]:
        """D9-09: flag when one paper used in the answer disputes another one that is also used."""
        ids = list(dict.fromkeys(h.document_id for h in hits))
        if len(ids) < 2:
            return []
        docs = [d for d in self._doc_repo.list_all() if d.id in ids]
        labels = _labels(self._doc_repo.list_all())
        signals = ev.detect_conflict_signals(
            [(d.id, d.title, d.authors) for d in docs], {d.id: self._chunking.get_chunks(d.id) for d in docs}
        )
        return [
            f"Possible disagreement (keyword check): '{labels[s.citing_document_id]}' refers to "
            f"'{labels[s.cited_document_id]}' with a contradiction cue: \"{s.sentence}\""
            for s in signals
        ]

    def compare_papers(
        self,
        document_ids: Sequence[str],
        *,
        focus: str | None = None,
    ) -> ComparisonResult:
        """Compare at least two READY papers across standard research dimensions with citations."""
        unique_ids = list(dict.fromkeys(document_ids))
        if len(unique_ids) < 2:
            raise InsufficientPapersError("Select at least two distinct papers for comparison.")

        docs = [self._require_ready_doc(doc_id) for doc_id in unique_ids]
        labels = _labels(self._doc_repo.list_all())
        paper_titles = {doc.id: labels.get(doc.id, doc.title or doc.filename) for doc in docs}
        chunks_by_doc: dict[str, list[DocumentChunk]] = {}
        for doc in docs:
            chunks = self._chunking.get_chunks(doc.id)
            if not chunks:
                chunks = self._chunking.chunk_document(doc.id).chunks
            chunks_by_doc[doc.id] = chunks

        focus_tokens = _TOKEN_RE.findall(focus.lower()) if focus else []
        focus_tokens = [t for t in focus_tokens if t not in ev.STOPWORDS and len(t) > 2]
        rows: list[PaperComparisonRow] = []
        passages_by_doc: dict[str, list[str]] = {d.id: [] for d in docs}
        for dimension, field_key in ev.DIMENSION_FIELD.items():
            values_by_paper: dict[str, str] = {}
            citations_by_paper: dict[str, list[Citation]] = {}
            for doc in docs:
                fe = ev.select_field_evidence(chunks_by_doc[doc.id], field_key, focus_tokens=focus_tokens)
                if fe is not None:
                    pages = _format_page_label(fe.chunk.page_start, fe.chunk.page_end)
                    values_by_paper[doc.id] = f"{fe.text} [{pages}]"
                    citations_by_paper[doc.id] = [_citation_from_chunk(doc, fe.chunk, fe.text)]
                    passages_by_doc[doc.id].append(f"[{pages}] {fe.chunk.text}")
                else:
                    values_by_paper[doc.id] = "Not specified"
                    citations_by_paper[doc.id] = []
            rows.append(
                PaperComparisonRow(
                    dimension=dimension,
                    values_by_paper=values_by_paper,
                    citations_by_paper=citations_by_paper,
                )
            )

        synthesis = (
            f"Compared {len(docs)} papers ({', '.join(paper_titles.values())}) across "
            f"{len(rows)} research dimensions.\n"
        ) + ev.describe_overlap({
            paper_titles[d.id]: {
                r.dimension: "" if r.values_by_paper[d.id] == "Not specified" else r.values_by_paper[d.id] for r in rows
            }
            for d in docs
        })

        # --- F5: disagreement analysis. The extractive path never asserts that papers agree. ---
        signals = ev.detect_conflict_signals(
            [(d.id, d.title, d.authors) for d in docs], chunks_by_doc
        )
        by_id = {d.id: d for d in docs}
        conflicts: list[ConflictItem] = []
        for sig in signals:
            description = (
                f"'{paper_titles[sig.citing_document_id]}' refers to '{paper_titles[sig.cited_document_id]}' "
                f"in a passage with a contradiction cue: \"{sig.sentence}\""
            )
            citations = [_citation_from_chunk(by_id[sig.citing_document_id], sig.chunk)]
            # D9-09: show the other paper's side too.
            other = ev.select_field_evidence(chunks_by_doc[sig.cited_document_id], "key_findings")
            if other is not None:
                pages = _format_page_label(other.chunk.page_start, other.chunk.page_end)
                description += f" Main finding extracted from the cited paper, for comparison: \"{other.text}\" [{pages}]"
                citations.append(_citation_from_chunk(by_id[sig.cited_document_id], other.chunk, other.text))
            conflicts.append(ConflictItem(
                kind="cross_reference_cue",
                paper_ids=[sig.citing_document_id, sig.cited_document_id],
                description=description,
                citations=citations,
            ))
        if conflicts:
            status = "possible_conflicts"
            disagreements = (
                "Possible conflicts detected by a keyword heuristic (verify in the cited passages): "
                + " | ".join(c.description for c in conflicts)
            )
        else:
            status = "not_assessed"
            disagreements = (
                "Disagreement analysis was not performed: no language model is configured, and no explicit "
                "cross-reference contradiction was found by the heuristic. This does NOT mean the papers agree; "
                "compare the cited passages for each dimension."
            )
        used_provider = "extractive-fallback"
        warnings: list[str] = []
        if focus_tokens and isinstance(self._llm, GroundedExtractiveFallbackProvider):
            warnings.append(
                "Without a language model the comparison focus only breaks ties between equally suitable passages."
            )

        if not isinstance(self._llm, GroundedExtractiveFallbackProvider):
            prompt_parts = [f"Compare papers: {json.dumps(paper_titles)}"]
            if focus:
                prompt_parts.append(f"Focus: {focus}")
            llm_passages: dict[str, str] = {}
            sources: dict[str, list[DocumentChunk]] = {}
            for doc in docs:
                extra = [
                    f"[{_format_page_label(c.page_start, c.page_end)}] {c.text}"
                    for c in ([c for c in chunks_by_doc[doc.id] if c.kind != "references"][:2])
                ]
                more = [
                    f"[{_format_page_label(c.page_start, c.page_end)}] {c.text}"
                    for field_key in ev.DIMENSION_FIELD.values()
                    for c in ev.top_field_chunks(chunks_by_doc[doc.id], field_key, focus_tokens=focus_tokens)
                ]
                texts = list(dict.fromkeys(passages_by_doc[doc.id] + extra + more))[:_MODEL_PASSAGES]
                llm_passages[doc.id] = "\n".join(texts)
                sources[doc.id] = [
                    c for c in chunks_by_doc[doc.id]
                    if f"[{_format_page_label(c.page_start, c.page_end)}] {c.text}" in texts
                ]
                prompt_parts.append(f"\nPaper {doc.id} ({paper_titles[doc.id]}):\n" + "\n".join(f"- {delimit(t)}" for t in texts))
            try:
                raw = self._llm.generate(COMPARISON_SYSTEM_PROMPT, "\n".join(prompt_parts))
                parsed = _extract_json_object(raw)
                if parsed:
                    accepted_cells: list[tuple] = []  # (row, doc_id, old value, old citations, passages)
                    model_synthesis: list[str] = []
                    parsed_rows = parsed.get("rows")
                    if isinstance(parsed_rows, list):
                        row_by_dim = {r.dimension.lower(): r for r in rows}
                        for entry in parsed_rows:
                            if not isinstance(entry, dict):
                                continue
                            dim_name = str(entry.get("dimension", "")).strip().lower()
                            target_row = row_by_dim.get(dim_name)
                            vals = entry.get("values")
                            if target_row is None or not isinstance(vals, dict):
                                continue
                            for doc_id in unique_ids:
                                val = vals.get(doc_id)
                                if not isinstance(val, str) or not val.strip():
                                    continue
                                if val.strip().rstrip(".") in _MISSING:
                                    target_row.values_by_paper[doc_id] = "Not specified"
                                    target_row.citations_by_paper[doc_id] = []
                                    continue
                                doc = next(d for d in docs if d.id == doc_id)
                                used = supporting_passages(val, [_passage(doc, c) for c in sources[doc_id]])
                                if used is None:
                                    warnings.append(f"Model text for {target_row.dimension} ({paper_titles[doc_id]}) {_UNSUPPORTED}.")
                                    continue
                                accepted_cells.append((
                                    target_row, doc_id, target_row.values_by_paper[doc_id],
                                    target_row.citations_by_paper[doc_id], [sources[doc_id][i].text for i in used],
                                ))
                                target_row.values_by_paper[doc_id] = val.strip()
                                target_row.citations_by_paper[doc_id] = [
                                    _citation_from_chunk(doc, sources[doc_id][i], val) for i in used
                                ]
                    if isinstance(parsed.get("synthesis"), str) and parsed["synthesis"].strip():
                        everything = [_passage(d, c) for d in docs for c in sources[d.id]]
                        cited = supporting_passages(parsed["synthesis"].strip(), everything)
                        if cited is None:
                            warnings.append(f"The model's synthesis {_UNSUPPORTED}.")
                        else:
                            model_synthesis = [everything[i].text for i in cited]
                            template, synthesis = synthesis, parsed["synthesis"].strip()
                    if self._verifier is not None:
                        claims = [(row.values_by_paper[d], p) for row, d, _, _, p in accepted_cells]
                        if model_synthesis:
                            claims.append((synthesis, model_synthesis))
                        verdicts = self._verifier.verify(claims)
                        for (row, d, old, old_cites, _), ok in zip(accepted_cells, verdicts):
                            if not ok:
                                row.values_by_paper[d], row.citations_by_paper[d] = old, old_cites
                                warnings.append(f"Model text for {row.dimension} ({paper_titles[d]}) {_UNCONFIRMED}.")
                        if model_synthesis and not verdicts[-1]:
                            synthesis, model_synthesis = template, []
                            warnings.append(f"The model's synthesis {_UNCONFIRMED}.")
                    used_provider = self._llm.name
                    if "conflicts" not in parsed and parsed.get("disagreements"):
                        text = str(parsed["disagreements"]).strip()
                        everything = [_passage(d, c) for d in docs for c in sources[d.id]]
                        if supporting_passages(text, everything) is None:
                            text = "Unverified model statement, not supported by the cited passages: " + text
                            warnings.append("The model's disagreement text could not be verified.")
                        disagreements = text
                        status = "llm_reported_unverified"
                    if "conflicts" in parsed:
                        validated = ev.validate_conflicts(parsed.get("conflicts"), llm_passages)
                        if validated.kept and self._verifier is not None:  # D9-11: do the quotes conflict?
                            verdicts = self._verifier.verify([
                                (f"These two statements contradict each other. A: {i['evidence_a']} B: {i['evidence_b']}",
                                 [i["evidence_a"], i["evidence_b"]])
                                for i in validated.kept
                            ])
                            dropped = verdicts.count(False)
                            validated.kept = [i for i, ok in zip(validated.kept, verdicts) if ok]
                            validated.dropped += dropped
                            if dropped:
                                warnings.append(f"{dropped} conflict(s) reported by the model could not be verified.")
                        if validated.kept:
                            for item in validated.kept:
                                conflicts.append(
                                    ConflictItem(
                                        kind="llm_validated",
                                        paper_ids=[item["paper_a"], item["paper_b"]],
                                        description=f"Reported by the model; quotes found in the papers. A: \"{item['evidence_a']}\" / B: \"{item['evidence_b']}\"",
                                        citations=_quote_citations(item, docs, sources),  # D9-11
                                    )
                                )
                            status = "llm_conflicts_found"
                            disagreements = (
                                "Conflicts reported by the model. The quotes were found in the papers; "
                                "whether they really conflict was not verified."
                            )
                        elif status == "not_assessed" and isinstance(parsed.get("conflicts"), list) and not parsed["conflicts"] and validated.dropped == 0:
                            status = "llm_none_found"
                            disagreements = (
                                "The language model found no conflicting findings in the excerpts it examined "
                                "(limited to the retrieved passages; absence of conflict is not guaranteed)."
                            )
                    if model_synthesis and conflicts and _AGREEMENT_RE.search(synthesis):  # D11-04
                        synthesis = template
                        warnings.append("The model's synthesis said the papers agree although a conflict was found; it was removed.")
            except LLMProviderError:
                logger.warning("LLM comparison failed; using extractive comparison table.")
                warnings.append("The language model request failed; this is the extractive comparison.")

        return ComparisonResult(
            paper_ids=unique_ids,
            paper_titles=paper_titles,
            rows=rows,
            synthesis=synthesis,
            disagreements=disagreements,
            provider=used_provider,
            disagreement_status=status,
            conflicts=conflicts,
            warnings=warnings,
        )
