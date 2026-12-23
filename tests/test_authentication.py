"""Stage 14 D10-03 regression tests: API token, UI password, session rules."""

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from research_assistant.api.app import create_app
from research_assistant.api.auth import PUBLIC_PATHS
from research_assistant.api.container import build_container
from research_assistant.ui.auth import LOCK_SECONDS, MAX_FAILURES, LoginThrottle, config_problem

TOKEN = "test-token-0123456789abcdef"
PASSWORD = "correct-horse-battery"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
UI = str(Path(__file__).parents[1] / "src/research_assistant/ui/app.py")


def make_app(tmp_path, monkeypatch, token: str):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("EMBEDDING_PROVIDER", "hash")
    monkeypatch.setenv("LLM_PROVIDER", "extractive")
    monkeypatch.setenv("API_TOKEN", token)
    return create_app(build_container())


def operations(app):
    for path, methods in app.openapi()["paths"].items():
        if path not in PUBLIC_PATHS:
            for method in methods:
                yield method.upper(), path.replace("{document_id}", "some-id")


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer wrong-token-000000000"}, {"Authorization": TOKEN},
     {"Authorization": f"Basic {TOKEN}"}, {"Authorization": "Bearer "}, {"Authorization": f"Bearer {TOKEN}x"}],
)
def test_every_operation_rejects_bad_credentials(tmp_path, monkeypatch, headers) -> None:
    app = make_app(tmp_path, monkeypatch, TOKEN)
    client = TestClient(app)
    found = list(operations(app))
    assert len(found) >= 10  # guards against an empty route list making this test vacuous
    for method, path in found:
        assert client.request(method, path, headers=headers).status_code == 401, (method, path)


def test_token_allows_the_full_workflow(tmp_path, monkeypatch, sample_auth_pdf) -> None:
    client = TestClient(make_app(tmp_path, monkeypatch, TOKEN), client=("192.0.2.10", 5000))
    files = [("files", ("a.pdf", sample_auth_pdf))]
    assert client.post("/documents/upload", files=files).status_code == 401
    assert client.get("/documents", headers=AUTH).json() == []  # the rejected upload stored nothing
    up = client.post("/documents/upload", files=files, headers=AUTH).json()
    doc_id = up["results"][0]["document"]["id"]
    assert client.post("/search", json={"query": "tidal"}, headers=AUTH).json()["results"]
    assert client.delete(f"/documents/{doc_id}").status_code == 401
    assert client.delete(f"/documents/{doc_id}", headers=AUTH).status_code == 200


@pytest.fixture
def sample_auth_pdf() -> bytes:
    import pymupdf

    doc = pymupdf.open()
    doc.new_page().insert_text((72, 100), "Tidal gauges measure harbour water levels.")
    return doc.tobytes()


def test_public_paths_and_cross_site_rules_still_apply(tmp_path, monkeypatch) -> None:
    client = TestClient(make_app(tmp_path, monkeypatch, TOKEN))
    assert client.get("/health").status_code == 200 and client.get("/openapi.json").status_code == 200
    evil = {**AUTH, "Origin": "http://evil.example"}
    assert client.post("/documents/reindex", headers=evil).status_code == 403
    assert client.get("/documents", headers={**AUTH, "Host": "evil.example"}).status_code == 400


@pytest.mark.parametrize("address,status", [("127.0.0.1", 200), ("::1", 200), ("::ffff:127.0.0.1", 200),
                                             ("192.0.2.10", 403), ("10.0.0.5", 403), ("unknown", 403)])
def test_without_token_only_this_computer(tmp_path, monkeypatch, address, status) -> None:
    client = TestClient(make_app(tmp_path, monkeypatch, ""), client=(address, 5000))
    assert client.get("/documents", headers={"X-Forwarded-For": "127.0.0.1"}).status_code == status


@pytest.mark.parametrize("token", ["short", "has space 0123456789", "é" * 20])
def test_weak_token_stops_startup(tmp_path, monkeypatch, token) -> None:
    with pytest.raises(ValueError, match="API_TOKEN"):
        make_app(tmp_path, monkeypatch, token)


def test_throttle_locks_and_recovers() -> None:
    throttle = LoginThrottle()
    results = [throttle.attempt("no", PASSWORD, 0.0) for _ in range(MAX_FAILURES)]
    assert results[-1] == "locked" and results[:-1] == ["wrong"] * (MAX_FAILURES - 1)
    assert throttle.attempt(PASSWORD, PASSWORD, 1.0) == "locked"
    assert throttle.attempt(PASSWORD, PASSWORD, LOCK_SECONDS + 1.0) == "ok"


@pytest.mark.parametrize("password,token,address,ok", [
    ("", "", "127.0.0.1", True), ("", "", None, False), ("", "", "0.0.0.0", False),
    ("", TOKEN, "127.0.0.1", False), ("short", "", "127.0.0.1", False), (PASSWORD, TOKEN, "0.0.0.0", True),
])
def test_ui_start_rules(password, token, address, ok) -> None:
    assert (config_problem(password, token, address) is None) is ok


@pytest.fixture
def ui(monkeypatch):
    """The real UI script with a fake API that records every call."""
    import streamlit as st

    st.cache_resource.clear()
    calls = []

    def fake(method, url, **kwargs):
        calls.append((method, url, kwargs.get("headers")))
        body = {"version": "t", "embedding_provider": "hash", "llm_provider": "x"} if url.endswith("/health") else []
        return httpx.Response(200, json=body, request=httpx.Request(method, url))

    monkeypatch.setattr(httpx, "request", fake)
    monkeypatch.setenv("UI_PASSWORD", PASSWORD)
    monkeypatch.setenv("API_TOKEN", TOKEN)
    return AppTest.from_file(UI, default_timeout=30).run(), calls


def login(app, password):
    app.text_input[0].input(password)
    app.button[0].click()
    return app.run()


def test_ui_blocks_until_correct_password(ui) -> None:
    app, calls = ui
    assert not calls and not app.tabs
    login(app, "wrong password")
    assert not calls and app.error[0].value == "Wrong password."
    login(app, PASSWORD)
    assert app.tabs and calls and all(c[2] == {"Authorization": f"Bearer {TOKEN}"} for c in calls)
    state = str(app.session_state["auth"]) + "".join(str(t.value) for t in app.text_input)
    assert PASSWORD not in state and TOKEN not in state


def test_ui_logout_expiry_and_password_change_end_the_session(ui, monkeypatch) -> None:
    app, calls = ui
    login(app, PASSWORD)
    next(b for b in app.button if b.label == "Log out").click()
    app.run()
    assert not app.tabs
    login(app, PASSWORD)
    app.session_state["auth"]["seen"] -= 31 * 60
    calls.clear()
    app.run()
    assert not app.tabs and not calls
    login(app, PASSWORD)
    monkeypatch.setenv("UI_PASSWORD", "another-long-password")
    calls.clear()
    app.run()
    assert not app.tabs and not calls
