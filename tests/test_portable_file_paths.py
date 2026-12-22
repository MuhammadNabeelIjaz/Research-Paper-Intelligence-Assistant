"""Stage 14 Batch 17 regressions (D14-03): stored PDF paths after the data folder is moved or copied."""

import shutil
from pathlib import Path

import pytest

from tests.conftest import build_pdf_bytes
from research_assistant.documents.models import DocumentStatus
from research_assistant.documents.repository import DocumentRepository
from research_assistant.documents.service import DocumentService
from research_assistant.database.connection import DatabaseManager


def _service(data: Path) -> DocumentService:
    return DocumentService(DocumentRepository(DatabaseManager(data / "db.sqlite")), data / "pdfs", 5_000_000)


@pytest.fixture
def library(tmp_path: Path):
    old = tmp_path / "old"
    old.mkdir()
    DatabaseManager(old / "db.sqlite").initialize()
    doc = _service(old).upload_pdf("paper.pdf", build_pdf_bytes(["Some real text about tides."])).document
    return tmp_path, old, doc.id


@pytest.mark.parametrize("action", ["retry_processing", "refresh_metadata"])
def test_moved_library_still_finds_its_pdf(library, action: str) -> None:
    root, old, doc_id = library
    new = old.rename(root / "new")

    document = getattr(_service(new), action)(doc_id)

    assert document.status == DocumentStatus.READY


def test_delete_in_a_copied_library_keeps_the_original_pdf(library) -> None:
    root, old, doc_id = library
    new = Path(shutil.copytree(old, root / "copy"))
    original = next((old / "pdfs").glob("*.pdf"))

    _service(new).delete_document(doc_id)

    assert original.is_file()
    assert not list((new / "pdfs").glob("*.pdf"))


def test_windows_style_recorded_path_is_resolved(library) -> None:
    root, old, doc_id = library
    service = _service(old)
    name = next((old / "pdfs").glob("*.pdf")).name
    with service._repo._db.transaction() as conn:
        conn.execute("UPDATE documents SET file_path=? WHERE id=?", (rf"H:\gone\data\pdfs\{name}", doc_id))

    assert service.retry_processing(doc_id).status == DocumentStatus.READY
