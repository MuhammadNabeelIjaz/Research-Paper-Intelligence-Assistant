"""SQLite repository for persisted document chunks."""

from __future__ import annotations

import sqlite3
import uuid
from collections.abc import Sequence
from datetime import datetime, timezone

from research_assistant.chunking.exceptions import ChunkingError, DocumentNotReadyError
from research_assistant.chunking.models import DocumentChunk
from research_assistant.database.connection import DatabaseManager
from research_assistant.documents.exceptions import DocumentNotFoundError
from research_assistant.documents.models import DocumentStatus


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_chunk(row: sqlite3.Row) -> DocumentChunk:
    return DocumentChunk(
        id=row["id"],
        document_id=row["document_id"],
        chunk_index=row["chunk_index"],
        text=row["text"],
        char_count=row["char_count"],
        page_start=row["page_start"],
        page_end=row["page_end"],
        section=row["section"],
        created_at=row["created_at"],
        kind=row["kind"] if "kind" in row.keys() else "body",
    )


def _validate_incoming_chunks(document_id: str, chunks: Sequence[DocumentChunk]) -> None:
    seen_indexes: set[int] = set()
    for chunk in chunks:
        if chunk.document_id != document_id:
            raise ChunkingError(
                f"Chunk document_id '{chunk.document_id}' does not match target '{document_id}'."
            )
        if chunk.chunk_index < 0:
            raise ChunkingError(f"Chunk index must be >= 0, got {chunk.chunk_index}.")
        if chunk.chunk_index in seen_indexes:
            raise ChunkingError(f"Duplicate chunk_index {chunk.chunk_index} in incoming chunks.")
        seen_indexes.add(chunk.chunk_index)


class ChunkRepository:
    """Data access layer for the document_chunks table."""

    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def replace_chunks(
        self,
        document_id: str,
        chunks: Sequence[DocumentChunk],
        *,
        expected_updated_at: str | None = None,
        keep_ids: bool = False,
    ) -> list[DocumentChunk]:
        """Atomically validate, delete prior chunks, and insert new chunks for document_id."""
        _validate_incoming_chunks(document_id, chunks)
        now = _utc_now_iso()

        with self._db.transaction(immediate=True) as conn:
            # Write lock is held via BEGIN IMMEDIATE before reading and mutating document state.
            doc_row = conn.execute(
                "SELECT status, updated_at FROM documents WHERE id = ?",
                (document_id,),
            ).fetchone()
            if doc_row is None:
                raise DocumentNotFoundError(f"Document '{document_id}' was not found.")
            if doc_row["status"] != DocumentStatus.READY.value:
                raise DocumentNotReadyError(
                    f"Document '{document_id}' is not READY (status={doc_row['status']})."
                )
            if expected_updated_at is not None and doc_row["updated_at"] != expected_updated_at:
                raise ChunkingError(
                    f"Document '{document_id}' was modified concurrently; aborting stale chunk write."
                )

            conn.execute("DELETE FROM document_chunks WHERE document_id = ?", (document_id,))
            if chunks:
                conn.executemany(
                    """
                    INSERT INTO document_chunks (
                        id, document_id, chunk_index, text, char_count,
                        page_start, page_end, section, created_at, kind
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            chunk.id if keep_ids else str(uuid.uuid4()),
                            document_id,
                            chunk.chunk_index,
                            chunk.text,
                            chunk.char_count,
                            chunk.page_start,
                            chunk.page_end,
                            chunk.section,
                            now,
                            chunk.kind,
                        )
                        for chunk in chunks
                    ],
                )
            rows = conn.execute(
                """
                SELECT * FROM document_chunks
                WHERE document_id = ?
                ORDER BY chunk_index ASC
                """,
                (document_id,),
            ).fetchall()

        return [_row_to_chunk(row) for row in rows]

    def get_by_document_if_ready(self, document_id: str) -> tuple[str, list[DocumentChunk]]:
        """Validate READY status and fetch ordered chunks in a single connection snapshot."""
        conn = self._db.connect()
        try:
            conn.execute("BEGIN")
            doc_row = conn.execute(
                "SELECT status, updated_at FROM documents WHERE id = ?",
                (document_id,),
            ).fetchone()
            if doc_row is None:
                raise DocumentNotFoundError(f"Document '{document_id}' was not found.")
            if doc_row["status"] != DocumentStatus.READY.value:
                raise DocumentNotReadyError(
                    f"Document '{document_id}' is not READY (status={doc_row['status']})."
                )
            rows = conn.execute(
                """
                SELECT * FROM document_chunks
                WHERE document_id = ?
                ORDER BY chunk_index ASC
                """,
                (document_id,),
            ).fetchall()
            return str(doc_row["updated_at"]), [_row_to_chunk(row) for row in rows]
        finally:
            conn.close()

    def get_by_document(self, document_id: str) -> list[DocumentChunk]:
        """Return persisted chunks for document_id ordered by chunk_index ASC."""
        conn = self._db.connect()
        try:
            rows = conn.execute(
                """
                SELECT * FROM document_chunks
                WHERE document_id = ?
                ORDER BY chunk_index ASC
                """,
                (document_id,),
            ).fetchall()
            return [_row_to_chunk(row) for row in rows]
        finally:
            conn.close()

    def count_by_document(self, document_id: str) -> int:
        """Return the number of persisted chunks for document_id."""
        conn = self._db.connect()
        try:
            row = conn.execute(
                "SELECT COUNT(*) FROM document_chunks WHERE document_id = ?",
                (document_id,),
            ).fetchone()
            return int(row[0]) if row else 0
        finally:
            conn.close()

    def delete_by_document(self, document_id: str) -> int:
        """Delete all chunks for document_id and return deleted row count."""
        with self._db.transaction() as conn:
            cursor = conn.execute(
                "DELETE FROM document_chunks WHERE document_id = ?",
                (document_id,),
            )
            return int(cursor.rowcount)
