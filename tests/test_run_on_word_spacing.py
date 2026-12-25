"""Regression tests for run-on words in extracted text (round 6).

The text layer sometimes has no separator between adjacent words ("contains24,970" on paper 09 p.1,
"LongContext" on paper 07). ``clean_extracted_text`` inserts one space at a case change or before a
thousands-separated number, only when both sides are document words. These tests pin that behaviour and
the cases that must NOT change ("associated" split to "asso ciated" in an early version).
"""

from research_assistant.documents.processor import clean_extracted_text

VOCAB = frozenset({"contains", "model", "long", "context", "associated", "asso", "ciated", "adamax"})


def test_number_glued_to_word_gets_a_space() -> None:
    assert clean_extracted_text("The model contains24,970 weights.", VOCAB) == "The model contains 24,970 weights."


def test_case_change_run_on_gets_a_space() -> None:
    assert clean_extracted_text("Long Context models", VOCAB) == "Long Context models"
    assert clean_extracted_text("LongContext models", VOCAB) == "Long Context models"


def test_lowercase_word_is_not_split_even_when_both_halves_are_words() -> None:
    assert clean_extracted_text("it is associated here", VOCAB) == "it is associated here"


def test_token_that_is_a_document_word_is_kept() -> None:
    vocab = VOCAB | {"longcontext"}
    assert clean_extracted_text("LongContext models", vocab) == "LongContext models"


def test_without_vocabulary_nothing_is_split() -> None:
    assert clean_extracted_text("contains24,970 LongContext") == "contains24,970 LongContext"
