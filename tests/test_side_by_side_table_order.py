"""Reading order for a band of two side-by-side tables between full-width text.

Known defect (round 5, confirmed on RAG paper p.8 and SWE-bench paper p.5): the page falls back to plain row order,
so the rows of the two tables share lines. The defect test is marked xfail(strict=True): it fails today, and the
mark must be removed when the reading order is fixed. The guard test checks the full-width text, which must keep its order.
"""

import pymupdf
import pytest

from research_assistant.documents.processor import _extract_page_text_in_reading_order


def _band_page() -> pymupdf.Page:
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    for i, line in enumerate([
        "Full width paragraph line one describes the setup of the experiment in detail,",
        "and continues across the full text width of the page without any column split here.",
        "It ends with a final sentence that closes the paragraph before the tables begin.",
    ]):
        page.insert_text((108, 80 + i * 14), line, fontsize=9)
    page.insert_text((108, 160), "Table 4: Human assessments for the Jeopardy task.", fontsize=9)
    page.insert_text((320, 160), "Table 5: Ratio of distinct tri-grams for generation tasks.", fontsize=9)
    for i, (a, b) in enumerate([("BART better", "7.1%"), ("RAG better", "42.7%"), ("Both good", "11.7%")]):
        page.insert_text((108, 178 + i * 14), a, fontsize=9)
        page.insert_text((200, 178 + i * 14), b, fontsize=9)
    for i, (a, b) in enumerate([("Gold", "89.6%"), ("BART", "70.7%"), ("RAG-Token", "77.8%")]):
        page.insert_text((320, 178 + i * 14), a, fontsize=9)
        page.insert_text((412, 178 + i * 14), b, fontsize=9)
    for i, line in enumerate([
        "Full width paragraph after the tables continues the discussion of results in one column,",
        "and finishes the page with a closing sentence that spans the full width of the text block.",
    ]):
        page.insert_text((108, 240 + i * 14), line, fontsize=9)
    return page


@pytest.mark.xfail(strict=True, reason="Known defect: side-by-side table rows share lines (RAG p.8, SWE-bench p.5)")
def test_rows_of_side_by_side_tables_are_not_merged_on_one_line() -> None:
    text = _extract_page_text_in_reading_order(_band_page())
    merged = [line for line in text.splitlines() if "BART better" in line and "Gold" in line]
    assert merged == []


def test_full_width_text_around_the_table_band_keeps_its_order() -> None:
    text = _extract_page_text_in_reading_order(_band_page())
    before = text.index("It ends with a final sentence")
    after = text.index("Full width paragraph after the tables")
    assert before < text.index("Table 4") < after
