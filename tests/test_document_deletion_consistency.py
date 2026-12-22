"""Stage 14 Batch 10 regression tests: D14-01 (delete must not leave vectors behind)."""

import threading
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from research_assistant.api.app import create_app
from research_assistant.api.container import build_container
from research_assistant.core.config import Settings
from research_assistant.search.embeddings import HashEmbeddingProvider
from research_assistant.search.exceptions import VectorStoreError

from tests.conftest import build_pdf_bytes


class _Gated(HashEmbeddingProvider):
    """Pauses inside embedding when armed, to hold an indexing request open."""

    armed = False

    def __init__(self) -> None:
        super().__init__(64)
        self.started = threading.Event()
        self.release = threading.Event()

    def embed_documents(self, texts):
        if self.armed:
            self.started.set()
            assert self.release.wait(10)
        return super().embed_documents(texts)


@pytest.fixture
def app_env(tmp_path: Path):
    settings = Settings(
        app_name="t",
        app_env="test",
        log_level="INFO",
        data_dir=tmp_path,
        db_path=tmp_path / "db.sqlite",
        pdf_storage_dir=tmp_path / "pdfs",
        max_pdf_size_mb=10,
        chroma_persist_dir=tmp_path / "chroma",
        embedding_provider="hash",
        llm_provider="extractive",
    )
    emb = _Gated()
    container = build_container(settings, embedding_provider=emb)
    client = TestClient(create_app(container), raise_server_exceptions=False)
    pdf = build_pdf_bytes(["Tidal gauges measure harbour water levels accurately."])
    res = client.post("/documents/upload", files=[("files", ("a.pdf", pdf, "application/pdf"))])
    doc_id = res.json()["results"][0]["document"]["id"]
    assert container.vector_store.count_by_document(doc_id) > 0
    return client, container, emb, doc_id, tmp_path


def _assert_gone(container, doc_id, tmp_path) -> None:
    assert container.doc_repo.get_by_id(doc_id) is None
    assert container.vector_store.count_by_document(doc_id) == 0
    assert not list((tmp_path / "pdfs").glob("*.pdf"))


def test_failed_vector_delete_keeps_paper_and_retry_works(app_env, monkeypatch) -> None:
    client, container, _, doc_id, tmp_path = app_env
    before = container.vector_store.count_by_document(doc_id)

    def _fail(document_id):
        raise VectorStoreError("Failed to delete document vectors from ChromaDB.")

    with monkeypatch.context() as m:
        m.setattr(container.vector_store, "delete_by_document", _fail)
        assert client.delete(f"/documents/{doc_id}").status_code == 500
    assert container.doc_repo.get_by_id(doc_id) is not None
    assert container.vector_store.count_by_document(doc_id) == before
    assert len(list((tmp_path / "pdfs").glob("*.pdf"))) == 1
    assert client.delete(f"/documents/{doc_id}").status_code == 200
    _assert_gone(container, doc_id, tmp_path)


def test_failed_record_delete_is_reported_and_retry_works(app_env, monkeypatch) -> None:
    client, container, _, doc_id, tmp_path = app_env

    def _fail(document_id):
        raise RuntimeError("database write failed")

    with monkeypatch.context() as m:
        m.setattr(container.doc_repo, "delete_document", _fail)
        assert client.delete(f"/documents/{doc_id}").status_code == 500
    doc = container.doc_repo.get_by_id(doc_id)
    assert container.search_service.effective_index_state(doc) == "index_missing"
    assert client.delete(f"/documents/{doc_id}").status_code == 200
    _assert_gone(container, doc_id, tmp_path)


def test_delete_during_indexing_leaves_no_vectors(app_env) -> None:
    client, container, emb, doc_id, tmp_path = app_env
    emb.armed = True
    codes = {}
    index = threading.Thread(
        target=lambda: codes.update(index=client.post(f"/documents/{doc_id}/index?force=true").status_code)
    )
    delete = threading.Thread(target=lambda: codes.update(delete=client.delete(f"/documents/{doc_id}").status_code))
    index.start()
    assert emb.started.wait(10)
    delete.start()
    delete.join(1.0)
    emb.release.set()
    index.join(10)
    delete.join(10)
    assert codes == {"index": 200, "delete": 200}
    _assert_gone(container, doc_id, tmp_path)


def test_unknown_id_is_404_and_leaves_vector_store_alone(app_env, monkeypatch) -> None:
    client, container, _, doc_id, _ = app_env
    calls = []
    monkeypatch.setattr(container.vector_store, "delete_by_document", calls.append)
    assert client.delete("/documents/no-such-id").status_code == 404
    assert calls == []
