"""Unit and integration tests for ChunkRepository and ChunkingService."""

from __future__ import annotations

import sqlite3
import threading
import time
from pathlib import Path

import pytest

from research_assistant.chunking import (
    ChunkingError,
    ChunkingService,
    ChunkRepository,
    DocumentChunk,
    DocumentNotReadyError,
)
from research_assistant.database import DatabaseManager
from research_assistant.documents import (
    DocumentNotFoundError,
    DocumentRepository,
    DocumentService,
    DocumentStatus,
    ExtractedPage,
    ExtractionResult,
)
from tests.conftest import build_pdf_bytes


def _setup(
    tmp_path: Path,
    *,
    chunk_size: int = 1000,
    chunk_overlap: int = 150,
) -> tuple[DatabaseManager, DocumentRepository, DocumentService, ChunkRepository, ChunkingService]:
    db = DatabaseManager(tmp_path / "app.db")
    db.initialize()
    doc_repo = DocumentRepository(db)
    doc_service = DocumentService(
        repository=doc_repo,
        storage_dir=tmp_path / "pdfs",
        max_pdf_size_bytes=10 * 1024 * 1024,
    )
    chunk_repo = ChunkRepository(db)
    chunk_service = ChunkingService(
        document_repository=doc_repo,
        chunk_repository=chunk_repo,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )
    return db, doc_repo, doc_service, chunk_repo, chunk_service


def _create_ready_doc(doc_repo: DocumentRepository, tmp_path: Path, doc_id: str = "doc-1") -> None:
    doc_repo.create_document(
        doc_id=doc_id,
        filename="paper.pdf",
        file_path=str(tmp_path / "paper.pdf"),
        sha256=f"hash-{doc_id}",
        file_size_bytes=500,
    )
    doc_repo.save_extraction(
        doc_id,
        ExtractionResult(
            page_count=2,
            title="Test Paper",
            authors="Alice",
            year=None,
            pages=[
                ExtractedPage(page_number=1, text="1. Intro\nPage one content.", section_headings=["1. Intro"]),
                ExtractedPage(page_number=2, text="Page two content.", section_headings=[]),
            ],
        ),
    )


def test_repository_replace_get_count_and_delete(tmp_path: Path) -> None:
    """Verify ChunkRepository CRUD, ordering, and persisted metadata."""
    _, doc_repo, _, chunk_repo, _ = _setup(tmp_path)
    _create_ready_doc(doc_repo, tmp_path)

    incoming = [
        DocumentChunk("doc-1", 0, "Chunk zero.", 11, 1, 1, "1. Intro"),
        DocumentChunk("doc-1", 1, "Chunk one.", 10, 1, 2, "1. Intro"),
    ]
    persisted = chunk_repo.replace_chunks("doc-1", incoming)

    assert len(persisted) == 2
    assert [c.chunk_index for c in persisted] == [0, 1]
    assert all(c.id is not None and c.created_at is not None for c in persisted)
    assert chunk_repo.count_by_document("doc-1") == 2
    assert chunk_repo.get_by_document("doc-1") == persisted

    assert chunk_repo.delete_by_document("doc-1") == 2
    assert chunk_repo.count_by_document("doc-1") == 0


@pytest.mark.parametrize(
    "bad_chunks",
    [
        [DocumentChunk("other-doc", 0, "Mismatch", 8, 1, 1, None)],
        [
            DocumentChunk("doc-1", 0, "First", 5, 1, 1, None),
            DocumentChunk("doc-1", 0, "Dup index", 9, 1, 1, None),
        ],
        [DocumentChunk("doc-1", -1, "Negative index", 14, 1, 1, None)],
    ],
)
def test_repository_rejects_invalid_chunks_without_destroying_existing(
    tmp_path: Path, bad_chunks: list[DocumentChunk]
) -> None:
    """Verify mismatched document_id, duplicate indexes, or negative indexes preserve old chunks."""
    _, doc_repo, _, chunk_repo, _ = _setup(tmp_path)
    _create_ready_doc(doc_repo, tmp_path)

    original = chunk_repo.replace_chunks(
        "doc-1", [DocumentChunk("doc-1", 0, "Keep me.", 8, 1, 1, None)]
    )

    with pytest.raises(ChunkingError):
        chunk_repo.replace_chunks("doc-1", bad_chunks)

    assert chunk_repo.get_by_document("doc-1") == original


def test_repository_db_failure_preserves_existing_chunks(tmp_path: Path) -> None:
    """Verify SQLite error during replacement rolls back and preserves old chunks."""
    _, doc_repo, _, chunk_repo, _ = _setup(tmp_path)
    _create_ready_doc(doc_repo, tmp_path)

    original = chunk_repo.replace_chunks(
        "doc-1", [DocumentChunk("doc-1", 0, "Original chunk.", 15, 1, 1, None)]
    )

    # Trigger NOT NULL constraint failure on text=None inside the write transaction.
    bad_chunk = DocumentChunk("doc-1", 0, None, 0, 1, 1, None)  # type: ignore[arg-type]
    with pytest.raises(sqlite3.IntegrityError):
        chunk_repo.replace_chunks("doc-1", [bad_chunk])

    assert chunk_repo.get_by_document("doc-1") == original


def test_service_chunk_document_force_false_and_force_true(tmp_path: Path) -> None:
    """Verify force=False reuses existing chunks and force=True regenerates new IDs."""
    _, _, doc_service, _, chunk_service = _setup(tmp_path, chunk_size=200, chunk_overlap=30)
    pdf_bytes = build_pdf_bytes(
        pages=[
            "1. Intro\n" + "\n".join(f"Sentence {i} for chunking." for i in range(10)),
            "\n".join(f"Page two sentence {i} for chunking." for i in range(10)),
        ],
        heading="1. Intro",
    )
    doc = doc_service.upload_pdf("paper.pdf", pdf_bytes).document

    first = chunk_service.chunk_document(doc.id, force=False)
    assert first.reused_existing is False
    assert len(first.chunks) >= 2

    reused = chunk_service.chunk_document(doc.id, force=False)
    assert reused.reused_existing is True
    assert [c.id for c in reused.chunks] == [c.id for c in first.chunks]

    regenerated = chunk_service.chunk_document(doc.id, force=True)
    assert regenerated.reused_existing is False
    assert [c.id for c in regenerated.chunks] != [c.id for c in first.chunks]
    proj_first = [(c.chunk_index, c.text, c.char_count, c.page_start, c.page_end, c.section) for c in first.chunks]
    proj_regen = [(c.chunk_index, c.text, c.char_count, c.page_start, c.page_end, c.section) for c in regenerated.chunks]
    assert proj_regen == proj_first


def test_service_failed_regeneration_preserves_old_chunks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify generation failure during force=True preserves previously stored chunks."""
    _, doc_repo, _, _, chunk_service = _setup(tmp_path)
    _create_ready_doc(doc_repo, tmp_path)

    initial = chunk_service.chunk_document("doc-1", force=False)

    def _boom(*args, **kwargs):
        raise RuntimeError("Simulated chunker failure")

    monkeypatch.setattr("research_assistant.chunking.service.chunk_pages", _boom)

    with pytest.raises(RuntimeError, match="Simulated chunker failure"):
        chunk_service.chunk_document("doc-1", force=True)

    assert chunk_service.get_chunks("doc-1") == initial.chunks


@pytest.mark.parametrize(
    "status",
    [DocumentStatus.PENDING, DocumentStatus.PROCESSING, DocumentStatus.FAILED],
)
def test_service_enforces_ready_status(tmp_path: Path, status: DocumentStatus) -> None:
    """Verify non-READY documents raise DocumentNotReadyError on chunk_document and get_chunks."""
    _, doc_repo, _, _, chunk_service = _setup(tmp_path)
    doc_repo.create_document(
        doc_id="doc-not-ready",
        filename="p.pdf",
        file_path=str(tmp_path / "p.pdf"),
        sha256="hash-nr",
        file_size_bytes=100,
        status=status,
    )

    with pytest.raises(DocumentNotReadyError):
        chunk_service.chunk_document("doc-not-ready")

    with pytest.raises(DocumentNotReadyError):
        chunk_service.get_chunks("doc-not-ready")


def test_service_missing_document_raises_not_found(tmp_path: Path) -> None:
    """Verify missing document_id raises DocumentNotFoundError across service methods."""
    _, _, _, _, chunk_service = _setup(tmp_path)

    with pytest.raises(DocumentNotFoundError):
        chunk_service.chunk_document("missing-id")

    with pytest.raises(DocumentNotFoundError):
        chunk_service.get_chunks("missing-id")

    with pytest.raises(DocumentNotFoundError):
        chunk_service.delete_chunks("missing-id")


def test_service_empty_pages_returns_empty_without_storing_empty_chunks(tmp_path: Path) -> None:
    """Verify READY document with no/empty pages returns [] without storing empty chunks."""
    _, doc_repo, _, chunk_repo, chunk_service = _setup(tmp_path)
    doc_repo.create_document(
        doc_id="doc-empty",
        filename="empty.pdf",
        file_path=str(tmp_path / "empty.pdf"),
        sha256="hash-empty",
        file_size_bytes=100,
    )
    doc_repo.save_extraction(
        "doc-empty",
        ExtractionResult(page_count=1, title=None, authors=None, year=None, pages=[]),
    )

    result = chunk_service.chunk_document("doc-empty")

    assert result.chunks == []
    assert result.reused_existing is False
    assert chunk_repo.count_by_document("doc-empty") == 0


def test_extraction_retry_invalidates_and_allows_rechunk(tmp_path: Path) -> None:
    """Verify retry_processing invalidates old chunks and subsequent chunking uses new pages."""
    _, _, doc_service, chunk_repo, chunk_service = _setup(tmp_path)
    upload = doc_service.upload_pdf("paper.pdf", build_pdf_bytes(pages=["Original version text."]))
    doc_id = upload.document.id

    first = chunk_service.chunk_document(doc_id)
    assert "Original version text." in first.chunks[0].text

    Path(upload.document.file_path).write_bytes(build_pdf_bytes(pages=["Updated version text."]))
    doc_service.retry_processing(doc_id)

    assert chunk_repo.count_by_document(doc_id) == 0

    refreshed = chunk_service.chunk_document(doc_id, force=False)
    assert refreshed.reused_existing is False
    assert "Updated version text." in refreshed.chunks[0].text


def test_document_deletion_cascades_to_chunks(tmp_path: Path) -> None:
    """Verify deleting a document removes its persisted chunks via ON DELETE CASCADE."""
    _, _, doc_service, chunk_repo, chunk_service = _setup(tmp_path)
    upload = doc_service.upload_pdf("paper.pdf", build_pdf_bytes(pages=["Cascade delete test."]))
    doc_id = upload.document.id

    chunk_service.chunk_document(doc_id)
    assert chunk_repo.count_by_document(doc_id) >= 1

    doc_service.delete_document(doc_id)
    assert chunk_repo.count_by_document(doc_id) == 0


def test_concurrent_extraction_retry_aborts_stale_chunk_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify concurrent extraction update between page read and replace_chunks aborts stale write."""
    _, doc_repo, _, chunk_repo, chunk_service = _setup(tmp_path)
    _create_ready_doc(doc_repo, tmp_path)

    # Simulate a concurrent save_extraction occurring right after pages are read.
    real_get_pages = doc_repo.get_pages

    def _get_pages_with_concurrent_retry(doc_id: str):
        pages = real_get_pages(doc_id)
        doc_repo.save_extraction(
            doc_id,
            ExtractionResult(
                page_count=1,
                title="Concurrent Update",
                authors="Alice",
                year=None,
                pages=[ExtractedPage(page_number=1, text="Newer concurrent text.", section_headings=[])],
            ),
        )
        return pages

    monkeypatch.setattr(doc_repo, "get_pages", _get_pages_with_concurrent_retry)

    with pytest.raises(ChunkingError, match="modified concurrently"):
        chunk_service.chunk_document("doc-1")

    assert chunk_repo.count_by_document("doc-1") == 0


def test_real_multithreaded_extraction_retry_and_replace_chunks(tmp_path: Path) -> None:
    """Verify separate SQLite connections/threads serialize via BEGIN IMMEDIATE and abort stale writes."""
    db, doc_repo, _, chunk_repo, _ = _setup(tmp_path)
    _create_ready_doc(doc_repo, tmp_path)
    initial_doc = doc_repo.get_by_id("doc-1")
    assert initial_doc is not None

    writer_locked = threading.Event()
    allow_writer_commit = threading.Event()
    errors: list[BaseException] = []

    def _extraction_retry_worker() -> None:
        try:
            with db.transaction(immediate=True) as conn:
                writer_locked.set()
                assert allow_writer_commit.wait(timeout=5.0)
                conn.execute(
                    "UPDATE documents SET updated_at = ? WHERE id = ?",
                    ("2099-01-01T00:00:00+00:00", "doc-1"),
                )
        except BaseException as exc:
            errors.append(exc)

    def _chunk_replace_worker() -> None:
        try:
            assert writer_locked.wait(timeout=5.0)
            chunk_repo.replace_chunks(
                "doc-1",
                [DocumentChunk("doc-1", 0, "Stale chunk.", 12, 1, 1, None)],
                expected_updated_at=initial_doc.updated_at,
            )
        except BaseException as exc:
            errors.append(exc)

    t_retry = threading.Thread(target=_extraction_retry_worker)
    t_chunk = threading.Thread(target=_chunk_replace_worker)
    t_retry.start()
    t_chunk.start()

    # Give chunk worker a moment to block on BEGIN IMMEDIATE while retry worker holds write lock.
    time.sleep(0.15)
    allow_writer_commit.set()

    t_retry.join(timeout=5.0)
    t_chunk.join(timeout=5.0)

    assert len(errors) == 1
    assert isinstance(errors[0], ChunkingError)
    assert "modified concurrently" in str(errors[0])
    assert chunk_repo.count_by_document("doc-1") == 0


def test_lock_contention_timeout_preserves_existing_chunks(tmp_path: Path) -> None:
    """Verify SQLITE_BUSY under lock contention rolls back and preserves existing chunks."""
    db, doc_repo, _, chunk_repo, _ = _setup(tmp_path)
    _create_ready_doc(doc_repo, tmp_path)
    original = chunk_repo.replace_chunks(
        "doc-1", [DocumentChunk("doc-1", 0, "Existing intact.", 16, 1, 1, None)]
    )

    class _ShortTimeoutDB(DatabaseManager):
        def connect(self) -> sqlite3.Connection:
            conn = sqlite3.connect(self.db_path, timeout=0.05)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            return conn

    short_chunk_repo = ChunkRepository(_ShortTimeoutDB(db.db_path))

    with db.transaction(immediate=True):
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            short_chunk_repo.replace_chunks(
                "doc-1", [DocumentChunk("doc-1", 0, "Blocked.", 8, 1, 1, None)]
            )

    assert chunk_repo.get_by_document("doc-1") == original


def test_get_chunks_and_force_false_reject_non_ready_atomically(tmp_path: Path) -> None:
    """Verify get_chunks and chunk_document(force=False) reject non-READY even when chunks exist."""
    _, doc_repo, _, _, chunk_service = _setup(tmp_path)
    _create_ready_doc(doc_repo, tmp_path)
    chunk_service.chunk_document("doc-1", force=False)

    # Simulate retry_processing transitioning status to PROCESSING before old chunks are cleared.
    doc_repo.update_status("doc-1", DocumentStatus.PROCESSING)

    with pytest.raises(DocumentNotReadyError):
        chunk_service.get_chunks("doc-1")

    with pytest.raises(DocumentNotReadyError):
        chunk_service.chunk_document("doc-1", force=False)
