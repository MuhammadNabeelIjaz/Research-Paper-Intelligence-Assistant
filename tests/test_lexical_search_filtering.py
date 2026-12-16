"""Stage 14 Batch 14: hash-only lexical requirement for search and Q&A hits (D8-03, D7-03, D9-03)."""

from __future__ import annotations

from research_assistant.search.models import SearchResult
from research_assistant.search.service import sharing_words
from tests.test_semantic_search import _setup, build_pdf_bytes


def _hit(text: str) -> SearchResult:
    return SearchResult(chunk_id=text, document_id="d", chunk_index=0, filename="f.pdf", title=None, year=None,
                        page_start=1, page_end=1, section=None, text=text, score=0.1)


def _indexed(tmp_path):
    _, doc_service, _, _, search_service = _setup(tmp_path)
    pdf = build_pdf_bytes(
        pages=["1. Introduction\nWarm-up schedules change forecasting error in several studies. Table 1: 0.412."],
        title="Warm-up Study", author="A. Author", heading="1. Introduction",
    )
    search_service.index_document(doc_service.upload_pdf("w.pdf", pdf).document.id)
    return search_service


def test_query_sharing_no_word_returns_nothing(tmp_path):
    search = _indexed(tmp_path)
    for query in ("zzqx vbnm qwpl", "0000 1111 2222", "the of and to", "!!! ???"):
        assert search.search(query) == [], query
    assert len(search.search("warm-up error")) == 1
    assert len(search.search("0.412")) == 1


def test_singular_and_plural_forms_count_as_shared():
    for query, text in (("sequence", "DNA sequences"), ("sequences", "a sequence"), ("study", "three studies"),
                        ("case", "two cases"), ("rates", "learning rate")):
        assert sharing_words(query, [_hit(text)]), (query, text)


def test_real_providers_are_not_filtered(tmp_path):
    search = _indexed(tmp_path)

    class Renamed:
        name = "local:test"

        def __init__(self, inner):
            self.embed_query = inner.embed_query

    search._embeddings = Renamed(search._embeddings)
    assert len(search.search("zzqx vbnm qwpl")) == 1


def test_qa_refuses_number_only_question(tmp_path):
    from research_assistant.rag.llm import GroundedExtractiveFallbackProvider
    from research_assistant.rag.service import RAGService

    search = _indexed(tmp_path)
    rag = RAGService(search._doc_repo, search._chunking, search, GroundedExtractiveFallbackProvider())
    answer = rag.answer_question("0000 1111 2222", min_score=-1.0)
    assert not answer.has_sufficient_evidence and not answer.citations
