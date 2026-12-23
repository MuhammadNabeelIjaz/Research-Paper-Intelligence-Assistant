"""SQLite repository for documents and extracted pages."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

from research_assistant.database.connection import DatabaseManager
from research_assistant.documents.models import (
    Document,
    DocumentPage,
    DocumentStatus,
    ExtractionResult,
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _opt(row: sqlite3.Row, key: str, default=None):
    return row[key] if key in row.keys() and row[key] is not None else default


def _row_to_document(row: sqlite3.Row) -> Document:
    raw_warnings = _opt(row, "quality_warnings")
    return Document(
        id=row["id"],
        filename=row["filename"],
        file_path=row["file_path"],
        sha256=row["sha256"],
        file_size_bytes=row["file_size_bytes"],
        page_count=row["page_count"],
        title=row["title"],
        authors=row["authors"],
        year=row["year"],
        status=DocumentStatus(row["status"]),
        error_message=row["error_message"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        quality_warnings=json.loads(raw_warnings) if raw_warnings else [],
        pages_with_text=_opt(row, "pages_with_text"),
        index_state=_opt(row, "index_state", "unknown"),
        indexed_chunk_count=_opt(row, "indexed_chunk_count"),
        index_error=_opt(row, "index_error"),
        indexed_at=_opt(row, "indexed_at"),
        title_source=_opt(row, "title_source"),
        authors_source=_opt(row, "authors_source"),
        year_source=_opt(row, "year_source"),
        content_fingerprint=_opt(row, "content_fingerprint"),
        shingle_sketch=_opt(row, "shingle_sketch"),
        possible_duplicate_of=_opt(row, "possible_duplicate_of"),
        duplicate_similarity=_opt(row, "duplicate_similarity"),
    )


def _row_to_page(row: sqlite3.Row, active_section: str | None = None) -> DocumentPage:
    raw_headings = row["section_headings"]
    headings = json.loads(raw_headings) if raw_headings else []
    return DocumentPage(
        id=row["id"],
        document_id=row["document_id"],
        page_number=row["page_number"],
        text=row["text"],
        section_headings=headings,
        active_section=active_section,
    )


class DocumentRepository:
    """Data access layer for documents and document_pages tables."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def create_document(
        self,
        *,
        doc_id: str,
        filename: str,
        file_path: str,
        sha256: str,
        file_size_bytes: int,
        status: DocumentStatus = DocumentStatus.PENDING,
    ) -> Document:
        """Insert a new document record."""
        now = _utc_now_iso()
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    id, filename, file_path, sha256, file_size_bytes,
                    page_count, title, authors, year, status,
                    error_message, created_at, updated_at, index_state
                )
                VALUES (?, ?, ?, ?, ?, NULL, NULL, NULL, NULL, ?, NULL, ?, ?, 'not_indexed')
                """,
                (doc_id, filename, file_path, sha256, file_size_bytes, status.value, now, now),
            )
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        return _row_to_document(row)

    def get_by_id(self, doc_id: str) -> Document | None:
        """Return a document by its ID, or None if not found."""
        conn = self._db.connect()
        try:
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
            return _row_to_document(row) if row else None
        finally:
            conn.close()

    def get_by_sha256(self, sha256: str) -> Document | None:
        """Return a document by its SHA-256 hash, or None if not found."""
        conn = self._db.connect()
        try:
            row = conn.execute("SELECT * FROM documents WHERE sha256 = ?", (sha256,)).fetchone()
            return _row_to_document(row) if row else None
        finally:
            conn.close()

    def list_all(self) -> list[Document]:
        """Return all documents ordered newest first."""
        conn = self._db.connect()
        try:
            rows = conn.execute("SELECT * FROM documents ORDER BY created_at DESC").fetchall()
            return [_row_to_document(row) for row in rows]
        finally:
            conn.close()

    def update_status(
        self,
        doc_id: str,
        status: DocumentStatus,
        error_message: str | None = None,
    ) -> Document | None:
        """Update document processing status and optional error message."""
        now = _utc_now_iso()
        with self._db.transaction() as conn:
            conn.execute(
                """
                UPDATE documents
                SET status = ?, error_message = ?, updated_at = ?
                WHERE id = ?
                """,
                (status.value, error_message, now, doc_id),
            )
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        return _row_to_document(row) if row else None

    def save_extraction(self, doc_id: str, result: ExtractionResult) -> Document:
        """Persist extracted metadata and pages atomically, replacing any prior pages."""
        now = _utc_now_iso()
        with self._db.transaction() as conn:
            # Clear existing chunks and pages so re-extraction never leaves stale or duplicate rows.
            conn.execute("DELETE FROM document_chunks WHERE document_id = ?", (doc_id,))
            conn.execute("DELETE FROM document_pages WHERE document_id = ?", (doc_id,))
            conn.executemany(
                """
                INSERT INTO document_pages (document_id, page_number, text, section_headings)
                VALUES (?, ?, ?, ?)
                """,
                [
                    (
                        doc_id,
                        page.page_number,
                        page.text,
                        json.dumps(page.section_headings) if page.section_headings else None,
                    )
                    for page in result.pages
                ],
            )
            conn.execute(
                """
                UPDATE documents
                SET page_count = ?, title = ?, authors = ?, year = ?,
                    status = ?, error_message = NULL, updated_at = ?,
                    quality_warnings = ?, pages_with_text = ?,
                    title_source = ?, authors_source = ?, year_source = ?,
                    index_state = 'not_indexed', indexed_chunk_count = NULL,
                    index_error = NULL, indexed_at = NULL
                WHERE id = ?
                """,
                (
                    result.page_count,
                    result.title,
                    result.authors,
                    result.year,
                    DocumentStatus.READY.value,
                    now,
                    json.dumps(result.warnings) if result.warnings else None,
                    result.pages_with_text,
                    result.title_source,
                    result.authors_source,
                    result.year_source,
                    doc_id,
                ),
            )
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        return _row_to_document(row)

    def set_index_state(
        self,
        doc_id: str,
        state: str,
        *,
        indexed_chunk_count: int | None = None,
        error: str | None = None,
    ) -> None:
        """Record vector-index state. Deliberately does NOT bump updated_at (chunk writes guard on it)."""
        indexed_at = _utc_now_iso() if state == "indexed" else None
        with self._db.transaction() as conn:
            conn.execute(
                """
                UPDATE documents
                SET index_state = ?, indexed_chunk_count = ?, index_error = ?, indexed_at = ?
                WHERE id = ?
                """,
                (state, indexed_chunk_count, error, indexed_at, doc_id),
            )

    def update_metadata(
        self,
        doc_id: str,
        *,
        title: str | None,
        authors: str | None,
        year: int | None,
        title_source: str | None,
        authors_source: str | None,
        year_source: str | None,
    ) -> Document | None:
        """Update bibliographic metadata only (no page/chunk change, so chunk guard is untouched)."""
        with self._db.transaction() as conn:
            conn.execute(
                """
                UPDATE documents
                SET title = ?, authors = ?, year = ?,
                    title_source = ?, authors_source = ?, year_source = ?
                WHERE id = ?
                """,
                (title, authors, year, title_source, authors_source, year_source, doc_id),
            )
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        return _row_to_document(row) if row else None

    def add_quality_warning(self, doc_id: str, warning: str) -> None:
        with self._db.connect() as conn:
            row = conn.execute("SELECT quality_warnings FROM documents WHERE id = ?", (doc_id,)).fetchone()
            current = json.loads(row[0]) if row and row[0] else []
            conn.execute(
                "UPDATE documents SET quality_warnings = ? WHERE id = ?",
                (json.dumps(current + [warning]), doc_id),
            )

    def set_fingerprint(
        self,
        doc_id: str,
        *,
        content_fingerprint: str | None,
        shingle_sketch: str | None,
        possible_duplicate_of: str | None,
        duplicate_similarity: float | None,
    ) -> None:
        """Persist content fingerprint, sketch and near-duplicate flag (no updated_at change)."""
        with self._db.transaction() as conn:
            conn.execute(
                """
                UPDATE documents
                SET content_fingerprint = ?, shingle_sketch = ?,
                    possible_duplicate_of = ?, duplicate_similarity = ?
                WHERE id = ?
                """,
                (content_fingerprint, shingle_sketch, possible_duplicate_of, duplicate_similarity, doc_id),
            )

    def get_by_fingerprint(self, fingerprint: str, *, exclude_id: str | None = None) -> Document | None:
        """Return a READY document with the same normalized-content fingerprint, if any."""
        conn = self._db.connect()
        try:
            row = conn.execute(
                "SELECT * FROM documents WHERE content_fingerprint = ? AND status = 'ready' AND id != ? "
                "ORDER BY created_at ASC LIMIT 1",
                (fingerprint, exclude_id or ""),
            ).fetchone()
            return _row_to_document(row) if row else None
        finally:
            conn.close()

    def get_pages(self, doc_id: str) -> list[DocumentPage]:
        """Return all extracted pages for a document ordered by page number."""
        conn = self._db.connect()
        try:
            rows = conn.execute(
                """
                SELECT * FROM document_pages
                WHERE document_id = ?
                ORDER BY page_number ASC
                """,
                (doc_id,),
            ).fetchall()
            pages: list[DocumentPage] = []
            current_section: str | None = None
            for row in rows:
                page = _row_to_page(row)
                active_section = page.section_headings[0] if page.section_headings else current_section
                if page.section_headings:
                    current_section = page.section_headings[-1]
                pages.append(
                    DocumentPage(
                        id=page.id,
                        document_id=page.document_id,
                        page_number=page.page_number,
                        text=page.text,
                        section_headings=page.section_headings,
                        active_section=active_section,
                    )
                )
            return pages
        finally:
            conn.close()

    def delete_document(self, doc_id: str) -> bool:
        """Delete a document (cascading to document_pages). Return True if deleted."""
        with self._db.transaction() as conn:
            cursor = conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
            return cursor.rowcount > 0
