"""Stage 14 Batch 8 regression tests."""
import pymupdf
import pytest

from research_assistant.documents.exceptions import InvalidPDFError
from research_assistant.documents.processor import extract_pdf_content, sanitize_filename, validate_pdf_bytes
from research_assistant.rag import evidence as ev
from tests.test_rag_service import _setup


def _pdf(title: str, body: str) -> bytes:
    doc = pymupdf.open()
    doc.new_page().insert_textbox((72, 72, 520, 700), body)
    doc.set_metadata({"title": title})
    return doc.tobytes()


def test_non_latin_filename_is_kept():  # D13-09
    assert sanitize_filename("پاکستان کا سمندر.pdf") == "پاکستان_کا_سمندر.pdf"
    assert sanitize_filename("../a<b>.pdf") == "a_b_.pdf"
    assert len(sanitize_filename("س" * 300 + ".pdf").encode()) <= 184


@pytest.mark.parametrize("prefix", [b"PK\x03\x04", b"MZ", b"\x89PNG"])
def test_polyglot_prefix_is_rejected(prefix):  # D13-13
    with pytest.raises(InvalidPDFError):
        validate_pdf_bytes(prefix + b"x%PDF-1.7\n", "a.pdf", 10**6)


def test_junk_before_header_still_accepted():
    assert validate_pdf_bytes(b"\n\njunk%PDF-1.7\n", "a.pdf", 10**6) == "a.pdf"


@pytest.mark.parametrize("answer", [
    "The provided passages do not say how many GPUs were used.",
    "I cannot determine the number of GPUs from these excerpts.",
    "There is no information about GPUs in the passages.",
    "This is not mentioned in the provided text.",
])
def test_reworded_refusal(answer):  # D9-10
    assert ev.looks_like_refusal(answer)


@pytest.mark.parametrize("answer", [
    "The paper does not report latency [p. 3].",
    "The model was trained on 8 GPUs [p. 7].",
    "The passages do not state the cost, but training took 3.5 days [p. 7].",
])
def test_findings_are_not_refusals(answer):
    assert not ev.looks_like_refusal(answer)


def test_superscript_exponent_is_marked(tmp_path):  # D13-06
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_htmlbox((72, 72, 520, 200), "The loss is 10<sup>-4</sup> and E = mc<sup>2</sup> with index x2.")
    path = tmp_path / "s.pdf"
    doc.save(path)
    text = extract_pdf_content(path).pages[0].text
    assert "10^" in text and "mc^2" in text and "x2" in text


def _fanout_pdf(levels: int, leaf: bytes) -> bytes:
    """One page drawing `leaf` 10**levels times through nested form XObjects."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Ordinary page text.")

    def form(stream: bytes, child: int | None) -> int:
        xref = doc.get_new_xref()
        res = f"<</XObject<</X {child} 0 R>>>>" if child else "<<>>"
        doc.update_object(xref, f"<</Type/XObject/Subtype/Form/BBox[0 0 595 842]/Resources{res}>>")
        doc.update_stream(xref, stream)
        return xref

    top = form(leaf, None)
    for _ in range(levels):
        top = form(b"q /X Do Q\n" * 10, top)
    kind, value = doc.xref_get_key(page.xref, "Resources")
    owner, key = (int(value.split()[0]), "XObject") if kind == "xref" else (page.xref, "Resources/XObject")
    doc.xref_set_key(owner, key, f"<</X {top} 0 R>>")
    contents = page.get_contents()[0]
    doc.update_stream(contents, doc.xref_stream(contents) + b"\n/X Do\n")
    return doc.tobytes()


def test_nested_form_fanout_is_refused(tmp_path):  # D13-04
    path = tmp_path / "f.pdf"
    path.write_bytes(_fanout_pdf(5, b"BT /F1 2 Tf (x) Tj ET"))
    with pytest.raises(InvalidPDFError, match="nested content"):
        extract_pdf_content(path)


def test_repeated_chart_markers_are_allowed(tmp_path):
    path = tmp_path / "m.pdf"
    path.write_bytes(_fanout_pdf(5, b"0 0 1 1 re f"))
    assert "Ordinary page text." in extract_pdf_content(path).pages[0].text


def test_same_title_upload_is_warned_and_labelled(tmp_path):  # CI-01
    docs, search, rag = _setup(tmp_path)
    title = "A Study of Tidal Gauge Calibration"
    real = docs.upload_pdf("real.pdf", _pdf(title, "The calibration array uses six tidal gauges. " * 5)).document
    assert not any("same title" in w for w in real.quality_warnings)
    fake = docs.upload_pdf("fake.pdf", _pdf(title, "The calibration array uses two tidal gauges. " * 5)).document
    assert any("same title" in w and "real.pdf" in w for w in fake.quality_warnings)
    for d in (real, fake):
        search.index_document(d.id)
    answer = rag.answer_question("How many tidal gauges does the calibration array use?").answer
    assert f"{title} (real.pdf)" in answer and f"{title} (fake.pdf)" in answer
    assert len(set(rag.compare_papers([real.id, fake.id]).paper_titles.values())) == 2


def test_escaped_xobject_name_does_not_evade_the_limit(tmp_path):  # D13-04
    path = tmp_path / "e.pdf"
    data = _fanout_pdf(5, b"BT /F1 2 Tf (x) Tj ET")
    doc = pymupdf.open(stream=data, filetype="pdf")
    for xref in range(1, doc.xref_length()):
        if doc.xref_is_stream(xref) and b"/X Do" in doc.xref_stream(xref):
            doc.update_stream(xref, doc.xref_stream(xref).replace(b"/X Do", b"/#58 Do"))
    doc.save(path)
    with pytest.raises(InvalidPDFError, match="nested content"):
        extract_pdf_content(path)
