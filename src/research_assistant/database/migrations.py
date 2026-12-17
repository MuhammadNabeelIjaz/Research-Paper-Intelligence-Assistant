"""Minimal additive schema-migration mechanism (Stage 6, step 0).

The baseline schema (version 1) is created by ``SCHEMA_SQL``. Later versions are
applied here, in order, and recorded with ``PRAGMA user_version``. Migrations are
additive only (``ALTER TABLE ... ADD COLUMN``) and idempotent, so they are safe on
fresh databases, on databases created by earlier releases, and when re-run.
"""

from __future__ import annotations

import logging
import sqlite3

logger = logging.getLogger(__name__)

# (table, column, SQL type + default) groups per target version.
_V2_COLUMNS: tuple[tuple[str, str, str], ...] = (
    # F1: ingestion quality
    ("documents", "quality_warnings", "TEXT"),  # JSON list of human-readable warnings
    ("documents", "pages_with_text", "INTEGER"),
    # F8: index state (unknown = row created before this migration; not verified)
    ("documents", "index_state", "TEXT NOT NULL DEFAULT 'unknown'"),
    ("documents", "indexed_chunk_count", "INTEGER"),
    ("documents", "index_error", "TEXT"),
    ("documents", "indexed_at", "TEXT"),
    # F3/F4: metadata provenance
    ("documents", "title_source", "TEXT"),
    ("documents", "authors_source", "TEXT"),
    ("documents", "year_source", "TEXT"),
    # F6: content fingerprints
    ("documents", "content_fingerprint", "TEXT"),
    ("documents", "shingle_sketch", "TEXT"),
    ("documents", "possible_duplicate_of", "TEXT"),
    ("documents", "duplicate_similarity", "REAL"),
    # Chunk quality: 'body' or 'references' (references are stored but never indexed)
    ("document_chunks", "kind", "TEXT NOT NULL DEFAULT 'body'"),
)

LATEST_VERSION = 2


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def get_schema_version(conn: sqlite3.Connection) -> int:
    return int(conn.execute("PRAGMA user_version").fetchone()[0])


def _migrate_to_v2(conn: sqlite3.Connection) -> None:
    for table, column, decl in _V2_COLUMNS:
        if column not in _columns(conn, table):
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_documents_fingerprint ON documents(content_fingerprint)"
    )


_MIGRATIONS = {2: _migrate_to_v2}


def apply_migrations(conn: sqlite3.Connection) -> int:
    """Apply pending migrations and return the resulting schema version."""
    current = get_schema_version(conn)
    for version in sorted(_MIGRATIONS):
        if version > current:
            logger.info("Applying database migration to schema version %d", version)
            _MIGRATIONS[version](conn)
            conn.execute(f"PRAGMA user_version = {version}")
    return get_schema_version(conn)
