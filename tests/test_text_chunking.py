"""Unit tests for the section-aware recursive chunking engine."""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from research_assistant.chunking import (
    DocumentChunk,
    InvalidChunkConfigError,
    chunk_pages as _chunk_pages,
    validate_chunk_config,
)
from research_assistant.documents.models import DocumentPage


def chunk_pages(*args, **kwargs):  # type: ignore[no-untyped-def]
    """These tests exercise raw splitting mechanics with tiny sizes; Stage 6 small-chunk merging is
    disabled here (min_chunk_chars=0) and covered separately in test_stage6.py."""
    kwargs.setdefault("min_chunk_chars", 0)
    return _chunk_pages(*args, **kwargs)


def _page(
    page_number: int,
    text: str,
    *,
    headings: list[str] | None = None,
    active_section: str | None = None,
    doc_id: str = "doc-1",
) -> DocumentPage:
    return DocumentPage(
        id=page_number,
        document_id=doc_id,
        page_number=page_number,
        text=text,
        section_headings=headings or [],
        active_section=active_section,
    )


def test_short_document_produces_single_chunk() -> None:
    """Verify a short document produces a single chunk with accurate metadata."""
    pages = [_page(1, "Short academic abstract text.", headings=["Abstract"], active_section="Abstract")]

    chunks = chunk_pages("doc-1", pages, chunk_size=1000, chunk_overlap=150)

    assert len(chunks) == 1
    assert chunks[0].document_id == "doc-1"
    assert chunks[0].chunk_index == 0
    assert chunks[0].text == "Short academic abstract text."
    assert chunks[0].char_count == len("Short academic abstract text.")
    assert chunks[0].page_start == 1
    assert chunks[0].page_end == 1
    assert chunks[0].section == "Abstract"


def test_normal_paragraph_splitting_and_size_limits() -> None:
    """Verify paragraph-boundary splitting respects chunk_size and produces no empty chunks."""
    paras = [f"Paragraph {i}. " + ("word " * 40).strip() for i in range(6)]
    pages = [_page(1, "\n\n".join(paras))]

    chunks = chunk_pages("doc-1", pages, chunk_size=500, chunk_overlap=80)

    assert len(chunks) >= 3
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))
    for chunk in chunks:
        assert 0 < chunk.char_count <= 500
        assert chunk.char_count == len(chunk.text)


def test_oversized_paragraph_splits_on_sentences_and_words() -> None:
    """Verify an oversized paragraph splits cleanly along sentence and word boundaries."""
    sentences = [f"Sentence number {i} contains several informative words." for i in range(15)]
    pages = [_page(1, " ".join(sentences))]

    chunks = chunk_pages("doc-1", pages, chunk_size=220, chunk_overlap=40)

    assert len(chunks) >= 4
    for chunk in chunks:
        assert 0 < chunk.char_count <= 220


def test_character_level_fallback_and_forward_progress() -> None:
    """Verify unbreakable tokens > chunk_size split at character level with overlap and progress."""
    unbreakable = "A" * 250
    pages = [_page(1, unbreakable)]

    chunks = chunk_pages("doc-1", pages, chunk_size=100, chunk_overlap=20)

    assert len(chunks) == 3
    assert chunks[0].text == "A" * 100
    assert chunks[1].text == "A" * 100
    assert chunks[2].text == "A" * 90
    # Verify 20-char overlap between chunks 0->1 and 1->2: 100 + 80 + 70 = 250
    assert all(0 < c.char_count <= 100 for c in chunks)


def test_overlap_correctness_within_section() -> None:
    """Verify consecutive chunks within the same section share trailing/leading overlap."""
    p1 = "Alpha sentence one. Alpha sentence two. Alpha sentence three."
    p2 = "Beta sentence one. Beta sentence two. Beta sentence three."
    p3 = "Gamma sentence one. Gamma sentence two. Gamma sentence three."
    pages = [_page(1, f"{p1}\n\n{p2}\n\n{p3}", headings=["1. Methods"], active_section="1. Methods")]

    chunks = chunk_pages("doc-1", pages, chunk_size=110, chunk_overlap=35)

    assert len(chunks) >= 2
    # Tail of chunk 0 should overlap with start of chunk 1.
    tail = chunks[0].text[-25:]
    assert any(word in chunks[1].text[:60] for word in tail.split() if len(word) > 3)


def test_section_isolation_prevents_cross_section_overlap() -> None:
    """Verify chunks and overlap never cross section boundaries."""
    pages = [
        _page(
            1,
            "1. Introduction\nFirst section unique marker ALPHA.\n\n"
            "2. Experiments\nSecond section unique marker BETA.",
            headings=["1. Introduction", "2. Experiments"],
            active_section="1. Introduction",
        )
    ]

    chunks = chunk_pages("doc-1", pages, chunk_size=1000, chunk_overlap=150)

    assert len(chunks) == 2
    assert chunks[0].section == "1. Introduction"
    assert "ALPHA" in chunks[0].text
    assert "BETA" not in chunks[0].text
    assert chunks[1].section == "2. Experiments"
    assert "BETA" in chunks[1].text
    assert "ALPHA" not in chunks[1].text


def test_multiple_headings_within_one_page_and_preceding_text() -> None:
    """Verify text before the first heading inherits prior section and page splits at each heading."""
    pages = [
        _page(1, "0. Abstract\nAbstract content.", headings=["0. Abstract"], active_section="0. Abstract"),
        _page(
            2,
            "Continuation of abstract on page 2.\n\n"
            "1. Introduction\nIntro content.\n\n"
            "2. Method\nMethod content.",
            headings=["1. Introduction", "2. Method"],
            active_section="1. Introduction",
        ),
    ]

    chunks = chunk_pages("doc-1", pages, chunk_size=1000, chunk_overlap=150)

    sections = [c.section for c in chunks]
    assert sections == ["0. Abstract", "1. Introduction", "2. Method"]
    assert chunks[0].page_start == 1
    assert chunks[0].page_end == 2
    assert "Continuation of abstract on page 2." in chunks[0].text
    assert chunks[1].page_start == 2
    assert chunks[2].page_start == 2


def test_headings_spanning_multiple_pages_and_cross_page_metadata() -> None:
    """Verify a section spanning pages produces accurate cross-page page_start and page_end."""
    pages = [
        _page(1, "1. Analysis\n" + ("First page analysis sentence. " * 20).strip(), headings=["1. Analysis"], active_section="1. Analysis"),
        _page(2, ("Second page analysis sentence. " * 20).strip(), headings=[], active_section="1. Analysis"),
    ]

    chunks = chunk_pages("doc-1", pages, chunk_size=700, chunk_overlap=100)

    assert len(chunks) >= 2
    assert all(c.section == "1. Analysis" for c in chunks)
    assert chunks[0].page_start == 1
    assert any(c.page_start == 1 and c.page_end == 2 for c in chunks)
    assert chunks[-1].page_end == 2


def test_unmatched_heading_falls_back_conservatively() -> None:
    """Verify unmatched heading strings do not crash and fall back to page active_section."""
    pages = [
        _page(
            1,
            "Body text where heading string does not match verbatim.",
            headings=["Nonexistent Heading"],
            active_section="Fallback Section",
        )
    ]

    chunks = chunk_pages("doc-1", pages, chunk_size=1000, chunk_overlap=150)

    assert len(chunks) == 1
    assert chunks[0].section == "Fallback Section"


def test_empty_pages_and_empty_documents() -> None:
    """Verify empty document or all-blank pages return an empty list without error."""
    assert chunk_pages("doc-1", [], chunk_size=1000, chunk_overlap=150) == []

    blank_pages = [_page(1, "   \n\n  "), _page(2, "")]
    assert chunk_pages("doc-1", blank_pages, chunk_size=1000, chunk_overlap=150) == []

    mixed_pages = [_page(1, ""), _page(2, "Actual content on page 2."), _page(3, "   ")]
    chunks = chunk_pages("doc-1", mixed_pages, chunk_size=1000, chunk_overlap=150)
    assert len(chunks) == 1
    assert chunks[0].page_start == 2
    assert chunks[0].page_end == 2


@pytest.mark.parametrize(
    ("chunk_size", "chunk_overlap"),
    [(0, 0), (-10, 0), (100, -1), (100, 100), (100, 150)],
)
def test_invalid_chunk_configuration_raises(chunk_size: int, chunk_overlap: int) -> None:
    """Verify invalid chunk_size or chunk_overlap raises InvalidChunkConfigError."""
    with pytest.raises(InvalidChunkConfigError):
        validate_chunk_config(chunk_size, chunk_overlap)

    with pytest.raises(InvalidChunkConfigError):
        chunk_pages("doc-1", [_page(1, "text")], chunk_size=chunk_size, chunk_overlap=chunk_overlap)


def test_deterministic_chunking_output() -> None:
    """Verify identical ordered inputs and config produce byte-for-byte identical chunk fields."""
    pages = [
        _page(1, "1. Intro\n" + ("Sentence one. " * 40).strip(), headings=["1. Intro"], active_section="1. Intro"),
        _page(2, ("Sentence two. " * 40).strip(), headings=[], active_section="1. Intro"),
    ]

    run_a = chunk_pages("doc-1", pages, chunk_size=400, chunk_overlap=60)
    run_b = chunk_pages("doc-1", list(reversed(pages)), chunk_size=400, chunk_overlap=60)

    proj_a = [(c.chunk_index, c.text, c.char_count, c.page_start, c.page_end, c.section) for c in run_a]
    proj_b = [(c.chunk_index, c.text, c.char_count, c.page_start, c.page_end, c.section) for c in run_b]

    assert proj_a == proj_b
    assert all(c.id is None and c.created_at is None for c in run_a)


@pytest.mark.parametrize(("chunk_size", "chunk_overlap"), [(1, 0), (2, 1)])
def test_very_small_valid_chunk_configurations(chunk_size: int, chunk_overlap: int) -> None:
    """Verify minimal valid chunk_size and chunk_overlap configs terminate and respect limits."""
    chunks = chunk_pages("doc-1", [_page(1, "abcd")], chunk_size=chunk_size, chunk_overlap=chunk_overlap)

    assert len(chunks) >= 3
    assert all(0 < c.char_count <= chunk_size for c in chunks)
    assert [c.chunk_index for c in chunks] == list(range(len(chunks)))


def test_mixed_normal_text_and_oversized_unbreakable_token() -> None:
    """Verify normal text mixed with an unbreakable token chunks cleanly within limits."""
    token = "X" * 250
    pages = [_page(1, f"Intro text before. {token} Outro text after.")]

    chunks = chunk_pages("doc-1", pages, chunk_size=100, chunk_overlap=20)

    assert len(chunks) >= 4
    assert all(0 < c.char_count <= 100 for c in chunks)
    assert "Intro text before." in chunks[0].text
    assert "Outro text after." in chunks[-1].text


def test_unusual_unicode_whitespace_handled_cleanly() -> None:
    """Verify tabs, CRLF, and non-breaking spaces do not create whitespace-only chunks."""
    pages = [_page(1, "\t\r\n\u00a0Alpha\u00a0word\t\r\n\r\n\u00a0Beta\u00a0word\u00a0\t\r\n")]

    chunks = chunk_pages("doc-1", pages, chunk_size=20, chunk_overlap=4)

    assert len(chunks) >= 1
    for chunk in chunks:
        assert chunk.text == chunk.text.strip()
        assert chunk.char_count == len(chunk.text)
        assert chunk.char_count <= 20


def test_document_chunk_is_immutable() -> None:
    """Verify DocumentChunk is intentionally frozen and rejects attribute mutation."""
    chunk = DocumentChunk(
        document_id="doc-1",
        chunk_index=0,
        text="Immutable",
        char_count=9,
        page_start=1,
        page_end=1,
        section="Intro",
    )

    with pytest.raises(FrozenInstanceError):
        chunk.text = "Mutated"  # type: ignore[misc]
