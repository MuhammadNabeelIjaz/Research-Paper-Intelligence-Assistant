"""Title inference must keep word spaces that exist only as gaps between PDF spans.

Found on the real corpus: RAG survey p.1 and Lost in the Middle gave titles such as "AugmentedGenerationforLarge",
because the span texts were joined with no separator. A gap between spans is a word space; a span split inside a
word has no gap and must stay joined.
"""

from pathlib import Path

import pymupdf

from research_assistant.documents.processor import extract_pdf_content


def test_title_keeps_word_spaces_that_are_only_gaps_between_spans(tmp_path: Path) -> None:
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    # Title words placed as separate spans, with a clear gap between words but none inside "Language".
    page.insert_text((60, 90), "Retrieval-Augmented", fontsize=22)
    page.insert_text((340, 90), "Generation", fontsize=22)
    page.insert_text((60, 120), "Lan", fontsize=22)
    page.insert_text((96, 120), "guage Models", fontsize=22)
    for row, y in enumerate(range(170, 470, 16), start=1):
        page.insert_text((60, y), f"Body paragraph line {row} of ordinary small text.", fontsize=9)
    doc.save(tmp_path / "title.pdf")
    doc.close()

    title = extract_pdf_content(tmp_path / "title.pdf").title or ""

    assert "Retrieval-Augmented Generation" in title
    assert "Language Models" in title
