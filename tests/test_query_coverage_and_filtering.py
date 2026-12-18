"""Regression tests for D1 (Stage 8, owner-approved fix: generic-stem filter + hash-only coverage relaxation).
"""
from __future__ import annotations

from pathlib import Path

from research_assistant.rag import evidence as ev
from tests.conftest import build_pdf_bytes
from tests.test_rag_service import _setup


def test_inflected_generic_word_is_not_a_distinctive_term() -> None:
    # Q12: "showed" stems to "show", which is generic ("show/shows/shown") but was only matched on the raw token.
    terms = ev.content_terms("Which month showed the largest single-month drift and how large was it?")
    assert "show" not in terms
    assert {"month", "drift"} <= set(terms)


def test_generic_filter_keeps_real_content_words() -> None:
    assert "gpu" in ev.content_terms("Which GPU model was used?")


def test_inflected_generic_word_does_not_cause_refusal(tmp_path: Path) -> None:
    ds, ss, rs = _setup(tmp_path)
    doc = ds.upload_pdf("a.pdf", build_pdf_bytes(pages=["Month 29 had the largest single-month drift. Drift rose by 0.061 in that month."], title="A")).document
    ss.index_document(doc.id)
    ans = rs.answer_question("Which month showed the largest single-month drift?", document_ids=[doc.id])
    assert ans.has_sufficient_evidence is True


def test_low_score_passage_is_used_when_every_distinctive_term_occurs_in_scope(tmp_path: Path) -> None:
    ds, ss, rs = _setup(tmp_path)
    doc = ds.upload_pdf("a.pdf", build_pdf_bytes(pages=["Baseline models and the proposed classifier are compared by parameters, accuracy and macro scores in the results table. " * 3], title="A")).document
    ss.index_document(doc.id)
    q = "How do baseline and proposed classifier compare in parameters, accuracy and macro scores?"
    top = ss.search(q, top_k=1, document_ids=[doc.id])[0].score
    # threshold set so the best passage is below it but above half of it (the proposed 0.5 factor)
    ans = rs.answer_question(q, document_ids=[doc.id], min_score=top * 1.5)
    assert ans.has_sufficient_evidence is True


def test_low_score_relaxation_does_not_apply_when_a_term_is_absent(tmp_path: Path) -> None:
    ds, ss, rs = _setup(tmp_path)
    doc = ds.upload_pdf("a.pdf", build_pdf_bytes(pages=["Baseline models and the proposed classifier are compared by parameters and accuracy. " * 3], title="A")).document
    ss.index_document(doc.id)
    q = "Which GPU did the baseline and proposed classifier use for parameters and accuracy?"
    top = ss.search(q, top_k=1, document_ids=[doc.id])[0].score
    assert rs.answer_question(q, document_ids=[doc.id], min_score=top * 1.5).has_sufficient_evidence is False


def test_coverage_relaxation_is_hash_only_and_default_thresholds_unchanged() -> None:
    assert ev.full_coverage_factor_for("hash-512") == 0.5
    assert ev.full_coverage_factor_for("local:all-MiniLM-L6-v2") == 1.0
    assert ev.full_coverage_factor_for("gemini:text-embedding-004") == 1.0
    assert ev.min_score_for("local:all-MiniLM-L6-v2") == 0.28 and ev.min_score_for("hash-512") == 0.10
