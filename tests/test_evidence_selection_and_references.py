"""Stage 14 Batch 12 regression tests."""

from types import SimpleNamespace

import pytest

from research_assistant.chunking.models import DocumentChunk
from research_assistant.rag import evidence as ev
from research_assistant.rag.service import RAGService, _rerank_by_terms


def _hit(text):
    return SimpleNamespace(text=text, document_id="d", title="T", filename="t.pdf", page_start=1, page_end=1)


@pytest.mark.parametrize("question", ["0000 1111 2222", "what is it", "which method and results"])
def test_question_without_distinctive_terms_does_not_crash(question):
    """D14-02: the excerpt length was passed as the focus text."""
    answer = RAGService._synthesize_extractive_qa([_hit("The encoder has six layers. " * 20)], question)
    assert "[T, p. 1]" in answer


def _chunk(text, section, kind="body", index=5):
    return DocumentChunk(
        document_id="d", chunk_index=index, text=text, char_count=len(text),
        page_start=2, page_end=2, section=section, kind=kind,
    )


def test_sentence_under_a_naming_heading_needs_no_keyword():
    """D9-07."""
    chunk = _chunk("3. Approach\n\nThe tool tokenises each log line and stores postings sorted by station.", "3. Approach")
    found = ev.select_field_evidence([chunk], "method")
    assert found.text == "The tool tokenises each log line and stores postings sorted by station."


def test_prior_work_is_not_reported_as_a_limitation():
    """D9-06."""
    chunk = _chunk("Earlier networks cannot process long inputs, which is a constraint of their design.", "2 Related Work")
    assert ev.select_field_evidence([chunk], "limitations") is None


def test_at_sign_in_a_metric_is_not_an_author_block():
    """D9-07: recall@10 was discarded as an e-mail address."""
    chunk = _chunk("The index reaches recall@10 of 0.83 on the collection, well above the plain scan.", "5 Outcome")
    assert "recall@10" in ev.select_field_evidence([chunk], "key_findings").text


def test_numbered_reference_is_found_in_the_reference_list_only():
    """D9-05."""
    body = _chunk("[4] is discussed in the text above and this is not the entry itself at all.", "1 Intro")
    refs = _chunk("[3] A. One. First.\n[4] N. Two. Second paper,\n2019.\n[5] C. Three.", "References", "references")
    assert ev.asked_reference("Which work does the paper cite as reference [4]?") == 4
    assert ev.asked_reference("What does Table 4 show?") is None
    assert ev.find_reference_entry([body, refs], 4)[0] == "N. Two. Second paper, 2019."
    assert ev.find_reference_entry([body], 4) is None


def test_passage_with_the_rare_question_term_is_ranked_first():
    """D9-04."""
    weak = SimpleNamespace(text="The model was trained for many steps.", score=0.30)
    strong = SimpleNamespace(text="The warmup schedule was trained for 4000 steps.", score=0.25)
    assert _rerank_by_terms("How long was the warmup?", [weak, strong])[0] is strong
