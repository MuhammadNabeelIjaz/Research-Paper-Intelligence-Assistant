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


def test_short_centred_title_crossing_the_gutter_keeps_column_order(tmp_path: Path) -> None:
    """A short centred title that spans the gutter was counted as a narrow block, merged the two column
    bands into one, and forced plain sorting, which interleaved left and right paragraphs (BERT p.1)."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((215, 60), "Gutter Crossing Title", fontsize=14)
    for row, y in enumerate((120, 150, 180, 210, 240), start=1):
        page.insert_text((50, y), f"Left column line {row} of the paper.", fontsize=9)
    for row, y in enumerate((120, 150, 180, 210, 240), start=1):
        page.insert_text((320, y), f"Right column line {row} of the paper.", fontsize=9)
    doc.save(tmp_path / "gutter.pdf")
    doc.close()

    text = extract_pdf_content(tmp_path / "gutter.pdf").pages[0].text

    assert text.index("Gutter Crossing Title") < text.index("Left column line 1")
    left = [text.index(f"Left column line {r} ") for r in range(1, 6)]
    right = [text.index(f"Right column line {r} ") for r in range(1, 6)]
    assert left == sorted(left)
    assert right == sorted(right)
    assert max(left) < min(right)


def test_single_column_of_short_lines_is_not_split_into_columns(tmp_path: Path) -> None:
    """Guard against the gutter search splitting an ordinary single-column page of short lines."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    lines = [
        "A short left-aligned body line number one.",
        "Another short body line that continues the text.",
        "A third line of the same single column of prose.",
        "Fourth line, still one column with the same left edge.",
        "Fifth and final line of this one-column test page.",
    ]
    for row, text in enumerate(lines):
        page.insert_text((50, 120 + row * 30), text, fontsize=10)
    doc.save(tmp_path / "single.pdf")
    doc.close()

    text = extract_pdf_content(tmp_path / "single.pdf").pages[0].text

    positions = [text.index(line) for line in lines]
    assert positions == sorted(positions)
