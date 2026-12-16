"""End-to-end integration tests for the FastAPI backend and UI module."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from research_assistant.api import build_container, create_app
from research_assistant.core.config import Settings
from research_assistant.rag import GroundedExtractiveFallbackProvider
from research_assistant.search import HashEmbeddingProvider
from tests.conftest import build_pdf_bytes


def _make_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        app_name="Test Assistant",
        app_env="test",
        log_level="INFO",
        data_dir=tmp_path,
        db_path=tmp_path / "app.db",
        pdf_storage_dir=tmp_path / "pdfs",
        max_pdf_size_mb=10,
        chunk_size=400,
        chunk_overlap=50,
        chroma_persist_dir=tmp_path / "chroma",
        embedding_provider="hash",
        llm_provider="extractive",
    )
    container = build_container(
        settings,
        embedding_provider=HashEmbeddingProvider(dimensions=512),
        llm_provider=GroundedExtractiveFallbackProvider(),
    )
    return TestClient(create_app(container))


def test_health_endpoint(tmp_path: Path) -> None:
    """Verify /health returns service metadata."""
    client = _make_client(tmp_path)
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["embedding_provider"] == "hash-512"
    assert body["llm_provider"] == "extractive-fallback"


def test_full_end_to_end_api_workflow(tmp_path: Path) -> None:
    """Verify upload -> chunks -> search -> Q&A -> summary -> compare -> delete via HTTP API."""
    client = _make_client(tmp_path)

    pdf_1 = build_pdf_bytes(
        pages=[
            "1. Introduction\nWe propose SparseAttn, a sparse attention method for long documents.",
            "2. Experiments\nEvaluated on the LongBench dataset achieving 88.5 F1 accuracy.",
        ],
        title="SparseAttn Paper",
        author="Alice Researcher",
        heading="1. Introduction",
    )
    pdf_2 = build_pdf_bytes(
        pages=[
            "1. Overview\nWe study DenseRetriever using bi-encoder embeddings on NaturalQuestions.",
            "2. Results\nAchieved 81.0 F1 accuracy with latency limitation on CPU.",
        ],
        title="DenseRetriever Paper",
        author="Bob Scientist",
        heading="1. Overview",
    )

    upload_res = client.post(
        "/documents/upload",
        files=[
            ("files", ("sparse.pdf", pdf_1, "application/pdf")),
            ("files", ("dense.pdf", pdf_2, "application/pdf")),
            ("files", ("bad.txt", b"not a pdf", "text/plain")),
        ],
    )
    assert upload_res.status_code == 200
    upload_data = upload_res.json()
    assert upload_data["succeeded_count"] == 2
    assert upload_data["failed_count"] == 1

    doc1_id = upload_data["results"][0]["document"]["id"]
    doc2_id = upload_data["results"][1]["document"]["id"]

    # Library, pages, chunks
    assert len(client.get("/documents").json()) == 2
    assert client.get(f"/documents/{doc1_id}").status_code == 200
    assert len(client.get(f"/documents/{doc1_id}/pages").json()) == 2
    assert len(client.get(f"/documents/{doc1_id}/chunks").json()) >= 1

    # Semantic search
    search_res = client.post("/search", json={"query": "SparseAttn LongBench", "top_k": 3})
    assert search_res.status_code == 200
    assert len(search_res.json()["results"]) >= 1
    assert search_res.json()["results"][0]["document_id"] == doc1_id

    # Grounded RAG Q&A
    qa_res = client.post("/qa", json={"question": "What LongBench dataset evaluated SparseAttn?"})
    assert qa_res.status_code == 200
    qa_data = qa_res.json()
    assert qa_data["has_sufficient_evidence"] is True
    assert len(qa_data["citations"]) >= 1

    # Unanswerable Q&A
    unans_res = client.post("/qa", json={"question": "What is the recipe for chocolate cake?"})
    assert unans_res.status_code == 200
    assert unans_res.json()["has_sufficient_evidence"] is False

    # Structured Summary
    sum_res = client.post(f"/summaries/{doc1_id}")
    assert sum_res.status_code == 200
    sum_data = sum_res.json()
    assert sum_data["title"] == "SparseAttn Paper"
    assert sum_data["limitations"] == "Not found in paper"

    # Multi-paper comparison
    cmp_res = client.post("/compare", json={"document_ids": [doc1_id, doc2_id]})
    assert cmp_res.status_code == 200
    cmp_data = cmp_res.json()
    assert len(cmp_data["rows"]) == 6
    assert set(cmp_data["paper_ids"]) == {doc1_id, doc2_id}

    # Delete removes DB + vectors
    del_res = client.delete(f"/documents/{doc1_id}")
    assert del_res.status_code == 200
    assert client.get(f"/documents/{doc1_id}").status_code == 404


def test_api_error_status_codes_and_ui_import(tmp_path: Path) -> None:
    """Verify 404/400 status codes and clean Streamlit UI module import."""
    client = _make_client(tmp_path)
    assert client.get("/documents/missing-id").status_code == 404
    assert client.post("/summaries/missing-id").status_code == 404
    assert client.post("/compare", json={"document_ids": ["only-one"]}).status_code == 422

    import research_assistant.ui.app as ui_app

    assert callable(ui_app.main)
