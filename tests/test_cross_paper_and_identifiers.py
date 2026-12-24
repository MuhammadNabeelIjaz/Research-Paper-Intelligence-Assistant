"""Round 6: cross-paper questions fetch every named paper, and absent identifiers (CIFAR-100) refuse."""

from research_assistant.rag import evidence as ev
from tests.test_document_evidence_and_metadata import _setup, build_pdf_bytes


def test_identifier_with_longer_number_is_not_satisfied_by_shorter_one():
    assert ev.missing_identifiers("What CIFAR-100 accuracy?", ["we train on CIFAR-10 images"]) == ("CIFAR-100",)
    assert ev.missing_identifiers("What CIFAR-10 accuracy?", ["we train on CIFAR-100 images"]) == ("CIFAR-10",)


def test_identifier_spelling_variants_match():
    texts = ["CIFAR 10 and GPT-3.5-Turbo and ResNet152"]
    assert ev.missing_identifiers("CIFAR-10, GPT-3.5 and ResNet-152 top-5", texts) == ()


def test_cross_paper_question_cites_both_named_papers(tmp_path):
    docs, search, rag = _setup(tmp_path)
    ids = []
    # One paper has many strongly matching pages that would otherwise fill the whole candidate pool.
    pages = [f"The pneumonia study dataset number {i} has chest radiograph data for pneumonia." for i in range(8)]
    for name, title, body in (
        ("a.pdf", "Pneumonia screening", pages),
        ("b.pdf", "Cardiovascular risk", ["The cardiovascular risk study dataset has patient records."]),
    ):
        ids.append(docs.upload_pdf(name, build_pdf_bytes(pages=body, title=title, author="A Person")).document.id)
    for doc_id in ids:
        search.index_document(doc_id)
    answer = rag.answer_question("Compare the datasets in the cardiovascular risk study and the pneumonia study.", top_k=3)
    assert {c.document_id for c in answer.citations} == set(ids), answer.answer


def test_absent_identifier_refuses_in_answer(tmp_path):
    docs, search, rag = _setup(tmp_path)
    doc_id = docs.upload_pdf("c.pdf", build_pdf_bytes(pages=["The residual network reaches high accuracy on CIFAR-10 images."], title="Residual", author="A Person")).document.id
    search.index_document(doc_id)
    assert not rag.answer_question("What accuracy does the residual network reach on CIFAR-100 images?").has_sufficient_evidence
    assert rag.answer_question("What accuracy does the residual network reach on CIFAR-10 images?").has_sufficient_evidence
