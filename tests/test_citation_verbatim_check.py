"""Tests for the automatic citation check used by the evaluation scripts (verify_citations.py)."""

import importlib.util
from pathlib import Path

_SPEC = importlib.util.spec_from_file_location(
    "verify_citations", Path(__file__).resolve().parents[1] / "scripts" / "verify_citations.py")
verify = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(verify)

PAGE_ONE = "The Adam optimizer uses a step size of 0.001 and exponential decay rates for the moment estimates."
PAGE_TWO = "Masked language models choose fifteen percent of the token positions at random for prediction."


def test_single_fragment_on_cited_page_is_exact() -> None:
    assert verify.check_excerpt("step size of 0.001 and exponential decay rates", [1], {1: PAGE_ONE, 2: PAGE_TWO}) \
        == "exact on cited page"


def test_ellipsis_joined_fragments_are_each_checked() -> None:
    excerpt = "...The Adam optimizer uses a step size of 0.001... ... Masked language models choose fifteen percent..."
    assert verify.check_excerpt(excerpt, [1, 2], {1: PAGE_ONE, 2: PAGE_TWO}) == "exact on cited page"


def test_fragment_on_another_page_is_a_page_mismatch() -> None:
    assert verify.check_excerpt("Masked language models choose fifteen percent of the token positions", [1],
                                {1: PAGE_ONE, 2: PAGE_TWO}) == "exact on other page of paper"


def test_one_real_and_one_invented_fragment_is_partly_verbatim() -> None:
    excerpt = "...The Adam optimizer uses a step size of 0.001... ... This sentence was never written in the paper at all..."
    assert verify.check_excerpt(excerpt, [1], {1: PAGE_ONE}) == "partly verbatim"


def test_invented_text_is_not_verbatim() -> None:
    assert verify.check_excerpt("A completely invented claim about gradient clipping thresholds appears here.",
                                [1], {1: PAGE_ONE}) == "not verbatim"


def test_very_short_excerpt_is_not_checked() -> None:
    assert verify.check_excerpt("Adam", [1], {1: PAGE_ONE}) == "too short to check"


def test_unicode_minus_matches_hyphen() -> None:
    page = "The epsilon is set to 10\u22128 in all runs of the optimizer experiments here."
    assert verify.check_excerpt("epsilon is set to 10-8 in all runs of the optimizer experiments", [1], {1: page}) \
        == "exact on cited page"


def test_fragment_cut_mid_word_is_still_matched() -> None:
    # The excerpt is cut at a character limit, so its last word is a prefix of the page word.
    excerpt = "...The Adam optimizer uses a step size of 0.001 and exponential decay rates for the moment est..."
    assert verify.check_excerpt(excerpt, [1], {1: PAGE_ONE}) == "exact on cited page"
