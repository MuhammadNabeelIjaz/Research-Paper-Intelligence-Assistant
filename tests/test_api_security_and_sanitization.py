"""Stage 14 Batch 2 regression tests: D10-01, D10-02, D10-04, D10-09."""

import logging

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from research_assistant.api.security import allowed_hosts, install_request_guard
from research_assistant.rag.llm import create_llm_provider
from research_assistant.search.embeddings import create_embedding_provider
from research_assistant.ui.safe_text import md_safe


def test_gemini_key_is_sent_in_header_and_never_logged(monkeypatch, caplog) -> None:
    seen = []

    def fake(self, request):
        seen.append(request)
        body = {"embedding": {"values": [0.1]}, "candidates": [{"content": {"parts": [{"text": "ok"}]}}]}
        return httpx.Response(200, json=body, request=request)

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", fake)
    with caplog.at_level(logging.DEBUG):
        create_embedding_provider("gemini", api_key="FAKE-KEY-123").embed_query("x")
        create_llm_provider("gemini", api_key="FAKE-KEY-123").generate("s", "u")
    assert len(seen) == 2
    assert all(r.headers["x-goog-api-key"] == "FAKE-KEY-123" and "FAKE" not in str(r.url) for r in seen)
    assert "FAKE-KEY-123" not in caplog.text


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    install_request_guard(app, allowed_hosts("0.0.0.0", "papers.lan"))
    app.add_api_route("/x", lambda: {}, methods=["GET", "POST", "DELETE"])
    return TestClient(app, base_url="http://127.0.0.1:8000")


@pytest.mark.parametrize("host", ["127.0.0.1:8000", "localhost:8000", "[::1]:8000", "papers.lan"])
def test_allowed_hosts(client: TestClient, host: str) -> None:
    assert client.get("/x", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("host", ["evil.example", "127.0.0.1.evil.example", "0.0.0.0:8000", "[bad"])
def test_foreign_host_rejected(client: TestClient, host: str) -> None:
    assert client.get("/x", headers={"Host": host}).status_code == 400


@pytest.mark.parametrize(
    "headers",
    [{"Origin": "http://evil.example"}, {"Origin": "null"}, {"Origin": "http://127.0.0.1:9999"},
     {"Sec-Fetch-Site": "cross-site"}],
)
@pytest.mark.parametrize("method", ["post", "delete"])
def test_cross_site_writes_blocked(client: TestClient, headers: dict, method: str) -> None:
    assert getattr(client, method)("/x", headers=headers).status_code == 403


def test_local_clients_and_same_origin_still_write(client: TestClient) -> None:
    assert client.post("/x").status_code == 200
    same = {"Origin": "http://127.0.0.1:8000", "Sec-Fetch-Site": "same-origin"}
    assert client.post("/x", headers=same).status_code == 200


def test_real_app_has_the_guard(tmp_path, monkeypatch) -> None:
    from research_assistant.api.app import create_app
    from research_assistant.api.container import build_container

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("EMBEDDING_PROVIDER", "hash")
    monkeypatch.setenv("LLM_PROVIDER", "extractive")
    app = TestClient(create_app(build_container()))
    assert app.post("/documents/reindex", headers={"Origin": "http://evil.example"}).status_code == 403
    assert app.get("/documents", headers={"Host": "evil.example"}).status_code == 400


@pytest.mark.parametrize(
    "payload", ["![i](http://c.test/x.png)", "see www.c.test", "http://c.test", "bob@c.test", "<img src=x>", "`a`"]
)
def test_md_safe_leaves_no_markup(payload: str) -> None:
    out = md_safe(payload)
    assert "](" not in out and "://" not in out and "www." not in out
    assert out.replace("\\", "").replace("\u200b", "") == payload
