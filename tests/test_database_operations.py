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
    assert {"documents", "document_pages"}.issubset(tables)
    assert "idx_document_pages_document_id" in indexes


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
