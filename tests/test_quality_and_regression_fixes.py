"""Regression tests for Stage 15.1 fixes (S15-1, D9-03, D9-06, LLM_PROVIDER default)."""

from __future__ import annotations

import tomllib
from pathlib import Path

from research_assistant.chunking.models import DocumentChunk
from research_assistant.chunking.repository import ChunkRepository
from research_assistant.chunking.service import ChunkingService
from research_assistant.core.config import get_settings
from research_assistant.database import DatabaseManager
from research_assistant.documents import DocumentRepository, DocumentService
from research_assistant.rag import GroundedExtractiveFallbackProvider, RAGService
from research_assistant.rag.evidence import select_field_evidence
from research_assistant.search import ChromaVectorStore, HashEmbeddingProvider, SearchService
from tests.conftest import build_pdf_bytes

ROOT_DIR = Path(__file__).resolve().parent.parent


def test_s15_1_streamlit_upload_limit_matches_backend_config() -> None:
    """Verify .streamlit/config.toml maxUploadSize matches Settings.max_pdf_size_mb (50 MB)."""
    toml_data = tomllib.loads((ROOT_DIR / ".streamlit" / "config.toml").read_text(encoding="utf-8"))
    settings = get_settings(env_file=ROOT_DIR / ".env.missing")

    assert toml_data["server"]["maxUploadSize"] == settings.max_pdf_size_mb == 50
    ui_source = (ROOT_DIR / "src" / "research_assistant" / "ui" / "app.py").read_text(encoding="utf-8")
    assert "50 MB" in ui_source


def test_env_example_defaults_llm_provider_to_extractive(clean_env: None) -> None:
    """Verify .env.example sets LLM_PROVIDER=extractive as the safe default."""
    settings = get_settings(env_file=ROOT_DIR / ".env.example")
    assert settings.llm_provider == "extractive"


def test_d9_03_library_refuses_split_terms_across_unrelated_papers(tmp_path: Path) -> None:
    """Verify library-wide Q&A refuses single-fact questions whose terms only co-occur across unrelated papers."""
    db = DatabaseManager(tmp_path / "app.db")
    db.initialize()
    doc_repo = DocumentRepository(db)
    doc_service = DocumentService(doc_repo, tmp_path / "pdfs", 10 * 1024 * 1024)
    chunk_repo = ChunkRepository(db)
    chunk_service = ChunkingService(doc_repo, chunk_repo, chunk_size=500, chunk_overlap=50)
    search_service = SearchService(
        doc_repo,
        chunk_service,
        HashEmbeddingProvider(dimensions=512),
        ChromaVectorStore(tmp_path / "chroma"),
    )
    rag_service = RAGService(doc_repo, chunk_service, search_service, GroundedExtractiveFallbackProvider())

    d1 = doc_service.upload_pdf(
        "kelpwise.pdf",
        build_pdf_bytes(pages=["Kelpwise forecasting achieves RMSE 0.14 on tidal data."], title="Kelpwise Study"),
    ).document
    d2 = doc_service.upload_pdf(
        "hardware.pdf",
        build_pdf_bytes(pages=["Transformer training used 8 NVIDIA P100 GPU accelerators."], title="Hardware Study"),
    ).document
    search_service.index_document(d1.id)
    search_service.index_document(d2.id)

    # Single-fact question combining "Kelpwise" (d1) and "GPU" (d2) must be refused at library scope.
    refused = rag_service.answer_question("What GPU model was used to train Kelpwise?")
    assert refused.has_sufficient_evidence is False
    assert refused.citations == []

    # Normal single-paper question still succeeds at library scope.
    answered = rag_service.answer_question("What RMSE did Kelpwise forecasting achieve?")
    assert answered.has_sufficient_evidence is True
    assert answered.citations[0].document_id == d1.id


def test_d9_06_field_selection_avoids_future_work_filler_and_prior_work() -> None:
    """Verify D9-06 improvements for limitations, method, and quantitative metrics/findings."""
    chunks = [
        DocumentChunk(
            document_id="d1",
            chunk_index=0,
            text=(
                "We plan to investigate this approach further in future work. "
                "A single convolutional layer with kernel width k < n does not connect all pairs."
            ),
            char_count=140,
            page_start=7,
            page_end=7,
            section="Why Self-Attention",
        ),
        DocumentChunk(
            document_id="d1",
            chunk_index=1,
            text=(
                "Our method shares some similarities with retrieve-and-edit style approaches. "
                "We propose a dual-encoder architecture with cross-attention layers."
            ),
            char_count=142,
            page_start=3,
            page_end=3,
            section="Model Architecture",
        ),
        DocumentChunk(
            document_id="d1",
            chunk_index=2,
            text=(
                "Deployed forecasters degrade as the underlying series changes. "
                "Our model achieves 28.4 BLEU and reduces RMSE to 0.14 on the test split."
            ),
            char_count=138,
            page_start=5,
            page_end=5,
            section="Results",
        ),
    ]

    assert select_field_evidence(chunks, "limitations") is None

    method_ev = select_field_evidence(chunks, "method")
    assert method_ev is not None
    assert "dual-encoder architecture" in method_ev.text
    assert "similarities with" not in method_ev.text

    findings_ev = select_field_evidence(chunks, "key_findings")
    assert findings_ev is not None
    assert "28.4 BLEU" in findings_ev.text


def test_corrupt_upload_releases_file_handle_and_cleans_pdfs_dir(tmp_path: Path) -> None:
    """Verify failed PDF extraction does not lock the temp file on Windows during quarantine cleanup."""
    from research_assistant.documents.quarantine import Quarantine

    db = DatabaseManager(tmp_path / "app.db")
    db.initialize()
    quarantine = Quarantine(tmp_path / "quarantine", max_bytes=10 * 1024 * 1024, max_files=10)
    doc_service = DocumentService(
        DocumentRepository(db),
        tmp_path / "pdfs",
        max_pdf_size_bytes=1024 * 1024,
        quarantine=quarantine,
    )

    batch = doc_service.upload_pdfs([("corrupt.pdf", b"%PDF-1.7\ncorrupted-bytes")])
    assert batch.failed_count == 1
    assert list((tmp_path / "pdfs").glob("*")) == []
    assert len(quarantine.list()) == 1
