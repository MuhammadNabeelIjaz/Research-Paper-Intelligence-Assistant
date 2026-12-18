"""Stage 14 Batch 15: comparison defects D9-08, D9-09, D11-02, D11-03, D10-08."""

from __future__ import annotations

from research_assistant.rag import evidence as ev
from tests.test_document_evidence_and_metadata import _chunk, _two_papers


def test_focus_does_not_replace_the_field_evidence():
    chunks = [
        _chunk(0, "The corpus contains 48,000 samples and the test set is a held-out split of everything the stations recorded.", "Setup"),
        _chunk(1, "Warm-up warm-up schedule effect of learning-rate warm-up is discussed at length here.", "Notes"),
    ]
    picked = ev.select_field_evidence(chunks, "dataset", focus_tokens=["effect", "learning", "rate", "warm"])
    assert picked.chunk.chunk_index == 0


def test_focus_alone_is_not_evidence():
    chunks = [_chunk(0, "Warm-up schedule effect of learning-rate warm-up is discussed at length in this note.", "Notes")]
    assert ev.select_field_evidence(chunks, "dataset", focus_tokens=["warm"]) is None


def test_conflict_shows_and_cites_both_papers(tmp_path):
    rag, a, b = _two_papers(tmp_path)
    conflict = rag.compare_papers([a.id, b.id]).conflicts[0]
    assert {c.document_id for c in conflict.citations} == {a.id, b.id}
    assert "0.412" in conflict.description


def test_qa_warns_when_the_answer_uses_disputing_papers(tmp_path):
    rag, a, b = _two_papers(tmp_path)
    for doc in (a, b):
        rag._search.index_document(doc.id)
    answer = rag.answer_question("Does warm-up change test RMSE on the tide benchmark?", document_ids=[a.id, b.id])
    assert any(w.startswith("Possible disagreement") for w in answer.warnings)
    alone = rag.answer_question("Does warm-up change test RMSE on the tide benchmark?", document_ids=[a.id])
    assert not any(w.startswith("Possible disagreement") for w in alone.warnings)


def test_synthesis_names_shared_and_differing_terms():
    text = ev.describe_overlap({
        "A": {"Datasets": "We use SYN-Tide-12.", "Key Findings": "RMSE 0.4 and MAE 0.3."},
        "B": {"Datasets": "Trained on SYN-Tide-12.", "Key Findings": "RMSE 0.5."},
    })
    assert "Dataset names in every paper's passages: SYN-Tide-12." in text
    assert "Metric names in every paper's passages: RMSE." in text
    assert "A: MAE" in text and "agree" not in text


def test_quantity_missing_from_the_papers_is_reported():
    texts = ["The model has 41,000 parameters and a ratio of 4.2 to 1 on 12 stations."]
    assert ev.unseen_quantities("Why does S01 need 41 million parameters for a 9.7 to 1 ratio?", texts) == ["41 million", "9.7"]
    assert ev.unseen_quantities("Do 41,000 parameters give 4.2 to 1 on 12 stations?", texts) == []


def test_runner_up_passages_are_offered_to_a_model():
    chunks = [_chunk(i, f"The dataset number {i} contains {i}000 samples in a benchmark split of hourly station recordings.", "Data") for i in range(1, 6)]
    assert len(ev.top_field_chunks(chunks, "dataset")) == 3
