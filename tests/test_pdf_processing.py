"""Tests for PDF validation, sanitization, hashing, and PyMuPDF extraction."""

from __future__ import annotations

from pathlib import Path

import pymupdf
import pytest

from research_assistant.documents.exceptions import (
    CorruptedPDFError,
    EmptyPDFTextError,
    EncryptedPDFError,
    InvalidPDFError,
)
from research_assistant.documents.processor import (
    clean_extracted_text,
    compute_sha256,
    extract_pdf_content,
    sanitize_filename,
    validate_pdf_bytes,
)
from tests.conftest import build_pdf_bytes


def test_sanitize_filename_prevents_path_traversal() -> None:
    """Verify directory traversal and unsafe characters are stripped."""
    assert sanitize_filename("../../evil/paper name (1).pdf") == "paper_name__1_.pdf"
    assert sanitize_filename("C:\\Users\\test\\report.PDF") == "report.pdf"


@pytest.mark.parametrize("bad_name", ["", ".", "..", "notes.txt", "no_extension"])
def test_sanitize_filename_rejects_invalid_names(bad_name: str) -> None:
    """Verify invalid or non-PDF filenames raise InvalidPDFError."""
    with pytest.raises(InvalidPDFError):
        sanitize_filename(bad_name)


def test_validate_pdf_bytes_rejects_empty_oversized_and_non_pdf() -> None:
    """Verify empty, oversized, and invalid-signature files are rejected."""
    with pytest.raises(InvalidPDFError, match="empty"):
        validate_pdf_bytes(b"", "empty.pdf", max_size_bytes=1024)

    with pytest.raises(InvalidPDFError, match="maximum allowed size"):
        validate_pdf_bytes(b"%PDF-1.7" + b"x" * 200, "big.pdf", max_size_bytes=100)

    with pytest.raises(InvalidPDFError, match="valid PDF signature"):
        validate_pdf_bytes(b"NOT A PDF", "fake.pdf", max_size_bytes=1024)


def test_extract_pdf_content_pages_and_metadata(tmp_path: Path) -> None:
    """Verify page-wise text, headings, and embedded metadata extraction."""
    pdf_bytes = build_pdf_bytes(
        pages=["First page body text.", "Second page body text."],
        title="Attention Is All You Need",
        author="Vaswani et al.",
        creation_date="D:20170612000000Z",
        heading="1. Introduction",
    )
    pdf_path = tmp_path / "paper.pdf"
    pdf_path.write_bytes(pdf_bytes)

    result = extract_pdf_content(pdf_path)

    assert result.page_count == 2
    assert result.title == "Attention Is All You Need"
    assert result.authors == "Vaswani et al."
    assert result.year is None
    assert len(result.pages) == 2
    assert result.pages[0].page_number == 1
    assert "First page body text." in result.pages[0].text
    assert "1. Introduction" in result.pages[0].section_headings
    assert result.pages[1].page_number == 2
    assert "Second page body text." in result.pages[1].text


def test_extract_pdf_does_not_invent_missing_metadata(tmp_path: Path) -> None:
    """Verify missing title, authors, and year remain None."""
    pdf_path = tmp_path / "minimal.pdf"
    pdf_path.write_bytes(build_pdf_bytes(pages=["Body only."]))

    result = extract_pdf_content(pdf_path)

    assert result.title is None
    assert result.authors is None
    assert result.year is None


def test_creation_and_mod_date_do_not_populate_year(tmp_path: Path) -> None:
    """Verify PDF creationDate and modDate are never treated as publication year."""
    import pymupdf

    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "Paper body.", fontsize=11)
    doc.set_metadata(
        {
            "title": "Grounded Paper",
            "author": "Jane Researcher",
            "creationDate": "D:20260101000000Z",
            "modDate": "D:20260201000000Z",
        }
    )
    pdf_path = tmp_path / "dated.pdf"
    doc.save(pdf_path)
    doc.close()

    result = extract_pdf_content(pdf_path)

    assert result.title == "Grounded Paper"
    assert result.authors == "Jane Researcher"
    assert result.year is None


def test_extract_corrupted_pdf_raises(tmp_path: Path) -> None:
    """Verify corrupted PDFs raise CorruptedPDFError."""
    corrupt_path = tmp_path / "corrupt.pdf"
    corrupt_path.write_bytes(b"%PDF-1.7\ncorrupted-garbage-bytes")

    with pytest.raises(CorruptedPDFError):
        extract_pdf_content(corrupt_path)


def test_extract_encrypted_pdf_raises(tmp_path: Path) -> None:
    """Verify password-protected PDFs raise EncryptedPDFError."""
    enc_path = tmp_path / "encrypted.pdf"
    enc_path.write_bytes(build_pdf_bytes(encrypt_password="secret"))

    with pytest.raises(EncryptedPDFError):
        extract_pdf_content(enc_path)


def test_compute_sha256_deterministic() -> None:
    """Verify SHA-256 hashing is deterministic."""
    data = b"sample-content"
    assert compute_sha256(data) == compute_sha256(data)
    assert len(compute_sha256(data)) == 64


def test_clean_extracted_text_ligatures_dehyphenation_and_paragraphs() -> None:
    """Verify NFKC/ligature normalization, safe de-hyphenation, and paragraph preservation."""
    raw = (
        "Efﬁcient ﬂow of state-of-the-art   models.\r\n"
        "This is an inter-\nnational benchmark.\n\n\n\n"
        "Second paragraph   here.  "
    )
    cleaned = clean_extracted_text(raw)

    assert "Efficient flow of state-of-the-art models." in cleaned
    assert "international benchmark." in cleaned
    assert "\n\nSecond paragraph here." in cleaned
    assert "\n\n\n" not in cleaned


def test_repeated_headers_footers_stripped_while_legitimate_content_kept(tmp_path: Path) -> None:
    """Verify repeated margin headers/footers are stripped without removing body/short lines."""
    doc = pymupdf.open()
    for idx in range(1, 5):
        page = doc.new_page()
        page.insert_text((72, 40), "Journal of AI Research 2026", fontsize=9)
        page.insert_text((72, 120), f"Unique body content on page {idx}.", fontsize=11)
        page.insert_text((72, 150), "Repeated legitimate body observation.", fontsize=11)
        page.insert_text((72, 760), "Confidential Preprint Copy", fontsize=9)
    pdf_path = tmp_path / "headers.pdf"
    doc.save(pdf_path)
    doc.close()

    result = extract_pdf_content(pdf_path)

    for idx, page in enumerate(result.pages, start=1):
        assert "Journal of AI Research 2026" not in page.text
        assert "Confidential Preprint Copy" not in page.text
        assert f"Unique body content on page {idx}." in page.text
        assert "Repeated legitimate body observation." in page.text


def test_multicolumn_reading_order(tmp_path: Path) -> None:
    """Verify two-column academic layout reads left column before right column."""
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    # Full-width header
    page.insert_text((72, 60), "Two Column Paper", fontsize=16)
    # Left column blocks
    page.insert_text((50, 140), "Left column top.", fontsize=11)
    page.insert_text((50, 220), "Left column bottom.", fontsize=11)
    # Right column blocks
    page.insert_text((340, 140), "Right column top.", fontsize=11)
    page.insert_text((340, 220), "Right column bottom.", fontsize=11)
    pdf_path = tmp_path / "twocol.pdf"
    doc.save(pdf_path)
    doc.close()

    result = extract_pdf_content(pdf_path)
    text = result.pages[0].text

    assert text.index("Left column top.") < text.index("Left column bottom.")
    assert text.index("Left column bottom.") < text.index("Right column top.")
    assert text.index("Right column top.") < text.index("Right column bottom.")


def test_threecolumn_reading_order(tmp_path: Path) -> None:
    """D9-02 regression: a 3-column layout must not interleave columns word-by-word.

    The prior 2-column-only heuristic fell back to sort=True on any layout with more
    than two columns, which spliced simultaneous lines from each column together.
    """
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    # Full-width banner, wider than any single column (must not merge the column bands).
    page.insert_text((60, 60), "Three Column Synthetic Layout Banner Spanning Full Width", fontsize=13)
    # Three columns, left to right, each with two stacked lines.
    page.insert_text((60, 140), "Column A top line.", fontsize=10)
    page.insert_text((60, 220), "Column A bottom line.", fontsize=10)
    page.insert_text((240, 140), "Column B top line.", fontsize=10)
    page.insert_text((240, 220), "Column B bottom line.", fontsize=10)
    page.insert_text((420, 140), "Column C top line.", fontsize=10)
    page.insert_text((420, 220), "Column C bottom line.", fontsize=10)
    pdf_path = tmp_path / "threecol.pdf"
    doc.save(pdf_path)
    doc.close()

    result = extract_pdf_content(pdf_path)
    text = result.pages[0].text

    # Each column must read top-to-bottom as a unit, left column first, and no column's
    # lines may be interrupted by another column's text in between.
    assert text.index("Column A top line.") < text.index("Column A bottom line.")
    assert text.index("Column A bottom line.") < text.index("Column B top line.")
    assert text.index("Column B top line.") < text.index("Column B bottom line.")
    assert text.index("Column B bottom line.") < text.index("Column C top line.")
    assert text.index("Column C top line.") < text.index("Column C bottom line.")
    # The scrambled-sort failure mode interleaves words; guard against any column's
    # bottom line appearing before a different column's top line out of order.
    assert "Column A bottom line. Column C" not in text.replace("\n", " ")


def test_rtl_text_reading_order_not_reversed(tmp_path: Path) -> None:
    """D13-03 regression: predominantly right-to-left text must not come out reversed.

    PyMuPDF's sort=True path orders spans by ascending x-coordinate, which exactly
    reverses the glyph sequence for RTL scripts (Urdu/Arabic). The extractor must
    detect RTL-dominant pages and use the script's natural (unsorted) order instead.
    """
    # Presentation-form Arabic/Urdu glyphs for "the sea's depth is twenty two meters"
    # (same fixture text used in the Stage 13 security/validation evidence).
    urdu_line = "\ufe49\ufe64\ufe28\ufe40\ufe31\ufe94\ufe20\ufef4\ufe93\ufeb8"
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=200)
    page.insert_text((400, 80), urdu_line, fontsize=14)
    pdf_path = tmp_path / "rtl.pdf"
    doc.save(pdf_path)
    doc.close()

    # Sanity check the fixture is actually seen as RTL-dominant text by Unicode bidi class.
    import unicodedata

    assert any(unicodedata.bidirectional(ch) in {"AL", "R"} for ch in urdu_line)

    result = extract_pdf_content(pdf_path)
    text = result.pages[0].text

    # The extracted glyph order must match the natural (unsorted) PyMuPDF order,
    # not the reversed order that sort=True would produce for an RTL line.
    doc2 = pymupdf.open(pdf_path)
    natural_order = doc2[0].get_text().strip()
    reversed_order = doc2[0].get_text("text", sort=True).strip()
    doc2.close()
    assert text.strip() != reversed_order or natural_order == reversed_order
    assert urdu_line[:3] in text or natural_order[:3] in text


def test_180_degree_rotated_page_keeps_line_order(tmp_path: Path) -> None:
    """D13-03 regression: a 180-degree rotated page must keep correct line order/spacing.

    sort=True both reverses line order and collapses inter-word spacing on a page
    rotated 180 degrees, because its coordinate sort does not account for rotation.
    """
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((72, 100), "First line of the rotated page.", fontsize=12)
    page.insert_text((72, 130), "Second line of the rotated page.", fontsize=12)
    page.set_rotation(180)
    pdf_path = tmp_path / "rotated180.pdf"
    doc.save(pdf_path)
    doc.close()

    result = extract_pdf_content(pdf_path)
    text = result.pages[0].text

    assert "First line of the rotated page." in text
    assert "Second line of the rotated page." in text
    assert text.index("First line of the rotated page.") < text.index(
        "Second line of the rotated page."
    )


def test_generic_embedded_title_falls_back_to_first_page_title(tmp_path: Path) -> None:
    """Verify generic embedded title triggers Page 1 dominant title inference."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 90), "Neural Scaling Laws for Retrieval", fontsize=20)
    page.insert_text((72, 160), "1. Introduction", fontsize=13)
    page.insert_text((72, 190), "Body paragraph with normal font size.", fontsize=10)
    doc.set_metadata({"title": "Untitled", "author": "Dr. Ada Lovelace"})
    pdf_path = tmp_path / "fallback_title.pdf"
    doc.save(pdf_path)
    doc.close()

    result = extract_pdf_content(pdf_path)

    assert result.title == "Neural Scaling Laws for Retrieval"
    assert result.authors == "Dr. Ada Lovelace"
    # Document title should not be duplicated as a section heading.
    assert "Neural Scaling Laws for Retrieval" not in result.pages[0].section_headings
    assert "1. Introduction" in result.pages[0].section_headings


def test_ambiguous_first_page_title_returns_none(tmp_path: Path) -> None:
    """Verify disconnected equal-size large headings on Page 1 return None for title."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 80), "First Large Heading", fontsize=20)
    page.insert_text((72, 260), "Second Disconnected Heading", fontsize=20)
    page.insert_text((72, 320), "Body text here.", fontsize=10)
    pdf_path = tmp_path / "ambiguous.pdf"
    doc.save(pdf_path)
    doc.close()

    result = extract_pdf_content(pdf_path)
    assert result.title is None


def test_section_heading_filtering_and_cross_page_context(tmp_path: Path) -> None:
    """Verify captions/URLs/bold sentences are filtered and active_section crosses pages."""
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((72, 80), "1. Introduction", fontsize=14)
    p1.insert_text((72, 120), "Figure 1: Model architecture overview.", fontsize=13)
    p1.insert_text((72, 150), "Table 2: Benchmark results.", fontsize=13)
    p1.insert_text((72, 180), "https://example.org/paper", fontsize=13)
    p1.insert_text((72, 210), "This is a normal body sentence.", fontsize=10)

    p2 = doc.new_page()
    p2.insert_text((72, 80), "Continuation of introduction without a new heading.", fontsize=10)

    p3 = doc.new_page()
    p3.insert_text((72, 80), "2. Methodology", fontsize=14)
    p3.insert_text((72, 120), "Details of the proposed method.", fontsize=10)

    pdf_path = tmp_path / "sections.pdf"
    doc.save(pdf_path)
    doc.close()

    result = extract_pdf_content(pdf_path)

    assert result.pages[0].section_headings == ["1. Introduction"]
    assert result.pages[0].active_section == "1. Introduction"
    assert result.pages[1].section_headings == []
    assert result.pages[1].active_section == "1. Introduction"
    assert result.pages[2].section_headings == ["2. Methodology"]
    assert result.pages[2].active_section == "2. Methodology"


def test_empty_text_pdf_raises_empty_pdf_text_error(tmp_path: Path) -> None:
    """Verify image-only/blank-text PDF raises EmptyPDFTextError."""
    doc = pymupdf.open()
    doc.new_page()  # Blank page with no text
    pdf_path = tmp_path / "blank.pdf"
    doc.save(pdf_path)
    doc.close()

    with pytest.raises(EmptyPDFTextError, match="no extractable text"):
        extract_pdf_content(pdf_path)


def test_mixed_text_and_blank_pages_succeeds(tmp_path: Path) -> None:
    """Verify PDF with some text pages and some blank pages remains valid."""
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 80), "Valid content on page 1.", fontsize=11)
    doc.new_page()  # Blank page 2
    pdf_path = tmp_path / "mixed.pdf"
    doc.save(pdf_path)
    doc.close()

    result = extract_pdf_content(pdf_path)

    assert result.page_count == 2
    assert "Valid content on page 1." in result.pages[0].text
    assert result.pages[1].text == ""


def test_dehyphenation_preserves_linebroken_compounds() -> None:
    """Verify ordinary line-break dehyphenation while preserving hyphenated compounds."""
    raw = "An inter-\nnational study of state-of-the-\nart and end-to-\nend models."
    cleaned = clean_extracted_text(raw)

    assert "international study" in cleaned
    assert "state-of-the-art" in cleaned
    assert "end-to-end" in cleaned


def test_clean_extracted_text_is_idempotent() -> None:
    """Verify repeated cleaning does not progressively alter text."""
    raw = "Efﬁcient inter-\nnational   state-of-the-\nart\r\n\r\n\r\nParagraph two.  "
    once = clean_extracted_text(raw)
    twice = clean_extracted_text(once)

    assert twice == once


def test_multi_heading_page_updates_active_section_for_next_page(tmp_path: Path) -> None:
    """Verify the last heading on a multi-heading page carries over to the next page."""
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((72, 80), "1. Introduction", fontsize=14)
    p1.insert_text((72, 110), "Intro body text.", fontsize=10)
    p1.insert_text((72, 160), "2. Related Work", fontsize=14)
    p1.insert_text((72, 190), "Related work body text.", fontsize=10)

    p2 = doc.new_page()
    p2.insert_text((72, 80), "More related work details.", fontsize=10)

    pdf_path = tmp_path / "multi_heading.pdf"
    doc.save(pdf_path)
    doc.close()

    result = extract_pdf_content(pdf_path)

    assert result.pages[0].section_headings == ["1. Introduction", "2. Related Work"]
    assert result.pages[0].active_section == "1. Introduction"
    assert result.pages[1].section_headings == []
    assert result.pages[1].active_section == "2. Related Work"


def test_mixed_layout_midpage_fullwidth_fallback_is_safe(tmp_path: Path) -> None:
    """Verify mid-page full-width block between columns falls back safely without dropping text."""
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    page.insert_text((50, 80), "Upper left.", fontsize=11)
    page.insert_text((340, 80), "Upper right.", fontsize=11)
    page.insert_text((50, 200), "Full-width mid-page summary banner spanning across both columns.", fontsize=11)
    page.insert_text((50, 320), "Lower left.", fontsize=11)
    page.insert_text((340, 320), "Lower right.", fontsize=11)

    pdf_path = tmp_path / "mixed_layout.pdf"
    doc.save(pdf_path)
    doc.close()

    result = extract_pdf_content(pdf_path)
    text = result.pages[0].text

    assert "Upper left." in text
    assert "Full-width mid-page summary banner spanning across both columns." in text
    assert "Lower right." in text
    assert text.index("Upper left.") < text.index("Full-width mid-page summary banner")
    assert text.index("Full-width mid-page summary banner") < text.index("Lower left.")


def test_short_document_headers_footers_not_stripped(tmp_path: Path) -> None:
    """Verify documents with fewer than 3 pages do not strip repeated margin lines."""
    doc = pymupdf.open()
    for idx in range(1, 3):
        page = doc.new_page()
        page.insert_text((72, 40), "Short Doc Header Line", fontsize=9)
        page.insert_text((72, 120), f"Body content {idx}.", fontsize=11)
        page.insert_text((72, 760), "Short Doc Footer Line", fontsize=9)

    pdf_path = tmp_path / "short_doc.pdf"
    doc.save(pdf_path)
    doc.close()

    result = extract_pdf_content(pdf_path)

    assert len(result.pages) == 2
    for page in result.pages:
        assert "Short Doc Header Line" in page.text
        assert "Short Doc Footer Line" in page.text
