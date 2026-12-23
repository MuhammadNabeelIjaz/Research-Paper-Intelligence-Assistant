"""D9-01: model text must be supported by the passages it cites."""
import json
from pathlib import Path

import pytest

from research_assistant.rag.grounding import Passage, supporting_passages
from tests.conftest import build_pdf_bytes
from tests.test_rag_service import _FakeLLM, _setup

PASSAGES = [
    Passage("The encoder is composed of a stack of 6 identical layers.", 3, 3, ("Attention Paper", "a.pdf")),
    Passage("We did not use dropout on the Adam optimizer.", 7, 8, ("Attention Paper", "a.pdf")),
]


@pytest.mark.parametrize("answer", [
    "The encoder is a stack of 6 identical layers [Attention Paper, p. 3].",
    "- The encoder stack has 6 identical layers. [p. 3]",
    "The authors did not use dropout [a.pdf, pp. 7-8].",
    "The encoder is composed of 6 identical layers [1].",
])
def test_supported_answers_pass(answer):
    assert supporting_passages(answer, PASSAGES) is not None


@pytest.mark.parametrize("answer", [
    "The encoder has 99 layers [Imaginary Paper, p. 77].",   # invented fact and source
    "The encoder is a stack of 99 identical layers [p. 3].",  # invented number
    "The encoder is a stack of 6 identical layers [p. 77].",  # wrong page
    "The encoder is a stack of 6 identical layers [Other Paper, p. 3].",  # wrong paper
    "The encoder is a stack of 6 identical layers [p. 7].",   # real page, wrong passage
    "The encoder is a stack of 6 identical layers.",          # no citation
    "The encoder stacks 6 layers [p. 3]. It was trained on ImageNet.",  # uncited extra
    "Quantum annealing improves protein folding [p. 3].",     # insufficient evidence
    "The authors used dropout on the Adam optimizer [p. 7].",  # dropped negation
    "",
])
def test_unsupported_answers_are_rejected(answer):
    assert supporting_passages(answer, PASSAGES) is None


def _library(tmp_path: Path):
    doc_service, search, rag = _setup(tmp_path)
    ids = []
    for name, title, text in (("a.pdf", "Paper A", "Objective: sequence modeling. Method: transformer."),
                              ("b.pdf", "Paper B", "Objective: graph learning. Method: GNN.")):
        doc = doc_service.upload_pdf(name, build_pdf_bytes(pages=[text], title=title)).document
        search.index_document(doc.id)
        ids.append(doc.id)
    return rag, ids


def test_qa_replaces_invented_answer_with_extractive_text(tmp_path: Path):
    rag, _ = _library(tmp_path)
    rag._llm = _FakeLLM("The method uses 99 layers [Imaginary Paper, p. 77].")
    result = rag.answer_question("Which method is a transformer?")
    assert result.used_fallback_mode and "99" not in result.answer and result.warnings


def test_summary_and_compare_reject_invented_values(tmp_path: Path):
    rag, ids = _library(tmp_path)
    fields = ("research_problem", "objective", "method", "dataset", "key_findings", "limitations")
    rag._llm = _FakeLLM(json.dumps({k: "Invented value [p. 99]" for k in fields}))
    summary = rag.summarize_paper(ids[0])
    assert all("Invented" not in getattr(summary, k) for k in fields)
    assert summary.provider == "extractive-fallback" and summary.warnings

    rag._llm = _FakeLLM(json.dumps({
        "rows": [{"dimension": "Methods", "values": {ids[0]: "Invented method [p. 99]"}}],
        "synthesis": "Both papers agree on 99 results.",
        "conflicts": [],
    }))
    comparison = rag.compare_papers(ids)
    methods = next(r for r in comparison.rows if r.dimension == "Methods")
    assert "Invented" not in methods.values_by_paper[ids[0]]
    assert "99" not in comparison.synthesis and len(comparison.warnings) == 2


# Stage 14 Batch 6: distortions that word overlap alone accepted.
@pytest.mark.parametrize("source,claim", [
    ("BERT outperforms GPT on the SQuAD benchmark.", "GPT outperforms BERT on the SQuAD benchmark"),
    ("The system reached recall of 81 percent and precision of 64 percent.",
     "The system reached recall of 64 percent and precision of 81 percent"),
    ("The system reached recall of 81 percent and precision of 64 percent.",
     "The system reached precision of 81 percent"),
    ("Dropout increased validation accuracy in all runs.", "Dropout decreased validation accuracy in all runs"),
    ("Latency was higher than the baseline latency.", "Latency was lower than the baseline latency"),
    ("The method may reduce memory use on some datasets.", "The method reduces memory use on all datasets"),
    ("Smoking was associated with lower sleep quality.", "Smoking causes lower sleep quality"),
])
def test_distorted_paraphrases_are_rejected(source, claim):
    assert supporting_passages(f"{claim} [p. 1].", [Passage(source, 1, 1)]) is None


@pytest.mark.parametrize("source,claim", [
    ("BERT outperforms GPT on the SQuAD benchmark.", "On the SQuAD benchmark, BERT outperforms GPT"),
    ("The system reached recall of 81 percent and precision of 64 percent.",
     "The system reached 81 percent recall and 64 percent precision"),
    ("The system reached recall of 81 percent and precision of 64 percent.",
     "Precision was 64 percent and recall was 81 percent for the system"),
    ("Dropout increased validation accuracy in all runs.", "In all runs, validation accuracy increased with dropout"),
    ("The method may reduce memory use on some datasets.", "On some datasets the method may reduce memory use"),
    ("Latency was higher than the baseline latency.", "The latency exceeded the baseline latency"),
])
def test_valid_paraphrases_still_pass(source, claim):
    assert supporting_passages(f"{claim} [p. 1].", [Passage(source, 1, 1)]) is not None
