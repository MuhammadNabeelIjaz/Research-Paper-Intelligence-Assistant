"""Whole workflows against a real API server process, with the Streamlit app as a client."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
import pytest
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import synthetic_corpus as corpus  # noqa: E402

UI = str(ROOT / "src" / "research_assistant" / "ui" / "app.py")


@contextmanager
def server(data_dir: Path, **extra):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(os.environ, DATA_DIR=str(data_dir), DB_PATH="", PDF_STORAGE_DIR="", CHROMA_PERSIST_DIR="",
               EMBEDDING_PROVIDER="hash", LLM_PROVIDER="extractive", LLM_API_KEY="", API_TOKEN="",
               PYTHONPATH=str(ROOT / "src")) | extra
    log = data_dir.parent / f"server-{port}.log"
    with open(log, "w") as out:
        process = subprocess.Popen([sys.executable, "-m", "uvicorn", "research_assistant.api.app:get_default_app",
                                    "--factory", "--port", str(port)], env=env, stdout=out, stderr=subprocess.STDOUT)
        url = f"http://127.0.0.1:{port}"
        try:
            for _ in range(300):
                try:
                    httpx.get(f"{url}/health", timeout=2).raise_for_status()
                    break
                except httpx.HTTPError:
                    time.sleep(0.1)
            else:
                pytest.fail(log.read_text())
            with httpx.Client(base_url=url, timeout=60) as client:
                yield client, url
        finally:
            process.terminate()
            process.wait(timeout=30)


def upload(client, name, data):
    return client.post("/documents/upload", files={"files": (name, data, "application/pdf")}).json()["results"][0]


@pytest.fixture(scope="module")
def pdfs(tmp_path_factory):
    return corpus.write_pdfs(tmp_path_factory.mktemp("pdfs"))[:2]


def test_library_lifecycle_errors_and_restart(tmp_path, pdfs):
    data = tmp_path / "data"
    with server(data) as (client, _):
        first = upload(client, pdfs[0].name, pdfs[0].read_bytes())
        second = upload(client, pdfs[1].name, pdfs[1].read_bytes())
        assert first["success"] and second["success"]
        assert upload(client, "again.pdf", pdfs[0].read_bytes())["is_duplicate"]
        assert not upload(client, "broken.pdf", b"%PDF-1.7 not really")["success"]
        assert not upload(client, "notes.pdf", b"plain text")["success"]
        assert client.post("/search", json={"query": "   "}).status_code in (400, 422)
        assert client.post("/compare", json={"document_ids": [first["document"]["id"]]}).status_code in (400, 422)
        assert client.post("/summaries/does-not-exist").status_code == 404
        assert client.get("/documents/does-not-exist").status_code == 404
    with server(data) as (client, _):  # restart: library and index persist
        assert len(client.get("/documents").json()) == 2
        hits = client.post("/search", json={"query": "CoreScan drill core photographs"}).json()["results"]
        assert hits and hits[0]["document_id"] == first["document"]["id"]
        assert client.delete(f"/documents/{first['document']['id']}").status_code == 200
        hits = client.post("/search", json={"query": "CoreScan drill core photographs"}).json()["results"]
        assert all(h["document_id"] != first["document"]["id"] for h in hits)


def test_unreachable_llm_falls_back_to_extractive(tmp_path, pdfs):
    extra = {"LLM_PROVIDER": "groq", "LLM_API_KEY": "not-a-real-key", "LLM_BASE_URL": "http://127.0.0.1:9"}
    with server(tmp_path / "data", **extra) as (client, _):
        upload(client, pdfs[0].name, pdfs[0].read_bytes())
        reply = client.post("/qa", json={"question": "How many photographs are in the CoreScan corpus?"}).json()
    assert reply["used_fallback_mode"] and "18,450" in reply["answer"] and reply["citations"]


def test_streamlit_search_ask_summarise_and_compare(tmp_path, monkeypatch, pdfs):
    with server(tmp_path / "data") as (client, url):
        for path in pdfs:
            assert upload(client, path.name, path.read_bytes())["success"]
        monkeypatch.setenv("API_BASE_URL", url)
        monkeypatch.setenv("API_TOKEN", "")
        monkeypatch.setenv("UI_PASSWORD", "")
        app = AppTest.from_string(
            f"import runpy\nrunpy.run_path({UI!r}, run_name='__main__')", default_timeout=90).run()
        assert not app.exception and not app.error

        def click(label):
            next(b for b in app.button if b.label == label).click().run()
            assert not app.exception and not app.error, [e.value for e in app.error]

        app.text_input[0].input("drill core fractures")
        click("Search")
        assert any("CoreScan" in t.value or "fracture" in t.value.lower() for t in app.text)
        app.text_area[0].input("How many photographs are in the CoreScan corpus?")
        click("Ask")
        assert any("18,450" in t.value for t in app.text)
        click("Generate Summary")
        assert any("Research Problem" in m.value for m in app.markdown)
        picker = next(m for m in app.multiselect if m.label == "Select at least 2 papers")
        ids = [d["id"] for d in client.get("/documents").json()]
        picker.set_value(ids).run()
        click("Compare Papers")
        assert len(app.table) == 1
