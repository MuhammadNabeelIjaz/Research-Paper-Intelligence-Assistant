"""Application service for PDF upload, processing, library queries, and deletion."""

from __future__ import annotations

import logging
import sqlite3
import uuid
from collections.abc import Sequence
from pathlib import Path, PureWindowsPath

from research_assistant.documents.quarantine import Quarantine
from research_assistant.documents.exceptions import (
    DocumentError,
    DocumentNotFoundError,
    DocumentStorageError,
)
from research_assistant.documents.models import (
    BatchUploadItemResult,
    BatchUploadResult,
    Document,
    DocumentPage,
    DocumentStatus,
    UploadResult,
)
from research_assistant.documents import fingerprint as fp
from research_assistant.documents.processor import (
    compute_sha256,
    extract_pdf_content,
    validate_pdf_bytes,
)
from research_assistant.documents.repository import DocumentRepository

logger = logging.getLogger(__name__)


class DocumentService:
    """Coordinates PDF validation, storage, extraction, and library operations."""

    def __init__(
        self,
        repository: DocumentRepository,
        storage_dir: Path,
        max_pdf_size_bytes: int,
        quarantine: Quarantine | None = None,
    ) -> None:
        self.quarantine = quarantine
        self._repo = repository
        self._storage_dir = storage_dir
        self._max_pdf_size_bytes = max_pdf_size_bytes

    def _safe_storage_path(self, doc_id: str, safe_filename: str) -> Path:
        self._storage_dir.mkdir(parents=True, exist_ok=True)
        base = self._storage_dir.resolve()
        candidate = (base / f"{doc_id}_{safe_filename}").resolve()
        if not candidate.is_relative_to(base):
            raise DocumentStorageError("Resolved storage path escapes the PDF storage directory.")
        if candidate.exists():
            raise DocumentStorageError("Target storage file already exists.")
        return candidate

    def _process_existing_file(self, doc_id: str, file_path: Path) -> Document:
        """Run extraction for a persisted document and update status."""
        self._repo.update_status(doc_id, DocumentStatus.PROCESSING, error_message=None)
        try:
            extraction = extract_pdf_content(file_path)
            return self._repo.save_extraction(doc_id, extraction)
        except DocumentError as exc:
            self._repo.update_status(doc_id, DocumentStatus.FAILED, error_message=str(exc))
            raise
        except Exception as exc:
            self._repo.update_status(
                doc_id,
                DocumentStatus.FAILED,
                error_message="PDF processing failed due to an internal error.",
            )
            logger.exception("Unexpected error processing document %s", doc_id)
            raise DocumentError("PDF processing failed.") from exc

    # ---- F6: content fingerprint / near-duplicate handling -------------------------------------
    def _fingerprint_document(self, doc_id: str) -> tuple[str | None, str | None, float | None]:
        """Compute and persist fingerprint+sketch for doc_id.

        Returns (exact_duplicate_of, near_duplicate_of, similarity). Exact means identical normalized text.
        """
        pages = self._repo.get_pages(doc_id)
        texts = [p.text for p in pages]
        fingerprint = fp.content_fingerprint(texts)
        sketch, total = fp.build_sketch(texts)
        raw_sketch = fp.dump_sketch(sketch, total)

        self._backfill_fingerprints(exclude_id=doc_id)
        exact = self._repo.get_by_fingerprint(fingerprint, exclude_id=doc_id)
        near_id: str | None = None
        best = 0.0
        if exact is None:
            for other in self._repo.list_all():
                if other.id == doc_id or other.status != DocumentStatus.READY:
                    continue
                other_sketch = fp.load_sketch(other.shingle_sketch)
                if other_sketch is None:
                    continue
                flagged, score = fp.is_near_duplicate((sketch, total), other_sketch)
                if flagged and score > best:
                    near_id, best = other.id, score
        self._repo.set_fingerprint(
            doc_id,
            content_fingerprint=fingerprint,
            shingle_sketch=raw_sketch,
            possible_duplicate_of=(exact.id if exact else near_id),
            duplicate_similarity=(1.0 if exact else (best if near_id else None)),
        )
        return (exact.id if exact else None), near_id, (best if near_id else None)

    def _warn_same_title(self, doc_id: str) -> None:
        """CI-01: a different file under an existing title is accepted, but never silently."""
        def key(title: str | None) -> str:
            return "".join(ch for ch in (title or "").casefold() if ch.isalnum())

        new = self._repo.get_by_id(doc_id)
        if new is None or new.status != DocumentStatus.READY or not key(new.title):
            return
        same = [d for d in self._repo.list_all() if d.id != doc_id and key(d.title) == key(new.title)]
        if same:
            names = ", ".join(f"'{d.filename}'" for d in same[:3])
            self._repo.add_quality_warning(
                doc_id,
                f"Another paper in the library has the same title ({names}). This file is different; "
                "check which one is genuine and tell citations apart by filename.",
            )

    def _backfill_fingerprints(self, *, exclude_id: str) -> None:
        """Fingerprint READY documents ingested before Stage 6 (lazy, one-off per document)."""
        for other in self._repo.list_all():
            if other.id == exclude_id or other.status != DocumentStatus.READY:
                continue
            if other.content_fingerprint and other.shingle_sketch:
                continue
            texts = [p.text for p in self._repo.get_pages(other.id)]
            sketch, total = fp.build_sketch(texts)
            self._repo.set_fingerprint(
                other.id,
                content_fingerprint=fp.content_fingerprint(texts),
                shingle_sketch=fp.dump_sketch(sketch, total),
                possible_duplicate_of=other.possible_duplicate_of,
                duplicate_similarity=other.duplicate_similarity,
            )

    def upload_pdf(self, filename: str, content: bytes) -> UploadResult:
        """Validate, deduplicate, store, and extract a single PDF."""
        try:
            safe_name = validate_pdf_bytes(content, filename, self._max_pdf_size_bytes)
        except DocumentError as exc:
            # Empty files have nothing to keep; oversized ones are only partly read (D12-09).
            if self.quarantine is None or not content or len(content) > self._max_pdf_size_bytes:
                raise
            note = self._keep_rejected(filename, content, str(exc), retryable=False)
            raise type(exc)(f"{exc} {note}") from exc
        sha256 = compute_sha256(content)

        existing = self._repo.get_by_sha256(sha256)
        if existing is not None:
            if existing.status != DocumentStatus.READY:  # D7-02, D12-02
                raise DocumentError(
                    f"This file was uploaded before but is not usable (status: {existing.status.value}). "
                    f"{existing.error_message or ''} Use Retry, or delete it and upload again.".replace("  ", " ")
                )
            logger.info("Duplicate PDF detected (sha256=%s, existing_id=%s)", sha256, existing.id)
            return UploadResult(document=existing, is_duplicate=True, duplicate_kind="bytes")

        doc_id = str(uuid.uuid4())
        target_path = self._safe_storage_path(doc_id, safe_name)

        try:
            target_path.write_bytes(content)
        except OSError as exc:
            raise DocumentStorageError("Failed to store uploaded PDF file.") from exc

        try:
            self._repo.create_document(
                doc_id=doc_id,
                filename=safe_name,
                file_path=str(target_path),
                sha256=sha256,
                file_size_bytes=len(content),
                status=DocumentStatus.PENDING,
            )
        except sqlite3.IntegrityError:
            # Clean up orphaned file and check if a concurrent upload inserted the same SHA-256.
            self._remove_file_quietly(target_path)
            existing = self._repo.get_by_sha256(sha256)
            if existing is not None:
                logger.info(
                    "Concurrent duplicate PDF detected (sha256=%s, existing_id=%s)",
                    sha256,
                    existing.id,
                )
                return UploadResult(document=existing, is_duplicate=True, duplicate_kind="bytes")
            raise
        except Exception:
            # Clean up orphaned file if database record creation fails.
            self._remove_file_quietly(target_path)
            raise

        try:
            document = self._process_existing_file(doc_id, target_path)
        except DocumentError as exc:
            if self.quarantine is None:
                raise
            note = self._keep_rejected(filename, content, str(exc), retryable=True)
            if note.startswith("The file could not be"):
                raise type(exc)(f"{exc} {note}") from exc  # keep the failed record: it has the only copy
            # Kept in quarantine, or refused because quarantine is full: either way, not in the library.
            self._repo.delete_document(doc_id)
            self._remove_file_quietly(target_path)
            raise type(exc)(f"{exc} {note}") from exc
        exact_of, near_of, _ = self._fingerprint_document(doc_id)
        if exact_of is not None:
            # Different bytes, identical text: block (keep the original), remove the new record and file.
            original = self._repo.get_by_id(exact_of)
            self._repo.delete_document(doc_id)
            self._remove_file_quietly(target_path)
            logger.info("Exact-content duplicate of %s blocked (new id %s discarded)", exact_of, doc_id)
            assert original is not None
            return UploadResult(document=original, is_duplicate=True, duplicate_kind="content")
        self._warn_same_title(doc_id)
        document = self._repo.get_by_id(doc_id) or document
        logger.info("Processed PDF '%s' (id=%s, pages=%s)", safe_name, doc_id, document.page_count)
        return UploadResult(document=document, is_duplicate=False, possible_duplicate_of=near_of)

    def _keep_rejected(self, filename: str, content: bytes, reason: str, *, retryable: bool) -> str:
        assert self.quarantine is not None
        try:
            return self.quarantine.add(filename, content, compute_sha256(content), reason, retryable)
        except OSError:
            logger.exception("Could not write to quarantine")
            return "The file could not be written to quarantine."

    def retry_quarantined(self, entry_id: str) -> UploadResult:
        """Run a quarantined file through the normal upload checks again."""
        if self.quarantine is None:
            raise DocumentNotFoundError("Quarantined file was not found.")
        entry = self.quarantine.get(entry_id)
        result = self.upload_pdf(entry.filename, self.quarantine.read(entry_id))
        # A text-only duplicate discards these bytes, so the quarantined copy is then the only one.
        if result.duplicate_kind != "content":
            self.quarantine.delete(entry_id)
        return result

    def upload_pdfs(self, files: Sequence[tuple[str, bytes]]) -> BatchUploadResult:
        """Upload multiple PDFs; failures on individual files do not stop the batch."""
        items: list[BatchUploadItemResult] = []
        for filename, content in files:
            try:
                result = self.upload_pdf(filename, content)
                items.append(
                    BatchUploadItemResult(
                        filename=filename,
                        success=True,
                        document=result.document,
                        is_duplicate=result.is_duplicate,
                        duplicate_kind=result.duplicate_kind,
                        possible_duplicate_of=result.possible_duplicate_of,
                    )
                )
            except DocumentError as exc:
                logger.warning("Failed to upload '%s': %s", filename, exc)
                items.append(
                    BatchUploadItemResult(
                        filename=filename,
                        success=False,
                        error=str(exc),
                    )
                )
            except Exception:
                logger.exception("Unexpected error uploading '%s'", filename)
                items.append(
                    BatchUploadItemResult(
                        filename=filename,
                        success=False,
                        error="Unexpected error while uploading PDF.",
                    )
                )
        return BatchUploadResult(results=items)

    def _stored_path(self, doc: Document) -> Path:
        """The document's PDF in the current storage folder, else the recorded path (D14-03).

        The record holds an absolute path, which goes stale when the data folder is moved or restored.
        The current folder is preferred, so deleting from a copied library cannot remove the original's file.
        """
        name = PureWindowsPath(doc.file_path).name  # splits on both / and \\
        local = self._storage_dir / name
        if name.startswith(f"{doc.id}_") and local.is_file():
            return local
        return Path(doc.file_path)

    def fail_interrupted(self) -> None:
        """At startup, documents still pending/processing were cut off by a shutdown (D12-02)."""
        for doc in self._repo.list_all():
            if doc.status in (DocumentStatus.PENDING, DocumentStatus.PROCESSING):
                self._repo.update_status(
                    doc.id, DocumentStatus.FAILED, error_message="Processing was interrupted."
                )

    def list_documents(self) -> list[Document]:
        """Return all documents in the library."""
        return self._repo.list_all()

    def get_document(self, doc_id: str) -> Document:
        """Return a document by ID or raise DocumentNotFoundError."""
        doc = self._repo.get_by_id(doc_id)
        if doc is None:
            raise DocumentNotFoundError(f"Document '{doc_id}' was not found.")
        return doc

    def get_document_pages(self, doc_id: str) -> list[DocumentPage]:
        """Return extracted pages for a document or raise DocumentNotFoundError."""
        self.get_document(doc_id)
        return self._repo.get_pages(doc_id)

    def delete_document(self, doc_id: str) -> None:
        """Delete a document from the database and remove its stored PDF file."""
        doc = self.get_document(doc_id)
        self._repo.delete_document(doc_id)
        self._remove_file_quietly(self._stored_path(doc))
        logger.info("Deleted document '%s' (id=%s)", doc.filename, doc_id)

    def retry_processing(self, doc_id: str) -> Document:
        """Retry extraction for an existing document."""
        doc = self.get_document(doc_id)
        file_path = self._stored_path(doc)
        if not file_path.is_file():
            self._repo.update_status(
                doc_id,
                DocumentStatus.FAILED,
                error_message="Stored PDF file is missing.",
            )
            raise DocumentStorageError("Stored PDF file is missing.")
        document = self._process_existing_file(doc_id, file_path)
        self._fingerprint_document(doc_id)
        return self._repo.get_by_id(doc_id) or document

    def refresh_metadata(self, doc_id: str) -> Document:
        """Re-read title/authors/year from the stored PDF without touching pages or chunks (F3/F4 re-sync)."""
        doc = self.get_document(doc_id)
        file_path = self._stored_path(doc)
        if not file_path.is_file():
            raise DocumentStorageError("Stored PDF file is missing.")
        extraction = extract_pdf_content(file_path)
        updated = self._repo.update_metadata(
            doc_id,
            title=extraction.title,
            authors=extraction.authors,
            year=extraction.year,
            title_source=extraction.title_source,
            authors_source=extraction.authors_source,
            year_source=extraction.year_source,
        )
        assert updated is not None
        return updated

    @staticmethod
    def _remove_file_quietly(path: Path) -> None:
        try:
            if path.exists():
                path.unlink()
        except OSError as exc:
            logger.warning("Could not remove PDF file '%s': %s", path, exc)
