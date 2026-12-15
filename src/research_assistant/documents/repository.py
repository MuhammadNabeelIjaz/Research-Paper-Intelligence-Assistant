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


def _row_to_document(row: sqlite3.Row) -> Document:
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
                    error_message, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, NULL, NULL, NULL, NULL, ?, NULL, ?, ?)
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
                    status = ?, error_message = NULL, updated_at = ?
                WHERE id = ?
                """,
                (
                    result.page_count,
                    result.title,
                    result.authors,
                    result.year,
                    DocumentStatus.READY.value,
                    now,
                    doc_id,
                ),
            )
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        return _row_to_document(row)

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
