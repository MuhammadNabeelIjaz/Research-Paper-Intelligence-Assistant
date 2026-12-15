"""Integration tests for DocumentService: upload, dedup, delete, retry, consistency."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from research_assistant.database import DatabaseManager
from research_assistant.documents.exceptions import (
    CorruptedPDFError,
    DocumentNotFoundError,
    DocumentStorageError,
    EmptyPDFTextError,
    EncryptedPDFError,
    InvalidPDFError,
)
from research_assistant.documents.models import DocumentStatus
from research_assistant.documents.repository import DocumentRepository
from research_assistant.documents.service import DocumentService
from tests.conftest import build_pdf_bytes


def _make_service(tmp_path: Path, max_mb: int = 10) -> tuple[DocumentService, DocumentRepository, Path]:
    db = DatabaseManager(tmp_path / "app.db")
    db.initialize()
    repo = DocumentRepository(db)
    storage_dir = tmp_path / "pdfs"
    service = DocumentService(
        repository=repo,
        storage_dir=storage_dir,
        max_pdf_size_bytes=max_mb * 1024 * 1024,
    )
    return service, repo, storage_dir


def test_single_pdf_upload_and_library_retrieval(tmp_path: Path) -> None:
    """Verify valid PDF upload stores file, extracts pages, and lists in library."""
    service, _, storage_dir = _make_service(tmp_path)
    pdf_bytes = build_pdf_bytes(
        pages=["Page one.", "Page two."],
        title="Sample Paper",
        author="Alice Smith",
        creation_date="D:20240115000000Z",
    )

    upload = service.upload_pdf("sample.pdf", pdf_bytes)

    assert upload.is_duplicate is False
    assert upload.document.status == DocumentStatus.READY
    assert upload.document.page_count == 2
    assert upload.document.title == "Sample Paper"
    assert Path(upload.document.file_path).is_file()
    assert len(list(storage_dir.glob("*.pdf"))) == 1

    fetched = service.get_document(upload.document.id)
    assert fetched == upload.document
    assert len(service.list_documents()) == 1

    pages = service.get_document_pages(upload.document.id)
    assert [p.page_number for p in pages] == [1, 2]


def test_duplicate_detection_via_sha256(tmp_path: Path) -> None:
    """Verify identical PDF content returns existing document without duplicate files."""
    service, _, storage_dir = _make_service(tmp_path)
    pdf_bytes = build_pdf_bytes(pages=["Identical content."])

    first = service.upload_pdf("first_name.pdf", pdf_bytes)
    second = service.upload_pdf("different_name.pdf", pdf_bytes)

    assert first.is_duplicate is False
    assert second.is_duplicate is True
    assert second.document.id == first.document.id
    assert len(service.list_documents()) == 1
    assert len(list(storage_dir.glob("*.pdf"))) == 1


def test_batch_upload_partial_failure_does_not_stop_remaining(tmp_path: Path) -> None:
    """Verify one invalid or corrupted PDF does not halt other files in a batch."""
    service, _, _ = _make_service(tmp_path)
    valid_1 = build_pdf_bytes(pages=["Paper 1"])
    valid_2 = build_pdf_bytes(pages=["Paper 2"])
    corrupt = b"%PDF-1.7\nbroken"
    not_pdf = b"plain text"

    batch = service.upload_pdfs(
        [
            ("paper1.pdf", valid_1),
            ("corrupt.pdf", corrupt),
            ("notes.txt", not_pdf),
            ("paper2.pdf", valid_2),
        ]
    )

    assert batch.succeeded_count == 2
    assert batch.failed_count == 2
    assert batch.results[0].success is True
    assert batch.results[1].success is False
    assert batch.results[2].success is False
    assert batch.results[3].success is True

    # Two valid + one failed (corrupt passed signature check) should exist in DB.
    statuses = {d.filename: d.status for d in service.list_documents()}
    assert statuses["paper1.pdf"] == DocumentStatus.READY
    assert statuses["paper2.pdf"] == DocumentStatus.READY
    assert statuses["corrupt.pdf"] == DocumentStatus.FAILED


def test_encrypted_pdf_marks_failed_and_raises(tmp_path: Path) -> None:
    """Verify encrypted PDF upload records FAILED status and raises EncryptedPDFError."""
    service, _, _ = _make_service(tmp_path)
    enc_bytes = build_pdf_bytes(encrypt_password="pass")

    with pytest.raises(EncryptedPDFError):
        service.upload_pdf("locked.pdf", enc_bytes)

    docs = service.list_documents()
    assert len(docs) == 1
    assert docs[0].status == DocumentStatus.FAILED
    assert docs[0].error_message is not None


def test_retry_processing_recovers_and_avoids_duplicate_pages(tmp_path: Path) -> None:
    """Verify retrying a failed document succeeds and does not duplicate pages."""
    service, _, _ = _make_service(tmp_path)
    corrupt = b"%PDF-1.7\nbroken"

    with pytest.raises(CorruptedPDFError):
        service.upload_pdf("recoverable.pdf", corrupt)

    failed_doc = service.list_documents()[0]
    assert failed_doc.status == DocumentStatus.FAILED

    # Replace the stored file with valid PDF bytes and retry.
    Path(failed_doc.file_path).write_bytes(build_pdf_bytes(pages=["Recovered p1", "Recovered p2"]))
    retried = service.retry_processing(failed_doc.id)

    assert retried.status == DocumentStatus.READY
    assert retried.error_message is None
    assert retried.page_count == 2

    # Retrying again must still produce exactly 2 pages, not 4.
    retried_again = service.retry_processing(failed_doc.id)
    assert retried_again.status == DocumentStatus.READY
    assert len(service.get_document_pages(failed_doc.id)) == 2


def test_delete_document_removes_db_and_file(tmp_path: Path) -> None:
    """Verify deleting a document removes DB records, pages, and the stored PDF."""
    service, _, storage_dir = _make_service(tmp_path)
    upload = service.upload_pdf("to_delete.pdf", build_pdf_bytes(pages=["Delete me"]))

    service.delete_document(upload.document.id)

    assert service.list_documents() == []
    assert list(storage_dir.glob("*.pdf")) == []
    with pytest.raises(DocumentNotFoundError):
        service.get_document(upload.document.id)


def test_orphaned_file_cleaned_up_on_db_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify stored PDF is deleted if create_document raises an error."""
    service, repo, storage_dir = _make_service(tmp_path)

    def _boom(**kwargs):
        raise RuntimeError("Simulated DB failure")

    monkeypatch.setattr(repo, "create_document", _boom)

    with pytest.raises(RuntimeError, match="Simulated DB failure"):
        service.upload_pdf("fail_db.pdf", build_pdf_bytes(pages=["Hello"]))

    assert list(storage_dir.glob("*.pdf")) == []


def test_empty_upload_rejected_without_storage(tmp_path: Path) -> None:
    """Verify empty upload raises InvalidPDFError and leaves no files or DB rows."""
    service, _, storage_dir = _make_service(tmp_path)

    with pytest.raises(InvalidPDFError):
        service.upload_pdf("empty.pdf", b"")

    assert service.list_documents() == []
    assert list(storage_dir.glob("*.pdf")) == []


def test_concurrent_duplicate_upload_returns_existing_on_integrity_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify SHA-256 race cleans up newly written file and returns existing document."""
    service, repo, storage_dir = _make_service(tmp_path)
    pdf_bytes = build_pdf_bytes(pages=["Concurrent upload content."])
    first = service.upload_pdf("first.pdf", pdf_bytes)

    real_get = repo.get_by_sha256
    calls = {"count": 0}

    def _racy_get(sha256: str):
        calls["count"] += 1
        if calls["count"] == 1:
            return None  # Simulate pre-insert check passing before concurrent insert commits.
        return real_get(sha256)

    def _integrity_error(**kwargs):
        raise sqlite3.IntegrityError("UNIQUE constraint failed: documents.sha256")

    monkeypatch.setattr(repo, "get_by_sha256", _racy_get)
    monkeypatch.setattr(repo, "create_document", _integrity_error)

    second = service.upload_pdf("concurrent.pdf", pdf_bytes)

    assert second.is_duplicate is True
    assert second.document.id == first.document.id
    assert len(list(storage_dir.glob("*.pdf"))) == 1


def test_concurrent_unrelated_integrity_error_reraises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify IntegrityError with no matching SHA-256 record is re-raised."""
    service, repo, storage_dir = _make_service(tmp_path)
    pdf_bytes = build_pdf_bytes(pages=["Unrelated integrity failure."])

    def _integrity_error(**kwargs):
        raise sqlite3.IntegrityError("NOT NULL constraint failed")

    monkeypatch.setattr(repo, "create_document", _integrity_error)

    with pytest.raises(sqlite3.IntegrityError):
        service.upload_pdf("fail.pdf", pdf_bytes)

    assert list(storage_dir.glob("*.pdf")) == []


def test_batch_upload_continues_after_unexpected_exception(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify an unexpected exception on one item does not stop subsequent batch uploads."""
    service, _, _ = _make_service(tmp_path)
    real_upload = service.upload_pdf

    def _flaky_upload(filename: str, content: bytes):
        if filename == "boom.pdf":
            raise RuntimeError("secret internal path C:\\sensitive\\db")
        return real_upload(filename, content)

    monkeypatch.setattr(service, "upload_pdf", _flaky_upload)

    batch = service.upload_pdfs(
        [
            ("boom.pdf", build_pdf_bytes(pages=["Boom"])),
            ("ok.pdf", build_pdf_bytes(pages=["OK"])),
        ]
    )

    assert batch.failed_count == 1
    assert batch.succeeded_count == 1
    assert batch.results[0].success is False
    assert batch.results[0].error == "Unexpected error while uploading PDF."
    assert "sensitive" not in (batch.results[0].error or "")
    assert batch.results[1].success is True


def test_delete_document_file_oserror_is_handled_safely(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify OSError during file unlink does not crash after DB deletion."""
    service, _, _ = _make_service(tmp_path)
    upload = service.upload_pdf("locked_file.pdf", build_pdf_bytes(pages=["Body"]))

    def _fail_unlink(self: Path, missing_ok: bool = False) -> None:
        raise OSError("Permission denied")

    monkeypatch.setattr(Path, "unlink", _fail_unlink)

    service.delete_document(upload.document.id)

    with pytest.raises(DocumentNotFoundError):
        service.get_document(upload.document.id)


def test_delete_document_db_failure_preserves_pdf_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify DB failure during deletion leaves the stored PDF file intact."""
    service, repo, _ = _make_service(tmp_path)
    upload = service.upload_pdf("keep_on_db_err.pdf", build_pdf_bytes(pages=["Body"]))
    stored_path = Path(upload.document.file_path)

    def _fail_delete(doc_id: str) -> bool:
        raise RuntimeError("Simulated DB delete failure")

    monkeypatch.setattr(repo, "delete_document", _fail_delete)

    with pytest.raises(RuntimeError, match="Simulated DB delete failure"):
        service.delete_document(upload.document.id)

    assert stored_path.is_file()


def test_retry_processing_missing_file_marks_failed_and_raises(tmp_path: Path) -> None:
    """Verify retry_processing marks FAILED and raises DocumentStorageError if file is missing."""
    service, _, _ = _make_service(tmp_path)
    upload = service.upload_pdf("missing_later.pdf", build_pdf_bytes(pages=["Body"]))
    Path(upload.document.file_path).unlink()

    with pytest.raises(DocumentStorageError, match="missing"):
        service.retry_processing(upload.document.id)

    doc = service.get_document(upload.document.id)
    assert doc.status == DocumentStatus.FAILED
    assert doc.error_message == "Stored PDF file is missing."


def test_get_document_pages_not_found_raises(tmp_path: Path) -> None:
    """Verify requesting pages for a non-existent document raises DocumentNotFoundError."""
    service, _, _ = _make_service(tmp_path)

    with pytest.raises(DocumentNotFoundError):
        service.get_document_pages("non-existent-id")


def test_empty_text_pdf_marks_failed_and_preserves_file(tmp_path: Path) -> None:
    """Verify image-only PDF marks FAILED with OCR message and preserves the PDF."""
    import pymupdf

    service, _, _ = _make_service(tmp_path)
    doc = pymupdf.open()
    doc.new_page()
    blank_bytes = doc.tobytes()
    doc.close()

    with pytest.raises(EmptyPDFTextError):
        service.upload_pdf("scanned.pdf", blank_bytes)

    stored = service.list_documents()[0]
    assert stored.status == DocumentStatus.FAILED
    assert "without OCR" in (stored.error_message or "")
    assert Path(stored.file_path).is_file()


def test_section_context_persists_per_document_without_leaking(tmp_path: Path) -> None:
    """Verify active_section carries across pages within a doc and never between docs."""
    import pymupdf

    service, _, _ = _make_service(tmp_path)

    doc1 = pymupdf.open()
    doc1.new_page().insert_text((72, 80), "1. Background", fontsize=14)
    doc1.new_page().insert_text((72, 80), "Continued background text.", fontsize=10)
    b1 = doc1.tobytes()
    doc1.close()

    doc2 = pymupdf.open()
    doc2.new_page().insert_text((72, 80), "Plain page without heading.", fontsize=10)
    b2 = doc2.tobytes()
    doc2.close()

    up1 = service.upload_pdf("doc1.pdf", b1)
    up2 = service.upload_pdf("doc2.pdf", b2)

    pages1 = service.get_document_pages(up1.document.id)
    pages2 = service.get_document_pages(up2.document.id)

    assert pages1[0].active_section == "1. Background"
    assert pages1[1].active_section == "1. Background"
    assert pages2[0].active_section is None
