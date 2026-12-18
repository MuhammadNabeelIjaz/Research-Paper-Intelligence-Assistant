"""Stage 14 Batch 9 regression tests."""
import pymupdf
import pytest
from fastapi.testclient import TestClient

from research_assistant.api.app import create_app
from research_assistant.api.container import build_container
from research_assistant.core.config import Settings
from research_assistant.documents.processor import extract_pdf_content
from research_assistant.rag.service import _excerpt

CORRUPT = b"%PDF-1.7\njunk about tidal gauges"


def _pdf(body: str, pages: int = 1) -> bytes:
    doc = pymupdf.open()
    for i in range(pages):
        doc.new_page().insert_textbox((72, 72, 520, 700), f"{body} Part {i}.")
    return doc.tobytes()


def _make(tmp_path, monkeypatch, token="", **env):
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("API_TOKEN", token)
    container = build_container(Settings(
        app_name="t", app_env="test", log_level="CRITICAL", data_dir=tmp_path, db_path=tmp_path / "a.db",
        pdf_storage_dir=tmp_path / "pdfs", chroma_persist_dir=tmp_path / "c", max_pdf_size_mb=1,
        embedding_provider="hash", llm_provider="extractive",
    ))
    client = TestClient(create_app(container), base_url="http://127.0.0.1:8000", client=("127.0.0.1", 5000))
    return client


def _upload(client, name, content):
    return client.post("/documents/upload", files=[("files", (name, content, "application/pdf"))]).json()["results"][0]


def _entries(client):
    return client.get("/quarantine").json()["entries"]


def test_rejected_upload_is_isolated(tmp_path, monkeypatch):
    client = _make(tmp_path, monkeypatch)
    item = _upload(client, "bad.pdf", CORRUPT)
    assert not item["success"] and "kept in quarantine" in item["error"]
    assert client.get("/documents").json() == []
    assert list((tmp_path / "pdfs").glob("*")) == []
    assert [p.read_bytes() for p in (tmp_path / "quarantine").glob("*.bin")] == [CORRUPT]
    assert client.post("/search", json={"query": "tidal gauges"}).json()["results"] == []
    assert client.post("/qa", json={"question": "What about tidal gauges?"}).json()["citations"] == []
    client.post("/documents/reindex")
    assert client.get("/documents").json() == []


def test_unsafe_names_never_become_paths(tmp_path, monkeypatch):
    client = _make(tmp_path, monkeypatch)
    _upload(client, "../../evil.pdf", b"PK\x03\x04 not a pdf")
    entry = _entries(client)[0]
    assert not entry["retryable"]
    assert [p.name for p in (tmp_path / "quarantine").iterdir() if p.suffix == ".bin"] == [entry["id"] + ".bin"]
    assert not list(tmp_path.parent.glob("evil*"))
    for bad in ("..%2F..%2Fa.db", "a.db", "0" * 32):
        assert client.delete(f"/quarantine/{bad}").status_code == 404
    assert (tmp_path / "a.db").exists()


def test_same_file_is_kept_once_and_delete_is_explicit(tmp_path, monkeypatch):
    client = _make(tmp_path, monkeypatch)
    _upload(client, "bad.pdf", CORRUPT)
    _upload(client, "bad.pdf", CORRUPT)
    (entry,) = _entries(client)
    assert client.delete(f"/quarantine/{entry['id']}").json()["status"] == "deleted"
    assert _entries(client) == [] and not list((tmp_path / "quarantine").glob("*.bin"))


def test_retry_restores_after_the_cause_is_removed(tmp_path, monkeypatch):
    client = _make(tmp_path, monkeypatch, MAX_PDF_PAGES="1")
    _upload(client, "two.pdf", _pdf("Calibration of tidal gauges.", pages=2))
    (entry,) = _entries(client)
    again = client.post(f"/quarantine/{entry['id']}/retry").json()
    assert again["status"] == "rejected" and len(_entries(client)) == 1
    monkeypatch.setenv("MAX_PDF_PAGES", "10")
    restored = client.post(f"/quarantine/{entry['id']}/retry").json()
    assert restored["status"] == "restored"
    assert _entries(client) == []
    assert [d["status"] for d in client.get("/documents").json()] == ["ready"]
    assert client.post("/search", json={"query": "tidal gauges"}).json()["results"]


@pytest.mark.parametrize("env", [{"QUARANTINE_MAX_FILES": "1"}, {"QUARANTINE_MAX_MB": "1"}])
def test_full_quarantine_never_evicts(tmp_path, monkeypatch, env):
    client = _make(tmp_path, monkeypatch, **env)
    first = CORRUPT + b"x" * 700_000
    _upload(client, "a.pdf", first)
    item = _upload(client, "b.pdf", CORRUPT + b"y" * 700_000)
    assert "NOT kept" in item["error"]
    assert [p.read_bytes() for p in (tmp_path / "quarantine").glob("*.bin")] == [first]
    assert client.get("/documents").json() == []


def test_write_failure_keeps_the_only_copy(tmp_path, monkeypatch):
    client = _make(tmp_path, monkeypatch)
    (tmp_path / "quarantine").write_text("a file where the folder should be")
    item = _upload(client, "bad.pdf", CORRUPT)
    assert "could not be written" in item["error"]
    assert [p.read_bytes() for p in (tmp_path / "pdfs").glob("*")] == [CORRUPT]


def test_quarantine_needs_the_token_and_refuses_foreign_origins(tmp_path, monkeypatch):
    client = _make(tmp_path, monkeypatch, token="secret-token-for-test")
    zero = "0" * 32
    assert client.get("/quarantine").status_code == 401
    assert client.post(f"/quarantine/{zero}/retry").status_code == 401
    assert client.delete(f"/quarantine/{zero}").status_code == 401
    auth = {"Authorization": "Bearer secret-token-for-test"}
    assert client.get("/quarantine", headers=auth).status_code == 200
    evil = {**auth, "Origin": "http://evil.example"}
    assert client.post(f"/quarantine/{zero}/retry", headers=evil).status_code == 403


def test_page_number_footer_is_removed_from_margins_only(tmp_path):  # D9-12
    doc = pymupdf.open()
    for i in range(2):
        page = doc.new_page()
        page.insert_textbox((72, 72, 520, 600), f"See Page 7 of the manual.\nBody {i}.")
        page.insert_text((280, 810), f"Page {i + 1}")
    path = tmp_path / "f.pdf"
    doc.save(path)
    texts = [p.text for p in extract_pdf_content(path).pages]
    assert all("See Page 7" in t for t in texts)
    assert not any(t.endswith(("Page 1", "Page 2")) for t in texts)


@pytest.mark.parametrize("rect,warned", [((72, 100, 520, 600), True), ((72, 100, 132, 160), False)])
def test_large_image_beside_typed_text_is_reported(tmp_path, rect, warned):  # D13-11
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Typed caption only.")
    pixmap = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 50, 50), False)
    pixmap.clear_with(128)
    page.insert_image(rect, pixmap=pixmap, keep_proportion=False)
    path = tmp_path / "i.pdf"
    doc.save(path)
    assert any("large images" in w for w in extract_pdf_content(path).warnings) is warned


def test_letter_exponent_is_marked(tmp_path):  # D13-06
    doc = pymupdf.open()
    doc.new_page().insert_htmlbox((72, 72, 520, 200), "We compute x<sup>n</sup> on the 1<sup>st</sup> run.")
    path = tmp_path / "s.pdf"
    doc.save(path)
    text = extract_pdf_content(path).pages[0].text
    assert "x^n" in text and "1st" in text


def test_excerpt_shows_both_cited_sentences():  # D11-01
    first = "The encoder has six identical layers stacked in order."
    second = "Each layer was trained on a separate tidal gauge record."
    text = f"{first} {'Unrelated filler sentence about other matters entirely. ' * 6}{second}"
    excerpt = _excerpt(text, f"{first} {second} [p. 1]")
    assert first[:40] in excerpt and second[:40] in excerpt and len(excerpt) <= 240
