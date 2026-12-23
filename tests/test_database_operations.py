"""Tests for SQLite database initialization, CRUD, and cascade deletion."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from research_assistant.database import DatabaseManager
from research_assistant.documents.models import (
    DocumentStatus,
    ExtractedPage,
    ExtractionResult,
)
from research_assistant.documents.repository import DocumentRepository


def test_schema_and_foreign_keys_enabled(tmp_path: Path) -> None:
    """Verify tables are created and PRAGMA foreign_keys is enabled per connection."""
    db = DatabaseManager(tmp_path / "test.db")
    db.initialize()

    conn = db.connect()
    try:
        fk_enabled = conn.execute("PRAGMA foreign_keys;").fetchone()[0]
        tables = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table';"
            ).fetchall()
        }
        indexes = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='index';"
            ).fetchall()
        }
    finally:
        conn.close()

    assert fk_enabled == 1
    assert {"documents", "document_pages", "document_chunks"}.issubset(tables)
    assert "idx_document_chunks_document_id" in indexes


def test_repository_crud_and_cascade_delete(tmp_path: Path) -> None:
    """Verify create, read, update, save_extraction, and cascade delete."""
    db = DatabaseManager(tmp_path / "test.db")
    db.initialize()
    repo = DocumentRepository(db)

    created = repo.create_document(
        doc_id="doc-1",
        filename="paper.pdf",
        file_path=str(tmp_path / "paper.pdf"),
        sha256="abc123",
        file_size_bytes=1024,
    )
    assert created.status == DocumentStatus.PENDING
    assert repo.get_by_id("doc-1") == created
    assert repo.get_by_sha256("abc123") == created
    assert len(repo.list_all()) == 1

    extraction = ExtractionResult(
        page_count=2,
        title="Test Paper",
        authors="Jane Doe",
        year=2025,
        pages=[
            ExtractedPage(page_number=1, text="Page 1 text", section_headings=["Introduction"]),
            ExtractedPage(page_number=2, text="Page 2 text", section_headings=[]),
        ],
    )
    updated = repo.save_extraction("doc-1", extraction)
    assert updated.status == DocumentStatus.READY
    assert updated.page_count == 2
    assert updated.title == "Test Paper"
    assert updated.authors == "Jane Doe"
    assert updated.year == 2025

    pages = repo.get_pages("doc-1")
    assert [p.page_number for p in pages] == [1, 2]
    assert pages[0].section_headings == ["Introduction"]

    # Deleting the document must cascade-delete its pages.
    assert repo.delete_document("doc-1") is True
    assert repo.get_by_id("doc-1") is None
    assert repo.get_pages("doc-1") == []


def test_unique_sha256_constraint(tmp_path: Path) -> None:
    """Verify database enforces unique sha256 on documents."""
    db = DatabaseManager(tmp_path / "test.db")
    db.initialize()
    repo = DocumentRepository(db)

    repo.create_document(
        doc_id="doc-1",
        filename="a.pdf",
        file_path=str(tmp_path / "a.pdf"),
        sha256="samehash",
        file_size_bytes=100,
    )
    with pytest.raises(sqlite3.IntegrityError):
        repo.create_document(
            doc_id="doc-2",
            filename="b.pdf",
            file_path=str(tmp_path / "b.pdf"),
            sha256="samehash",
            file_size_bytes=100,
        )


def test_document_chunks_unique_constraint_and_cascade_delete(tmp_path: Path) -> None:
    """Verify document_chunks enforces UNIQUE(document_id, chunk_index) and cascades on delete."""
    db = DatabaseManager(tmp_path / "test.db")
    db.initialize()
    repo = DocumentRepository(db)

    repo.create_document(
        doc_id="doc-1",
        filename="paper.pdf",
        file_path=str(tmp_path / "paper.pdf"),
        sha256="hash1",
        file_size_bytes=200,
    )

    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO document_chunks (
                id, document_id, chunk_index, text, char_count,
                page_start, page_end, section, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("chunk-1", "doc-1", 0, "Chunk zero text", 15, 1, 1, "Intro", "2026-12-14T00:00:00Z"),
        )

    with pytest.raises(sqlite3.IntegrityError):
        with db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO document_chunks (
                    id, document_id, chunk_index, text, char_count,
                    page_start, page_end, section, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("chunk-dup", "doc-1", 0, "Duplicate index", 15, 1, 1, "Intro", "2026-12-14T00:00:00Z"),
            )

    assert repo.delete_document("doc-1") is True
    conn = db.connect()
    try:
        remaining = conn.execute("SELECT COUNT(*) FROM document_chunks WHERE document_id = ?", ("doc-1",)).fetchone()[0]
    finally:
        conn.close()
    assert remaining == 0


def test_initialize_preserves_existing_phase1_database(tmp_path: Path) -> None:
    """Verify initialize() adds document_chunks without disturbing existing Phase 1/2 rows."""
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.executescript(
        """
        CREATE TABLE documents (
            id TEXT PRIMARY KEY,
            filename TEXT NOT NULL,
            file_path TEXT NOT NULL,
            sha256 TEXT NOT NULL UNIQUE,
            file_size_bytes INTEGER NOT NULL,
            page_count INTEGER,
            title TEXT,
            authors TEXT,
            year INTEGER,
            status TEXT NOT NULL,
            error_message TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE document_pages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            document_id TEXT NOT NULL,
            page_number INTEGER NOT NULL,
            text TEXT NOT NULL,
            section_headings TEXT
        );
        INSERT INTO documents VALUES (
            'legacy-doc', 'old.pdf', '/tmp/old.pdf', 'oldhash', 500,
            1, 'Legacy Title', NULL, NULL, 'ready', NULL,
            '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z'
        );
        """
    )
    conn.commit()
    conn.close()

    db = DatabaseManager(db_path)
    db.initialize()
    repo = DocumentRepository(db)

    existing = repo.get_by_id("legacy-doc")
    assert existing is not None
    assert existing.title == "Legacy Title"

    conn = db.connect()
    try:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table';").fetchall()
        }
    finally:
        conn.close()
    assert "document_chunks" in tables


def test_save_extraction_invalidates_stale_chunks(tmp_path: Path) -> None:
    """Verify save_extraction atomically deletes stale chunks when pages are replaced."""
    db = DatabaseManager(tmp_path / "test.db")
    db.initialize()
    repo = DocumentRepository(db)

    repo.create_document(
        doc_id="doc-1",
        filename="paper.pdf",
        file_path=str(tmp_path / "paper.pdf"),
        sha256="hash1",
        file_size_bytes=200,
    )
    repo.save_extraction(
        "doc-1",
        ExtractionResult(
            page_count=1,
            title="Old Title",
            authors=None,
            year=None,
            pages=[ExtractedPage(page_number=1, text="Old text", section_headings=[])],
        ),
    )

    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO document_chunks (
                id, document_id, chunk_index, text, char_count,
                page_start, page_end, section, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("stale-chunk", "doc-1", 0, "Old text", 8, 1, 1, None, "2026-12-14T00:00:00Z"),
        )

    updated = repo.save_extraction(
        "doc-1",
        ExtractionResult(
            page_count=1,
            title="New Title",
            authors=None,
            year=None,
            pages=[ExtractedPage(page_number=1, text="Updated text", section_headings=[])],
        ),
    )

    assert updated.status == DocumentStatus.READY
    assert updated.title == "New Title"
    assert [p.text for p in repo.get_pages("doc-1")] == ["Updated text"]

    conn = db.connect()
    try:
        chunk_count = conn.execute("SELECT COUNT(*) FROM document_chunks WHERE document_id = ?", ("doc-1",)).fetchone()[0]
    finally:
        conn.close()
    assert chunk_count == 0


def test_save_extraction_rollback_preserves_existing_pages_and_chunks(tmp_path: Path) -> None:
    """Verify failed save_extraction transaction rolls back and preserves old pages and chunks."""
    db = DatabaseManager(tmp_path / "test.db")
    db.initialize()
    repo = DocumentRepository(db)

    repo.create_document(
        doc_id="doc-1",
        filename="paper.pdf",
        file_path=str(tmp_path / "paper.pdf"),
        sha256="hash1",
        file_size_bytes=200,
    )
    repo.save_extraction(
        "doc-1",
        ExtractionResult(
            page_count=1,
            title="Original",
            authors=None,
            year=None,
            pages=[ExtractedPage(page_number=1, text="Original page", section_headings=[])],
        ),
    )
    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO document_chunks (
                id, document_id, chunk_index, text, char_count,
                page_start, page_end, section, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            ("chunk-keep", "doc-1", 0, "Original chunk", 14, 1, 1, None, "2026-12-14T00:00:00Z"),
        )

    # Trigger an IntegrityError mid-transaction (after DELETEs) via None page_number.
    bad_result = ExtractionResult(
        page_count=1,
        title="Broken",
        authors=None,
        year=None,
        pages=[ExtractedPage(page_number=None, text="Should roll back", section_headings=[])],  # type: ignore[arg-type]
    )
    with pytest.raises(sqlite3.IntegrityError):
        repo.save_extraction("doc-1", bad_result)

    assert [p.text for p in repo.get_pages("doc-1")] == ["Original page"]
    conn = db.connect()
    try:
        chunks = conn.execute("SELECT text FROM document_chunks WHERE document_id = ?", ("doc-1",)).fetchall()
    finally:
        conn.close()
    assert [row[0] for row in chunks] == ["Original chunk"]


def test_immediate_transaction_acquires_write_lock_and_preserves_deferred(tmp_path: Path) -> None:
    """Verify immediate=True acquires write lock immediately while default deferred still works."""
    db_path = tmp_path / "lock.db"
    db = DatabaseManager(db_path)
    db.initialize()

    # Default deferred transaction still commits normally.
    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO documents (
                id, filename, file_path, sha256, file_size_bytes,
                status, created_at, updated_at
            ) VALUES ('d1', 'a.pdf', '/tmp/a.pdf', 'h1', 10, 'ready', '2026-01-01', '2026-01-01')
            """
        )

    # Holding an immediate transaction blocks another connection's BEGIN IMMEDIATE.
    with db.transaction(immediate=True):
        other = sqlite3.connect(db_path, timeout=0.05)
        try:
            with pytest.raises(sqlite3.OperationalError, match="locked"):
                other.execute("BEGIN IMMEDIATE")
        finally:
            other.close()
