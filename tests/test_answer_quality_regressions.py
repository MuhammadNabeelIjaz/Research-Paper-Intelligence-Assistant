"""Regression tests for the answer-quality fixes (review findings: stemming, extractive selection,
citation-to-answer consistency, framing-word refusals and multi-paper ordering)."""

from research_assistant.rag import evidence as ev
from research_assistant.rag.service import RAGService, _best_passage_per_paper_first
from research_assistant.search.models import SearchResult


def _result(doc: str, text: str, idx: int = 0, score: float = 0.9) -> SearchResult:
    return SearchResult(
        chunk_id=f"{doc}-{idx}", document_id=doc, chunk_index=idx, filename=f"{doc}.pdf", title=f"Paper {doc}",
        year=2020, page_start=idx + 1, page_end=idx + 1, section=None, text=text, score=score,
    )


# --- stemming ---------------------------------------------------------------------------------

def test_assess_family_shares_one_stem():
    """The old suffix rule turned 'assess' into 'asses' while 'assesses' became 'assess'."""
    assert {ev.stem(w) for w in ("assess", "assesses", "assessed", "assessing")} == {"assess"}


def test_propose_and_study_families_share_one_stem():
    assert {ev.stem(w) for w in ("propose", "proposed", "proposes")} == {"propos"}
    assert {ev.stem(w) for w in ("study", "studies", "studied")} == {"study"}


def test_plural_and_ss_endings_are_not_stripped_wrongly():
    assert ev.stem("classes") == "class"
    assert ev.stem("corpus") == "corpus"
    assert ev.stem("analysis") == "analysis"


# --- framing words and refusals --------------------------------------------------------------

def test_question_framing_words_are_not_distinctive_terms():
    terms = ev.content_terms("Where must the answer sit for models to use it best?")
    assert "sit" not in terms
    terms = ev.content_terms("Does the paper acknowledge the training cost and imply newer benchmarks?")
    assert not {"acknowledg", "acknowledge", "imply", "newer"} & set(terms)


def test_answerable_question_with_framing_words_is_not_refused():
    """'acknowledge' and 'imply' were distinctive terms absent from the papers, so answerable questions
    were refused (owner's round-1 Q8/Q10)."""
    question = "Does the paper acknowledge the training cost?"
    passage = "The training cost of the model is twelve GPU-days on a single machine."
    result = ev.assess_question_evidence(
        question, [passage], [0.9], min_score=0.1, corpus_vocab=frozenset({"train", "cost", "gpu", "machin"}),
    )
    assert result.sufficient, result.reason


def test_absent_topic_term_is_still_refused():
    """The fix must not remove refusals for terms that really are absent from the papers."""
    result = ev.assess_question_evidence(
        "What accuracy does the model reach on the SQuAD benchmark?",
        ["The model is trained on a corpus of images."], [0.9], min_score=0.1,
        corpus_vocab=frozenset({"model", "trained", "corpus", "imag"}),
    )
    assert not result.sufficient


# --- sentence selection under a budget ---------------------------------------------------------

def test_best_sentences_never_cuts_a_selected_sentence_mid_way():
    """Previously two selected sentences were joined and then cut at 400 characters, so the second was
    truncated or lost. Now a sentence that does not fit is skipped and the chosen ones are whole."""
    alpha = "The alpha setting uses " + "alpha words " * 20 + "for training."  # about 276 characters
    beta = "The beta setting uses " + "beta words " * 20 + "for evaluation."  # about 276 characters
    gamma = "A sentence about unrelated matters that adds nothing to the question."
    text = f"{alpha} {gamma} {beta}"
    out = ev.best_sentences(text, ["alpha", "beta"], max_chars=400)
    assert len(out) <= 400
    assert "..." not in out
    assert out == " ".join(alpha.split())


def test_over_long_sentence_is_windowed_around_the_matched_term():
    """One sentence longer than the budget is reduced to a window around the match, not cut at the start."""
    filler = "filler words describe the setup in detail, " * 12  # no full stop, so one long sentence
    sentence = filler + "the learning rate is 0.001 for all runs" + ", " + filler.rstrip(", ")
    out = ev.best_sentences(sentence, ["learning", "rate"], max_chars=120)
    assert len(out) <= 120
    assert "0.001" in out
    assert out.startswith("...")


# --- extractive answers ------------------------------------------------------------------------

def test_extractive_answer_quotes_relevant_passages_beyond_the_third():
    """Previously only hits[:3] reached the answer, so a value in the fourth passage was lost (owner's Q5/Q7)."""
    filler = "This passage discusses learning in general terms without figures. "
    hits = [_result("a", filler, 0, 0.9), _result("b", filler, 1, 0.8), _result("c", filler, 2, 0.7),
            _result("d", "The optimizer uses a learning rate of 0.001 by default.", 3, 0.6)]
    answer, quoted = RAGService._extractive_answer(hits, "What learning rate does the optimizer use?", {})
    assert "0.001" in answer
    assert quoted[-1].document_id == "d"


def test_extractive_citations_correspond_to_quoted_passages():
    """Citations must be exactly the passages quoted in the answer, one line per passage."""
    hits = [_result("a", "Adam uses a learning rate of 0.001.", 0), _result("b", "Unrelated text about cooking.", 1)]
    answer, quoted = RAGService._extractive_answer(hits, "What learning rate is used?", {})
    lines = [line for line in answer.splitlines() if line.startswith("- ")]
    assert len(lines) == len(quoted)
    assert all(hit.document_id in {"a", "b"} for hit in quoted)


def test_extractive_answer_respects_the_length_budget():
    from research_assistant.rag.service import _EXTRACTIVE_BUDGET_CHARS

    hits = [_result(str(i), ("Learning rate detail for run %d is recorded here with many words " % i) * 6, i)
            for i in range(12)]
    answer, quoted = RAGService._extractive_answer(hits, "What is the learning rate?", {})
    assert len(answer) <= _EXTRACTIVE_BUDGET_CHARS + 50
    assert 1 <= len(quoted) < len(hits)


# --- multi-paper questions ---------------------------------------------------------------------

def test_best_passage_per_paper_leads_so_no_paper_is_crowded_out():
    hits = [_result("a", "x", 0), _result("a", "x", 1), _result("b", "x", 0), _result("a", "x", 2)]
    ordered = _best_passage_per_paper_first(hits)
    assert [h.chunk_id for h in ordered[:2]] == ["a-0", "b-0"]
    assert sorted(h.chunk_id for h in ordered) == sorted(h.chunk_id for h in hits)


# --- provider configuration --------------------------------------------------------------------

RETIRED_GEMINI_MODELS = {"gemini-2.0-flash", "text-embedding-004"}


def test_gemini_defaults_are_not_retired_models():
    """Google's deprecation page lists gemini-2.0-flash (shutdown 1 June 2026) and text-embedding-004
    (shutdown 14 January 2026) as retired. The defaults must not point at them."""
    from research_assistant.rag.llm import create_llm_provider
    from research_assistant.search.embeddings import create_embedding_provider

    llm = create_llm_provider("gemini", api_key="k")
    emb = create_embedding_provider("gemini", model="all-MiniLM-L6-v2", api_key="k")
    assert llm.name.split(":", 1)[1] not in RETIRED_GEMINI_MODELS
    assert emb.name.split(":", 1)[1] not in RETIRED_GEMINI_MODELS


def test_settings_repr_does_not_expose_api_keys():
    from dataclasses import fields
    from pathlib import Path

    from research_assistant.core.config import Settings

    settings = Settings(
        app_name="x", app_env="test", log_level="INFO", data_dir=Path("d"), db_path=Path("d/x.db"),
        pdf_storage_dir=Path("d/pdfs"), max_pdf_size_mb=50, llm_api_key="SECRET-LLM-KEY-123",
        verifier_llm_api_key="SECRET-VERIFIER-KEY-456",
    )
    text = repr(settings)
    assert "SECRET-LLM-KEY-123" not in text
    assert "SECRET-VERIFIER-KEY-456" not in text
    assert settings.llm_api_key == "SECRET-LLM-KEY-123"  # still available to the code that needs it
    assert {f.name for f in fields(Settings) if f.repr is False} == {"llm_api_key", "verifier_llm_api_key"}


def test_which_paper_questions_are_treated_as_cross_paper():
    """'Which paper ... and which paper ...' asks about several papers; the pattern only matched plurals."""
    from research_assistant.rag.service import _CROSS_PAPER_QUERY_RE

    assert _CROSS_PAPER_QUERY_RE.search("Which paper proposes an optimizer, and which paper evaluates on GLUE?")
    assert _CROSS_PAPER_QUERY_RE.search("Which papers use attention?")
    assert not _CROSS_PAPER_QUERY_RE.search("What default values does Adam suggest?")
