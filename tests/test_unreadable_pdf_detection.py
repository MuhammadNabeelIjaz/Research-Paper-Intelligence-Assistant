"""D13-02: unreadable font extraction must be reported, not indexed silently."""
from pathlib import Path

import pytest

from research_assistant.documents.processor import _quality_warnings, extract_pdf_content

FIXTURE = Path(__file__).parent / "fixtures" / "no_tounicode.pdf"


def test_no_tounicode_pdf_warns_and_keeps_text():
    result = extract_pdf_content(FIXTURE)
    assert any("unreadable text (pages 1)" in w for w in result.warnings)
    assert result.pages[0].text  # warn-and-keep


@pytest.mark.parametrize("bad", ["\x01", "\ue000", "\ufffd"])
def test_each_unreadable_character_class_warns(bad):
    assert _quality_warnings([("abc" + bad) * 10], False)


@pytest.mark.parametrize("text", [
    "Ordinary text.\n\tWith tabs and newlines. " * 5,
    "x" * 3687 + "\x01\x02\ufffd",  # below the minimum count
    "x" * 1000 + "\x01" * 5,        # below the ratio
])
def test_readable_text_does_not_warn(text):
    assert _quality_warnings([text], False) == []


def test_unreadable_and_empty_pages_both_reported():
    warnings = _quality_warnings(["", "ab\x01" * 10], False)
    assert len(warnings) == 2
