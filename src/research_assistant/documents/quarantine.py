"""Quarantine for rejected uploads (D13-12).

Files live outside the PDF storage directory, under random names, and have no database row, so the
library, indexing, search and RAG cannot reach them. Nothing here expires or evicts: an entry is
removed only by an explicit delete, or by a retry that puts the same bytes into the library.
"""

from __future__ import annotations

import json
import logging
import os
import re
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path

from research_assistant.documents.exceptions import DocumentNotFoundError

logger = logging.getLogger(__name__)

_ID_RE = re.compile(r"[0-9a-f]{32}")


@dataclass(frozen=True)
class QuarantineEntry:
    id: str
    filename: str  # as supplied; shown to the user, never used as a path
    sha256: str
    size_bytes: int
    reason: str
    retryable: bool
    rejected_at: str


class Quarantine:
    def __init__(self, directory: Path, max_bytes: int, max_files: int) -> None:
        self._dir = directory
        self.max_bytes = max_bytes
        self.max_files = max_files

    def _path(self, entry_id: str, suffix: str) -> Path:
        if not _ID_RE.fullmatch(entry_id):
            raise DocumentNotFoundError("Quarantined file was not found.")
        path = self._dir / f"{entry_id}{suffix}"
        if path.is_symlink():
            raise DocumentNotFoundError("Quarantined file was not found.")
        return path

    def _read_meta(self, entry_id: str) -> QuarantineEntry:
        data = self._path(entry_id, ".bin")
        if not data.is_file():
            raise DocumentNotFoundError("Quarantined file was not found.")
        try:
            meta = json.loads(self._path(entry_id, ".json").read_text(encoding="utf-8"))
            return QuarantineEntry(**{**meta, "id": entry_id})
        except (OSError, ValueError, TypeError):
            # Details lost (interrupted write): still listed, so that the user can delete it.
            return QuarantineEntry(entry_id, "unknown", "", data.stat().st_size, "Details unavailable.", False, "")

    def list(self) -> list[QuarantineEntry]:
        if not self._dir.is_dir():
            return []
        ids = [p.stem for p in self._dir.glob("*.bin") if _ID_RE.fullmatch(p.stem) and not p.is_symlink()]
        found = []
        for entry_id in ids:
            try:
                found.append(self._read_meta(entry_id))
            except DocumentNotFoundError:  # deleted while listing
                continue
        return sorted(found, key=lambda e: (e.rejected_at, e.id))

    def get(self, entry_id: str) -> QuarantineEntry:
        return self._read_meta(entry_id)

    def read(self, entry_id: str) -> bytes:
        self._read_meta(entry_id)
        return self._path(entry_id, ".bin").read_bytes()

    def usage_bytes(self) -> int:
        return sum(e.size_bytes for e in self.list())

    def _write(self, path: Path, data: bytes) -> None:
        temp = path.with_name(path.name + ".tmp")
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(temp, path)

    def add(self, filename: str, content: bytes, sha256: str, reason: str, retryable: bool) -> str:
        """Keep a rejected file. Returns a sentence telling the user what happened to it."""
        entries = self.list()
        existing = next((e for e in entries if e.sha256 == sha256), None)
        if existing is None and (
            len(entries) >= self.max_files or sum(e.size_bytes for e in entries) + len(content) > self.max_bytes
        ):
            logger.warning("Quarantine is full; rejected upload was not kept.")
            return (
                "The file was NOT kept: quarantine is full. Delete quarantined files "
                "and upload it again to keep a copy."
            )
        entry = QuarantineEntry(
            id=existing.id if existing else uuid.uuid4().hex,
            filename=filename[:255],
            sha256=sha256,
            size_bytes=len(content),
            reason=reason[:500],
            retryable=retryable,
            rejected_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        )
        self._dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        if existing is None:
            self._write(self._path(entry.id, ".bin"), content)
        self._write(self._path(entry.id, ".json"), json.dumps(asdict(entry)).encode("utf-8"))
        return "The file is kept in quarantine."

    def delete(self, entry_id: str) -> None:
        self._read_meta(entry_id)
        self._path(entry_id, ".bin").unlink()
        self._path(entry_id, ".json").unlink(missing_ok=True)
