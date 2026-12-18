"""Stage 14 Batch 11 regression tests: D13-08, D13-10, D12-12."""

from pathlib import Path

import pymupdf
import pytest
from streamlit.testing.v1 import AppTest

from research_assistant.documents.processor import extract_pdf_content

UI = Path(__file__).resolve().parents[1] / "src/research_assistant/ui/app.py"


def _extract(tmp_path: Path, doc: pymupdf.Document) -> str:
    path = tmp_path / "t.pdf"
    doc.save(path)
    return "\n".join(p.text for p in extract_pdf_content(path).pages)


def _lines(tmp_path: Path, *pages: list[str]) -> str:
    doc = pymupdf.open()
    for lines in pages:
        page = doc.new_page()
        # Filler keeps the page long enough for PyMuPDF to report single line breaks.
        filler = [f"Plain filler sentence number {n} for this page." for n in range(6)]
        page.insert_text((72, 100), "\n".join(lines + filler))
    return _extract(tmp_path, doc)


def test_self_and_well_compounds_keep_their_hyphen(tmp_path: Path) -> None:
    text = _lines(tmp_path, ["A well-", "known station with a self-", "calibrating sensor."])
    assert "well-known" in text and "self-calibrating" in text


def test_compound_written_with_hyphen_elsewhere_keeps_it(tmp_path: Path) -> None:
    text = _lines(tmp_path, ["We use a fine-", "tuned model."], ["The fine-tuned model is small."])
    assert text.count("fine-tuned") == 2


def test_split_words_are_still_joined(tmp_path: Path) -> None:
    text = _lines(
        tmp_path,
        ["It gathers informa-", "tion from the data-", "base. A self-", "ish choice hurts well-", "ness."],
        ["The database is large."],
    )
    for word in ("information", "database", "selfish", "wellness"):
        assert word in text


def _table(tmp_path: Path, rows: list[list[str]]) -> str:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((60, 60), "Table 1: Gauge results")
    for r, row in enumerate(rows):
        for c, cell in enumerate(row):
            rect = pymupdf.Rect(60 + 100 * c, 80 + 20 * r, 160 + 100 * c, 100 + 20 * r)
            page.draw_rect(rect)
            if cell:
                page.insert_text((rect.x0 + 4, rect.y1 - 6), cell)
    return _extract(tmp_path, doc)


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (["Tiny", "9000", "", "0.502"], "Tiny 9000 - 0.502"),
        (["Tiny", "", "", "0.502"], "Tiny - - 0.502"),
        (["", "9000", "88.1", "0.502"], "- 9000 88.1 0.502"),
    ],
)
def test_empty_table_cell_stays_visible(tmp_path: Path, row, expected) -> None:
    text = _table(tmp_path, [["Model", "Params", "Accuracy", "F1"], ["Pelagic", "41000", "91.2", "0.894"], row])
    assert expected in text.splitlines()
    assert "Pelagic 41000 91.2 0.894" in text


def test_trailing_empty_cell_is_not_marked(tmp_path: Path) -> None:
    text = _table(tmp_path, [["Model", "Accuracy", "F1"], ["Pelagic", "91.2", "0.894"], ["Tiny", "88.1", ""]])
    assert "Tiny 88.1" in text.splitlines()


def test_search_and_ask_are_enabled_before_input_is_committed(monkeypatch) -> None:
    import httpx

    health = {"status": "ok", "version": "t", "embedding_provider": "hash", "llm_provider": "extractive"}
    calls = []

    def _fake(method, url, **kwargs):
        calls.append((method, url))
        if url.endswith("/health"):
            return httpx.Response(200, json=health)
        if url.endswith("/quarantine"):
            return httpx.Response(200, json={"entries": []})
        return httpx.Response(200, json=[])

    monkeypatch.setattr(httpx, "request", _fake)
    monkeypatch.setenv("UI_PASSWORD", "")
    app = AppTest.from_file(str(UI), default_timeout=30).run()
    for label in ("Search", "Ask"):
        button = next(b for b in app.button if b.label == label)
        assert not button.disabled
        button.click().run()
        assert any("first" in w.value for w in app.warning)
    assert not [c for c in calls if c[0] == "POST"]


def test_table_detection_failure_keeps_plain_text(tmp_path: Path, monkeypatch) -> None:
    def _boom(self, *args, **kwargs):
        raise RuntimeError("table finder failed")

    monkeypatch.setattr(pymupdf.Page, "find_tables", _boom)
    text = _table(tmp_path, [["Model", "Accuracy", "F1"], ["Tiny", "", "0.502"]])
    assert "Tiny 0.502" in text
