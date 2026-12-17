"""Stage 6 regression tests for defects F1-F9 (keyless: hash embeddings, extractive/fake LLMs).

Layouts in the metadata tests are deliberately different from the Stage 3 calibration PDFs.
No test here exercises a real LLM or the MiniLM/ONNX model.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from research_assistant.api import build_container, create_app
from research_assistant.chunking.exceptions import DocumentNotReadyError
from research_assistant.core.config import Settings
from research_assistant.database import DatabaseManager
from research_assistant.database.migrations import LATEST_VERSION, get_schema_version
from research_assistant.documents import metadata as md
from research_assistant.documents.exceptions import DocumentNotFoundError
from research_assistant.rag import GroundedExtractiveFallbackProvider
from research_assistant.search import HashEmbeddingProvider
from research_assistant.search.exceptions import DocumentNotIndexedError
from tests.conftest import build_pdf_bytes
from tests.test_rag_service import _setup

LONG_A = "\n".join(f"alpha{i} beta{i} gamma{i} delta{i}." for i in range(40))  # one line per sentence (PDF text is not wrapped)


# ----------------------------------------------------------------------------- step 0: migrations
def test_migration_upgrades_legacy_database_and_is_idempotent(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy.db"
    from research_assistant.database.connection import SCHEMA_SQL

    conn = sqlite3.connect(db_path)
    conn.executescript(SCHEMA_SQL)  # version-1 schema, as shipped before Stage 6
    conn.execute(
        "INSERT INTO documents (id, filename, file_path, sha256, file_size_bytes, status, created_at, updated_at)"
        " VALUES ('d1','a.pdf','/x','h',1,'ready','t','t')"
    )
    conn.commit()
    conn.close()

    db = DatabaseManager(db_path)
    db.initialize()
    db.initialize()  # second run must be a no-op
    with db.transaction() as c:
        cols = {r[1] for r in c.execute("PRAGMA table_info(documents)")}
        chunk_cols = {r[1] for r in c.execute("PRAGMA table_info(document_chunks)")}
        assert get_schema_version(c) == LATEST_VERSION
        row = c.execute("SELECT id, index_state FROM documents").fetchone()
    assert {"quality_warnings", "index_state", "content_fingerprint", "year_source"} <= cols
    assert "kind" in chunk_cols
    assert row["id"] == "d1" and row["index_state"] == "unknown"  # legacy rows preserved, state not invented


# ----------------------------------------------------------------------------- F1: quality warnings
def test_partial_pdf_is_accepted_with_quality_warning(tmp_path: Path) -> None:
    doc_service, _, _ = _setup(tmp_path)
    pdf = build_pdf_bytes(pages=["Real text on the first page of this paper.", "", ""], title="Partial")
    doc = doc_service.upload_pdf("partial.pdf", pdf).document
    assert doc.status.value == "ready"
    assert doc.pages_with_text == 1
    assert any("2 of 3 pages have no extractable text" in w for w in doc.quality_warnings)


def test_complete_pdf_has_no_quality_warning(tmp_path: Path) -> None:
    doc_service, _, _ = _setup(tmp_path)
    doc = doc_service.upload_pdf("ok.pdf", build_pdf_bytes(pages=["page one text", "page two text"], title="Ok")).document
    assert doc.quality_warnings == []


# ----------------------------------------------------------------------------- F3 / F4 metadata
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("A Title\nJane Roe\nProceedings of the 36th ICML, Long Beach 2019\nAbstract\nwe study", (2019, "first_page:venue")),
        ("A Title\nJane Roe\n(c) 2018 IEEE\nAbstract\nwe study", (2018, "first_page:copyright")),
        ("A Title\nJane Roe, March 2021\nAbstract\nwe study", (2021, "first_page:front_matter")),
        ("A Title\nJane Roe\nAbstract\nwe study\narXiv:1810.04805v2 [cs.CL] 24 May 2019", (2018, "first_page:arxiv_id")),
    ],
)
def test_year_extraction_rules_and_provenance(text: str, expected: tuple[int, str]) -> None:
    assert md.extract_year(text) == expected


def test_year_ignores_years_after_abstract_and_numbers_that_are_not_years() -> None:
    text = "A Title\nJane Roe\nAbstract\nWe beat the 2015 baseline of 2016 samples and 1995.5 points."
    assert md.extract_year(text) == (None, None)


def test_year_is_never_taken_from_pdf_creation_date(tmp_path: Path) -> None:
    doc_service, _, _ = _setup(tmp_path)
    pdf = build_pdf_bytes(pages=["Nothing dated here at all in this text."], title="T", creation_date="D:20100101000000")
    doc = doc_service.upload_pdf("d.pdf", pdf).document
    assert doc.year is None and doc.year_source is None


def test_author_extraction_marked_names_and_affiliations_removed() -> None:
    text = (
        "Deep Things\nJohn A. Smith†, Maria García-López‡ and Wei Chen†\n"
        "University of Nowhere; Acme Research Labs\nj@x.org\nAbstract\nbody"
    )
    assert md.extract_authors(text, "Deep Things") == "John A. Smith; Maria García-López; Wei Chen"


def test_author_extraction_returns_none_when_no_confident_names() -> None:
    assert md.extract_authors("something\nacme research lab\nAbstract\nbody", None) is None


def test_title_above_byline_fallback() -> None:
    text = "Page 1\nNotes on Sparse Lookup for Station Logs\nPrepared by Ada Lovelace. Draft, May 2020.\n1. Intro\nx"
    assert md.title_above_byline(text) == "Notes on Sparse Lookup for Station Logs"


def test_refresh_metadata_updates_without_touching_chunks(tmp_path: Path) -> None:
    doc_service, search_service, _ = _setup(tmp_path)
    doc = doc_service.upload_pdf("m.pdf", build_pdf_bytes(pages=["Body text about trees " * 10], title="Trees")).document
    search_service.index_document(doc.id)
    refreshed = doc_service.refresh_metadata(doc.id)
    assert refreshed.title == "Trees" and refreshed.title_source == "pdf_metadata"
    assert search_service.refresh_vector_metadata(doc.id) > 0


# ----------------------------------------------------------------------------- F6 duplicates
def test_exact_content_duplicate_with_different_bytes_is_blocked(tmp_path: Path) -> None:
    doc_service, _, _ = _setup(tmp_path)
    first = doc_service.upload_pdf("a.pdf", build_pdf_bytes(pages=[LONG_A], title="Original")).document
    second = doc_service.upload_pdf("b.pdf", build_pdf_bytes(pages=[LONG_A], title="Renamed copy"))
    assert second.is_duplicate and second.duplicate_kind == "content"
    assert second.document.id == first.id
    assert len(doc_service.list_documents()) == 1
    assert len(list((tmp_path / "pdfs").glob("*.pdf"))) == 1  # discarded file removed


def test_near_duplicate_is_flagged_not_blocked_and_hits_are_collapsed(tmp_path: Path) -> None:
    doc_service, search_service, _ = _setup(tmp_path)
    base = doc_service.upload_pdf("a.pdf", build_pdf_bytes(pages=[LONG_A], title="A")).document
    near = doc_service.upload_pdf("b.pdf", build_pdf_bytes(pages=[LONG_A + "\nepsilon zeta eta theta iota kappa."], title="B"))
    assert not near.is_duplicate
    assert near.possible_duplicate_of == base.id
    assert doc_service.get_document(near.document.id).duplicate_similarity >= 0.8
    unrelated = doc_service.upload_pdf("c.pdf", build_pdf_bytes(pages=["\n".join(f"omega{i} psi{i} chi{i}." for i in range(40))], title="C"))
    assert unrelated.possible_duplicate_of is None
    for d in doc_service.list_documents():
        search_service.index_document(d.id)
    hits = search_service.search("alpha3 beta3 gamma3 delta3", top_k=3)
    texts = [" ".join(h.text.split()) for h in hits]
    assert len(texts) == len(set(texts))  # no identical passage repeated
    assert any(h.also_in_documents for h in hits)


def test_legacy_documents_are_fingerprint_backfilled(tmp_path: Path) -> None:
    doc_service, _, _ = _setup(tmp_path)
    first = doc_service.upload_pdf("a.pdf", build_pdf_bytes(pages=[LONG_A], title="Old")).document
    doc_service._repo.set_fingerprint(first.id, content_fingerprint=None, shingle_sketch=None, possible_duplicate_of=None, duplicate_similarity=None)
    again = doc_service.upload_pdf("b.pdf", build_pdf_bytes(pages=[LONG_A], title="New"))
    assert again.is_duplicate and again.duplicate_kind == "content"


# ----------------------------------------------------------------------------- F8 index state
class _BrokenEmbedder(HashEmbeddingProvider):
    def embed_documents(self, texts):  # type: ignore[override]
        from research_assistant.search.exceptions import EmbeddingError

        raise EmbeddingError("simulated embedding failure (not the real ONNX download path)")


def test_index_failure_is_recorded_and_scoped_requests_get_409_semantics(tmp_path: Path) -> None:
    doc_service, search_service, rag_service = _setup(tmp_path)
    doc = doc_service.upload_pdf("a.pdf", build_pdf_bytes(pages=["Some content about kelp growth " * 5], title="A")).document
    assert doc_service.get_document(doc.id).index_state == "not_indexed"
    good_embedder = search_service._embeddings
    search_service._embeddings = _BrokenEmbedder(dimensions=64)
    with pytest.raises(Exception):
        search_service.index_document(doc.id)
    stored = doc_service.get_document(doc.id)
    assert stored.index_state == "index_failed" and "simulated embedding failure" in (stored.index_error or "")
    with pytest.raises(DocumentNotIndexedError):
        search_service.search("kelp", document_ids=[doc.id])
    with pytest.raises(DocumentNotIndexedError):
        rag_service.answer_question("kelp growth?", document_ids=[doc.id])
    outcome = search_service.search_with_diagnostics("kelp")  # library-wide: skipped + warned, not silent
    assert outcome.results == [] and outcome.unindexed_document_ids == [doc.id]
    assert "not indexed" in outcome.warnings[0]
    search_service._embeddings = good_embedder
    search_service.index_document(doc.id, force=True)
    ok = doc_service.get_document(doc.id)
    assert ok.index_state == "indexed" and ok.indexed_chunk_count and ok.index_error is None


# ----------------------------------------------------------------------------- F9 id validation (service + HTTP)
def test_unknown_and_failed_document_ids_are_rejected(tmp_path: Path) -> None:
    doc_service, search_service, rag_service = _setup(tmp_path)
    doc = doc_service.upload_pdf("a.pdf", build_pdf_bytes(pages=["Content words here " * 8], title="A")).document
    search_service.index_document(doc.id)
    with pytest.raises(DocumentNotFoundError):
        search_service.search("content", document_ids=["no-such-id"])
    with pytest.raises(DocumentNotFoundError):
        rag_service.answer_question("content?", document_ids=[doc.id, "no-such-id"])
    from research_assistant.documents.models import DocumentStatus

    doc_service._repo.update_status(doc.id, DocumentStatus.FAILED, error_message="x")
    with pytest.raises(DocumentNotReadyError):
        search_service.search("content", document_ids=[doc.id])


def _client(tmp_path: Path) -> TestClient:
    settings = Settings(
        app_name="T", app_env="test", log_level="INFO", data_dir=tmp_path, db_path=tmp_path / "a.db",
        pdf_storage_dir=tmp_path / "pdfs", max_pdf_size_mb=10, chunk_size=400, chunk_overlap=50,
        chroma_persist_dir=tmp_path / "chroma", embedding_provider="hash", llm_provider="extractive",
    )
    return TestClient(create_app(build_container(settings, embedding_provider=HashEmbeddingProvider(dimensions=256), llm_provider=GroundedExtractiveFallbackProvider())))


def test_http_status_codes_for_bad_document_ids(tmp_path: Path) -> None:
    client = _client(tmp_path)
    up = client.post("/documents/upload", files=[("files", ("a.pdf", build_pdf_bytes(pages=["Kelp forecasting content " * 10], title="A"), "application/pdf"))]).json()
    item = up["results"][0]
    assert item["index_state"] == "indexed" and item["indexed_chunks"] > 0
    good = item["document"]["id"]
    assert client.post("/search", json={"query": "kelp", "document_ids": ["nope"]}).status_code == 404
    assert client.post("/qa", json={"question": "kelp?", "document_ids": [good, "nope"]}).status_code == 404
    assert client.post("/search", json={"query": "kelp", "document_ids": [good]}).status_code == 200
    # failed document -> 409
    client.app.state.container.doc_repo.update_status(good, __import__("research_assistant.documents.models", fromlist=["DocumentStatus"]).DocumentStatus.FAILED, "boom")
    assert client.post("/search", json={"query": "kelp", "document_ids": [good]}).status_code == 409
    assert client.post("/qa", json={"question": "kelp?", "document_ids": [good]}).status_code == 409


def test_http_upload_reports_index_failure_and_warnings(tmp_path: Path) -> None:
    client = _client(tmp_path)
    c = client.app.state.container
    c.search_service._embeddings = _BrokenEmbedder(dimensions=64)
    pdf = build_pdf_bytes(pages=["Visible page text for this paper.", "", ""], title="P")
    item = client.post("/documents/upload", files=[("files", ("p.pdf", pdf, "application/pdf"))]).json()["results"][0]
    assert item["success"] and item["index_state"] == "index_failed" and item["indexed_chunks"] == 0
    assert item["document"]["quality_warnings"] and item["document"]["index_state"] == "index_failed"
