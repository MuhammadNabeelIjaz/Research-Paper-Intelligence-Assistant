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
