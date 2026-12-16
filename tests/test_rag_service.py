"""Unit and integration tests for RAG Q&A."""

from __future__ import annotations

from pathlib import Path

from research_assistant.chunking import ChunkRepository, ChunkingService
from research_assistant.database import DatabaseManager
from research_assistant.documents import DocumentRepository, DocumentService
from research_assistant.rag import (
    GroundedExtractiveFallbackProvider,
    LLMProviderError,
    RAGService,
    create_llm_provider,
)
from research_assistant.search import ChromaVectorStore, HashEmbeddingProvider, SearchService
from tests.conftest import build_pdf_bytes


class _FakeLLM:
    def __init__(self, response: str | None = None, *, fail: bool = False) -> None:
        self._response = response or ""
        self._fail = fail

    @property
    def name(self) -> str:
        return "fake-llm"

    def generate(self, system_prompt: str, user_prompt: str) -> str:
        if self._fail:
            raise LLMProviderError("Simulated API error")
        return self._response


def _setup(tmp_path: Path, llm=None):
    db = DatabaseManager(tmp_path / "app.db")
    db.initialize()
    doc_repo = DocumentRepository(db)
    doc_service = DocumentService(doc_repo, tmp_path / "pdfs", 10 * 1024 * 1024)
    chunk_repo = ChunkRepository(db)
    chunk_service = ChunkingService(doc_repo, chunk_repo, chunk_size=500, chunk_overlap=50)
    embeddings = HashEmbeddingProvider(dimensions=256)
    vector_store = ChromaVectorStore(tmp_path / "chroma")
    search_service = SearchService(doc_repo, chunk_service, embeddings, vector_store)
    rag_service = RAGService(
        doc_repo,
        chunk_service,
        search_service,
        llm or GroundedExtractiveFallbackProvider(),
    )
    return doc_service, search_service, rag_service


def test_create_llm_provider_auto_without_key_uses_extractive() -> None:
    """Verify auto LLM provider falls back to extractive when no API key is set."""
    provider = create_llm_provider("auto", api_key=None)
    assert provider.name == "extractive-fallback"


def test_rag_qa_grounded_and_unanswerable(tmp_path: Path) -> None:
    """Verify Q&A cites retrieved pages and refuses unanswerable questions."""
    doc_service, search_service, rag_service = _setup(tmp_path)
    pdf = build_pdf_bytes(
        pages=[
            "1. Method\nOur retrieval method uses dense bi-encoder embeddings on SQuAD.",
            "2. Results\nThe model achieved 91.2 F1 accuracy on the validation split.",
        ],
        title="Dense Retrieval Paper",
        heading="1. Method",
    )
    doc = doc_service.upload_pdf("dense.pdf", pdf).document
    search_service.index_document(doc.id)

    ans = rag_service.answer_question("What F1 accuracy did the model achieve on SQuAD?")
    assert ans.has_sufficient_evidence is True
    assert len(ans.citations) >= 1
    assert ans.citations[0].document_id == doc.id
    assert ans.citations[0].page_start >= 1

    missing = rag_service.answer_question("What is the boiling point of liquid helium?")
    assert missing.has_sufficient_evidence is False
    assert missing.citations == []
    assert "Insufficient evidence" in missing.answer


def test_rag_qa_llm_and_graceful_fallback(tmp_path: Path) -> None:
    """Verify LLM provider answer is returned and falls back cleanly on LLM failure."""
    doc_service, search_service, rag_ok = _setup(
        tmp_path / "ok",
        llm=_FakeLLM("The model achieved 91.2 F1 [Dense Retrieval Paper, p. 1]."),
    )
    pdf = build_pdf_bytes(pages=["Results: 91.2 F1 accuracy."], title="Dense Retrieval Paper")
    doc = doc_service.upload_pdf("dense.pdf", pdf).document
    search_service.index_document(doc.id)

    res = rag_ok.answer_question("What F1 accuracy?")
    assert res.used_fallback_mode is False
    assert "91.2 F1" in res.answer

    doc_service_f, search_f, rag_fail = _setup(tmp_path / "fail", llm=_FakeLLM(fail=True))
    doc2 = doc_service_f.upload_pdf("dense.pdf", pdf).document
    search_f.index_document(doc2.id)

    res_fallback = rag_fail.answer_question("What F1 accuracy?")
    assert res_fallback.used_fallback_mode is True
    assert res_fallback.has_sufficient_evidence is True
    assert len(res_fallback.citations) >= 1
