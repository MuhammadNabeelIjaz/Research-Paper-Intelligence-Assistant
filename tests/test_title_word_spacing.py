"""Title inference must keep word spaces that a PDF expresses as separate spans.

Found on the real corpus: RAG survey p.1 gave "Retrieval-AugmentedGenerationforLarge". Its title line is one
line made of spans, and the space characters are whitespace-only spans. The old join skipped whitespace-only
spans and joined the rest with nothing, so no space survived. A positional gap between spans is also a word space,
while a span split inside a word has no gap and must stay joined.

The page is a stub with the same span structure as that PDF, because a page built with insert_text puts each
run on its own line and so does not exercise the span join.
"""

from research_assistant.documents.processor import _infer_title_from_first_page


class _Rect:
    width = 595.0
    height = 842.0


class _StubPage:
    rect = _Rect()

    def __init__(self, title_lines: list[list[tuple[float, float, str]]], body_size: float = 9.0) -> None:
        self._blocks = []
        y = 90.0
        for spans in title_lines:
            self._blocks.append(_line_block(y, 22.0, spans))
            y += 30.0
        for row in range(1, 30):
            self._blocks.append(_line_block(200.0 + row * 14, body_size, [(60.0, 60.0 + 4.5 * 40, "Body paragraph line of ordinary small text here now.")]))

    def get_text(self, kind: str = "text", *args, **kwargs):
        assert kind == "dict"
        return {"blocks": self._blocks}


def _line_block(y: float, size: float, spans: list[tuple[float, float, str]]) -> dict:
    return {
        "type": 0,
        "lines": [{
            "bbox": (spans[0][0], y - size, spans[-1][1], y),
            "spans": [{"bbox": (x0, y - size, x1, y), "size": size, "text": text} for x0, x1, text in spans],
        }],
    }


def test_title_keeps_word_spaces_expressed_as_whitespace_spans() -> None:
    line = [
        (96.0, 302.0, "Retrieval-Augmented"),
        (302.0, 310.0, " "),
        (310.0, 416.0, "Generation"),
        (416.0, 425.0, " "),
        (425.0, 453.0, "for"),
    ]
    title = _infer_title_from_first_page(_StubPage([line]))

    assert title == "Retrieval-Augmented Generation for"


def test_title_keeps_a_word_split_into_spans_without_a_gap() -> None:
    line = [
        (96.0, 150.0, "Lan"),
        (150.0, 210.0, "guage"),
        (216.0, 260.0, "Models"),
    ]
    title = _infer_title_from_first_page(_StubPage([line]))

    assert title == "Language Models"
