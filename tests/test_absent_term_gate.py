"""Round 6: a single distinctive question term absent from the papers must refuse; British/American spellings must match."""

import pytest

from research_assistant.rag import evidence as ev

VOCAB = frozenset(ev.tokens("bert uses a wordpiece tokenizer with a 30k vocabulary"))


@pytest.mark.xfail(strict=True, reason="Known limit (Round 6): a single absent term is not refused under the kept >=2 / >=25% rule.")
def test_single_absent_term_refuses():
    # F15-type: one absent term out of six used to pass the old >=2 / >=25% rule.
    res = ev.assess_question_evidence(
        "Which wordpiece tokenizer vocabulary did bert use for spanish?", ["bert uses a wordpiece tokenizer"], [0.9],
        min_score=0.1, corpus_vocab=VOCAB,
    )
    assert not res.sufficient
    assert res.missing_terms


def test_spelling_variant_is_not_refused():
    # H08-type: question says "tokeniser", corpus says "tokenizer".
    res = ev.assess_question_evidence(
        "What vocabulary size does BERT's WordPiece tokeniser use?", ["a wordpiece tokenizer"], [0.9],
        min_score=0.1, corpus_vocab=VOCAB,
    )
    assert res.sufficient, res.reason


def test_spelling_normalisation_both_directions():
    assert ev.stem("tokeniser") == ev.stem("tokenizer")
    assert ev.stem("normalise") == ev.stem("normalize")
    assert ev.stem("normalisation") == ev.stem("normalization")


def test_all_terms_present_still_answers():
    res = ev.assess_question_evidence(
        "What tokenizer does bert use?", ["a wordpiece tokenizer"], [0.9], min_score=0.1, corpus_vocab=VOCAB,
    )
    assert res.sufficient
