"""Stage 14 Batch 6: D12-05, D10-10, D10-12, D10-13, D10-14."""
import sqlite3
from pathlib import Path

import pytest

from research_assistant.documents.exceptions import InvalidPDFError
from research_assistant.documents.processor import extract_pdf_content
from research_assistant.rag.exceptions import LLMProviderError
from tests.conftest import build_pdf_bytes
from tests.test_rag_service import _setup
from tests.test_error_handling_and_input_limits import api  # noqa: F401  (fixture)


def test_health_reports_a_broken_database(api, monkeypatch):  # noqa: F811
    client, container = api
    assert client.get("/health").status_code == 200

    def broken(*args):
        raise sqlite3.DatabaseError("file is not a database")

    monkeypatch.setattr(container.doc_repo, "get_by_id", broken)
    assert client.get("/health").status_code == 503


def test_index_error_hides_internal_details(tmp_path, monkeypatch):
    docs, search, _ = _setup(tmp_path)
    doc = docs.upload_pdf("a.pdf", build_pdf_bytes(pages=["Graph learning results."], title="A")).document

    def fail(*args):
        raise OSError("/secret/path/chroma.sqlite3 unreadable")

    monkeypatch.setattr(search._store, "upsert_chunks", fail)
    with pytest.raises(OSError):
        search.index_document(doc.id)
    stored = docs.get_document(doc.id).index_error
    assert "secret" not in stored and "internal error" in stored


def test_page_limit(tmp_path, monkeypatch):
    path = tmp_path / "three.pdf"
    path.write_bytes(build_pdf_bytes(pages=["one", "two", "three"], title="T"))
    monkeypatch.setenv("MAX_PDF_PAGES", "2")
    with pytest.raises(InvalidPDFError, match="limit is 2"):
        extract_pdf_content(path)


def test_failed_model_is_not_named_as_the_answerer(tmp_path):
    class Failing:
        name = "groq:test"

        def generate(self, system_prompt, user_prompt):
            raise LLMProviderError("down")

    docs, search, rag = _setup(tmp_path, llm=Failing())
    doc = docs.upload_pdf("a.pdf", build_pdf_bytes(pages=["We study graph learning."], title="A")).document
    search.index_document(doc.id)
    answer = rag.answer_question("What is studied about graph learning?")
    assert answer.provider == "extractive-fallback" and answer.warnings


def test_usage_metrics_are_off():
    config = (Path(__file__).parents[1] / ".streamlit" / "config.toml").read_text()
    assert "gatherUsageStats = false" in config
