"""Stage 14 Batch 16 regressions."""

from pathlib import Path

import pymupdf

from research_assistant.documents.processor import extract_pdf_content


def test_page_number_and_footnote_do_not_disable_column_order(tmp_path: Path) -> None:
    """D9-02/D8-05: "Page N" under the right column made a full-width footnote above it look like it cut the columns."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    for col, x in (("A", 60), ("B", 225), ("C", 390)):
        for row, y in enumerate((200, 260, 320), start=1):
            page.insert_text((x, y), f"Column {col} line {row}.", fontsize=10)
    page.insert_text((60, 775), "Footnote: " + "this note runs across two columns " * 2, fontsize=8)
    page.insert_text((515, 802), "Page 1", fontsize=8)
    doc.save(tmp_path / "f.pdf")
    doc.close()

    text = extract_pdf_content(tmp_path / "f.pdf").pages[0].text

    order = [text.index(f"Column {c} line {r}.") for c in "ABC" for r in (1, 2, 3)]
    assert order == sorted(order)
    assert text.index("Column C line 3.") < text.index("Footnote:")
