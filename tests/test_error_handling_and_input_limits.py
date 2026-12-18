"""Stage 14 Batch 5: D7-02, D10-07, D12-01/02/05/07/08/09, D12-10, D13-07."""
import inspect
import sqlite3
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from research_assistant.api.app import MAX_FILES_PER_UPLOAD, create_app
from research_assistant.api.container import build_container
from research_assistant.core.config import Settings
from research_assistant.documents.models import DocumentStatus
from research_assistant.documents.processor import _clean_metadata_value
from research_assistant.search.vector_store import ChromaVectorStore
from tests.conftest import build_pdf_bytes

UI = str(Path(__file__).parents[1] / "src/research_assistant/ui/app.py")


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.delenv("API_TOKEN", raising=False)
    settings = Settings(
        app_name="t", app_env="test", log_level="ERROR", data_dir=tmp_path, db_path=tmp_path / "a.db",
        pdf_storage_dir=tmp_path / "p", chroma_persist_dir=tmp_path / "c", max_pdf_size_mb=1,
        embedding_provider="hash", llm_provider="extractive",
    )
    container = build_container(settings)
    client = TestClient(create_app(container), base_url="http://127.0.0.1:8000", client=("127.0.0.1", 5000))
    return client, container


def _upload(client, content, name="a.pdf"):
    return client.post("/documents/upload", files=[("files", (name, content, "application/pdf"))]).json()


def test_failed_and_interrupted_papers_are_not_reported_as_duplicates(api):
    client, container = api
    pdf = build_pdf_bytes(pages=["Objective: testing."], title="T")
    doc_id = _upload(client, pdf)["results"][0]["document"]["id"]
    container.doc_repo.update_status(doc_id, DocumentStatus.PROCESSING)
    create_app(container)  # restart
    assert container.doc_repo.get_by_id(doc_id).status == DocumentStatus.FAILED
    result = _upload(client, pdf)["results"][0]
    assert result["success"] is False and "Retry" in result["error"]


def test_input_limits_and_oversize(api):
    client, container = api
    assert client.post("/qa", json={"question": "x" * 4001}).status_code == 422
    assert client.post("/search", json={"query": "x" * 4001}).status_code == 422
    files = [("files", (f"{i}.pdf", b"x", "application/pdf")) for i in range(MAX_FILES_PER_UPLOAD + 1)]
    assert client.post("/documents/upload", files=files).status_code == 400
    big = b"%PDF-" + b"0" * (container.settings.max_pdf_size_bytes + 10)
    assert _upload(client, big)["failed_count"] == 1
    assert len(_clean_metadata_value("t" * 100_000)) == 500


def test_database_error_is_explained(api, monkeypatch):
    client, container = api

    def locked():
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(container.doc_service, "list_documents", locked)
    response = client.get("/documents")
    assert response.status_code == 503 and "database" in response.json()["detail"].lower()


def test_more_chunks_than_one_chroma_batch(tmp_path):
    from types import SimpleNamespace as NS

    store = ChromaVectorStore(tmp_path)
    store._get_collection()
    count = store._client.get_max_batch_size() + 5
    doc = NS(id="d", filename="f.pdf", title=None, year=None)
    chunks = [NS(id=str(i), text="t", chunk_index=i, page_start=1, page_end=1, section=None) for i in range(count)]
    assert store.upsert_chunks(doc, chunks, [[1.0, 0.0]] * count) == count
    assert store.count() == count


def _ui(monkeypatch, documents, fail=False):
    calls = []

    def request(method, url, **kwargs):
        calls.append(method)
        if url.endswith("/health"):
            body = {"version": "1", "embedding_provider": "hash", "llm_provider": "extractive"}
        elif fail and url.endswith("/pages"):
            return httpx.Response(500, json={"detail": "boom"}, request=httpx.Request(method, url))
        else:
            body = [] if url.endswith("/pages") else documents
        return httpx.Response(200, json=body, request=httpx.Request(method, url))

    monkeypatch.setattr(httpx, "request", request)
    monkeypatch.delenv("API_TOKEN", raising=False)
    monkeypatch.delenv("APP_PASSWORD", raising=False)
    return AppTest.from_file(UI, default_timeout=30).run(), calls


DOC = {"id": "d1", "title": "T", "filename": "t.pdf", "status": "ready", "page_count": 1, "index_state": "indexed"}


def test_delete_needs_confirmation(monkeypatch):
    app, calls = _ui(monkeypatch, [DOC])
    app.button(key="del_d1").click().run()
    assert "DELETE" not in calls
    app.button(key="yes_d1").click().run()
    assert "DELETE" in calls


def test_api_error_shows_message_not_traceback(monkeypatch):
    app, _ = _ui(monkeypatch, [DOC], fail=True)
    assert not app.exception
    assert any("could not be completed" in e.value for e in app.error)


def test_corrupt_pdf_fails_on_every_upload(api):
    client, _ = api
    bad = b"%PDF-1.4\nnot really a pdf"
    for _ in range(2):
        assert _upload(client, bad)["results"][0]["success"] is False


def test_model_fallbacks_are_reported(api):
    """D12-11 and D11-05: failed, or partial, model replies are never silent."""
    from tests.test_rag_service import _FakeLLM

    client, container = api
    doc_id = _upload(client, build_pdf_bytes(pages=["Objective: testing. Method: transformer."], title="T")
                     )["results"][0]["document"]["id"]
    plain = client.post("/qa", json={"question": "Which method is a transformer?"}).json()
    assert plain["has_sufficient_evidence"] and plain["warnings"] == []  # no model, no model warning
    container.rag_service._llm = _FakeLLM(fail=True)
    assert client.post(f"/summaries/{doc_id}").json()["warnings"]
    answer = client.post("/qa", json={"question": "Which method is a transformer?"}).json()
    assert answer["used_fallback_mode"] and answer["warnings"]
    container.rag_service._llm = _FakeLLM('{"method": ["a", "b"]}')
    assert "method" in client.post(f"/summaries/{doc_id}").json()["warnings"][0]


def test_health_answers_while_an_upload_is_processing(api, monkeypatch):
    """D12-01, on one event loop."""
    import asyncio
    import time

    _, container = api
    real = container.doc_service.upload_pdfs
    monkeypatch.setattr(container.doc_service, "upload_pdfs", lambda f: (time.sleep(1.5), real(f))[1])

    async def scenario():
        transport = httpx.ASGITransport(app=create_app(container), client=("127.0.0.1", 5000))
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:8000") as client:
            upload = asyncio.create_task(client.post(
                "/documents/upload", files=[("files", ("a.pdf", b"x", "application/pdf"))]))
            await asyncio.sleep(0.2)
            start = time.perf_counter()
            assert (await client.get("/health")).status_code == 200
            waited = time.perf_counter() - start
            assert not upload.done()
            await upload
            return waited

    assert asyncio.run(scenario()) < 1.0


# Stage 14 Batch 6: D13-05 and D12-11, previously changed without tests.
def test_upload_uses_a_long_timeout(monkeypatch):
    from research_assistant.ui import app as ui

    seen = {}

    def request(method, url, timeout, **kwargs):
        seen[url.rsplit("/", 1)[-1]] = timeout
        return httpx.Response(200, json={})

    monkeypatch.setattr(ui.httpx, "request", request)
    ui._api_request("POST", "/documents/upload")
    ui._api_request("GET", "/health")
    assert seen == {"upload": 900.0, "health": 120.0}
