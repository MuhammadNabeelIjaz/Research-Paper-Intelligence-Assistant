"""Shared evidence-selection layer for Q&A, summaries and comparison (Stage 6, F2/F5/F7).

Replaces three separate crude selectors (one absolute similarity threshold for Q&A and a
keyword *set-overlap* counter for summary/compare). Everything here is deterministic and keyless,
so it behaves identically under any embedding/LLM provider; embedding-specific calibration is
limited to ``PROVIDER_MIN_SCORE``.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field

from research_assistant.chunking.models import DocumentChunk

# --------------------------------------------------------------------------------------------
# Tokenisation
# --------------------------------------------------------------------------------------------
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_SENT_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\[(])|\n{2,}")

STOPWORDS = frozenset(
    """a an and are as at be been being but by can could did do does doing for from had has have how i if in into is it its
    me more most much many no not of on or our out over so than that the their them then there these they this those to
    too up us use used using very was we were what when where which who whom whose why will with within without would
    you your also both each either other such only same some any all about after again against between during before
    above below should shall may might must off per via vs versus""".split()
)
# Generic research vocabulary: matches almost every paper, so it carries no evidence of topical overlap.
# The last line holds question-framing verbs (e.g. "where must the answer sit"), which are not topical.
GENERIC_TERMS = frozenset(
    """paper papers study studies work works approach method methods model models result results show shows shown
    propose proposed present presents described describe authors author research achieve achieves achieved report
    reports reported measure measured evaluate evaluated evaluation make makes made give gives given find found
    base based number high low size type kind value values specific two three one
    reach reaches show shows large larger largest small list lists compare compares comparison according accord
    cite cites cited reference references build builds built wrote write written title titled document documents
    year years publish published prove proves behind note notes report reports give state states mention mentions
    differ differs difference describe describes name named first second third last largest highest lowest best
    whether instruction instructions
    sit acknowledge imply newer suggest explain discuss assess indicate identify say tell""".split()
)


_SPELLING_RE = re.compile(r"(isation|ise|iser|ising|ised|ises)$")


def _normalise_spelling(t: str) -> str:
    """Map British -is- spellings to the -iz- forms (tokeniser/tokenizer, normalise/normalize). Applied to question and paper tokens alike."""
    if len(t) > 5 and _SPELLING_RE.search(t):
        return _SPELLING_RE.sub(lambda m: {"isation": "ization", "ise": "ize", "iser": "izer", "ising": "izing", "ised": "ized", "ises": "izes"}[m.group(1)], t)
    return t


def stem(token: str) -> str:
    """A light suffix stripper applied identically to question and paper text.

    ``-ies``/``-ied`` become ``-y`` (``studied`` meets ``study``). Words ending in ``ss``, ``us`` or ``is`` keep their ending, so ``assess`` and ``assesses`` share one
    stem (the old rule turned ``assess`` into ``asses``). A trailing ``e`` is dropped so that ``propose``,
    ``proposed`` and ``proposes`` meet at one stem.
    """
    t = _normalise_spelling(token.lower())
    if len(t) > 6 and t.endswith("ing"):
        base = t[:-3]
    elif len(t) > 4 and t.endswith(("ies", "ied")):
        base = t[:-3] + "y"  # studies, studied -> study; implies -> imply
    elif len(t) > 5 and t.endswith("ed"):
        base = t[:-2]
    elif t.endswith(("ss", "us", "is")):
        base = t
    elif len(t) > 4 and t.endswith("es") and t[-3] in "sxz":
        base = t[:-2]
    elif len(t) > 3 and t.endswith("s"):
        base = t[:-1]
    else:
        base = t
    if len(base) > 4 and base.endswith("e"):
        base = base[:-1]
    return base


GENERIC_STEMS = frozenset(stem(t) for t in GENERIC_TERMS)


def tokens(text: str) -> list[str]:
    return [stem(t) for t in _TOKEN_RE.findall(text.lower())]


_DOC_CODE_RE = re.compile(r"^[a-z]\d{1,3}$|^\d+$")
_BIBLIO_RE = re.compile(r"(?i)\breferences?\b|\bcit(?:e|es|ed|ation|ations)\b|\[\d+\]|\bbibliograph|\bcited (?:by|in)\b")


def is_bibliographic_query(text: str) -> bool:
    """Queries about the reference list itself may search reference chunks; all others skip them."""
    return bool(_BIBLIO_RE.search(text))


# Wording that asks for a kind of answer and names no topic: papers answer "how long" with "11 hours"
# and "what percentage" with "57 percent" or "57%".
_QUESTION_PHRASING_RE = re.compile(r"\bhow long\b|\b(?:what|which) percentage\b|\bby what percentage\b")


def content_terms(question: str) -> list[str]:
    """Distinctive (stop-word-free, non-generic) stemmed terms of a question, deduplicated."""
    seen: dict[str, None] = {}
    for raw in _TOKEN_RE.findall(_QUESTION_PHRASING_RE.sub(" ", question.lower())):
        if raw in STOPWORDS or raw in GENERIC_TERMS or stem(raw) in GENERIC_STEMS or len(raw) < 3 or _DOC_CODE_RE.match(raw):
            continue
        seen.setdefault(stem(raw), None)
    return list(seen)


# --------------------------------------------------------------------------------------------
# F2: evidence sufficiency for Q&A
# --------------------------------------------------------------------------------------------
# Per-provider minimum cosine similarity. Only the hash value was examined (Stage 4/5, M01);
# the others are the original author's default and are UNCALIBRATED (no MiniLM/Gemini run was possible).
PROVIDER_MIN_SCORE = {"hash": 0.10, "default": 0.28}
# D1 (hash only): when every distinctive question term occurs in the searched papers, accept passages scoring >= factor x threshold.
# Deliberately NOT applied to the default/MiniLM/Gemini thresholds (uncalibrated; owner-approved hash-only variant).
FULL_COVERAGE_SCORE_FACTOR = {"hash": 0.5, "default": 1.0}
ABSENT_TERM_FRACTION = 0.25  # share of distinctive terms missing from the whole scope that makes a question unanswerable


def full_coverage_factor_for(embedding_name: str | None) -> float:
    return FULL_COVERAGE_SCORE_FACTOR["hash"] if str(embedding_name or "").startswith("hash-") else FULL_COVERAGE_SCORE_FACTOR["default"]


def min_score_for(embedding_name: str | None) -> float:
    return PROVIDER_MIN_SCORE["hash"] if str(embedding_name or "").startswith("hash-") else PROVIDER_MIN_SCORE["default"]


@dataclass(frozen=True)
class EvidenceAssessment:
    sufficient: bool
    reason: str
    coverage: float | None = None
    missing_terms: tuple[str, ...] = ()


def assess_question_evidence(
    question: str,
    hit_texts: Sequence[str],
    hit_scores: Sequence[float],
    *,
    min_score: float,
    corpus_vocab: frozenset[str] | set[str] | None = None,
) -> EvidenceAssessment:
    """Decide whether retrieved passages can support an answer.

    (1) At least one passage must clear the provider similarity threshold.
    (2) If the vocabulary of the searched papers is known, distinctive question terms that occur *nowhere* in
    those papers (e.g. "GPU", "PubMedQA", "energy") mean the fact cannot be in them. Terms absent only from
    the top passages are NOT penalised (a first attempt that did so refused many answerable questions).
    Limit: a question whose terms all exist in the papers but whose fact is absent (Q24-style "missing
    section") is not caught by this lexical check.
    """
    relevant = [t for t, s in zip(hit_texts, hit_scores) if s >= min_score]
    if not relevant:
        return EvidenceAssessment(False, "no passage reached the similarity threshold")
    terms = content_terms(question)
    if not terms or corpus_vocab is None:
        return EvidenceAssessment(True, "no vocabulary check applied", None)
    missing = tuple(t for t in terms if t not in corpus_vocab)
    frac = len(missing) / len(terms)
    # Round 6 tried "any absent term refuses": it over-refuses paraphrase verbs (e.g. "change" in a question
    # answerable from "lowers"/"raised"), so the original threshold is kept. See the xfail in tests/test_absent_term_gate.py.
    if missing and (len(missing) >= 2 or frac >= ABSENT_TERM_FRACTION):
        return EvidenceAssessment(
            False,
            "the uploaded papers never mention: " + ", ".join(missing),
            round(1 - frac, 2),
            missing,
        )
    return EvidenceAssessment(True, "terms present in the papers", round(1 - frac, 2), missing)


# A letters-then-number identifier (CIFAR-100, GPT-3.5, ResNet152). content_terms drops bare numbers,
# so "CIFAR-100" would otherwise be satisfied by "CIFAR-10" text.
_IDENTIFIER_RE = re.compile(r"(?<![A-Za-z0-9])([A-Za-z]{2,})[-\u2010\u2011\u2013]?(\d+(?:\.\d+)?)(?![A-Za-z0-9])")


_NOT_IDENTIFIERS = frozenset({"top", "hit", "recall", "precision", "table", "figure", "fig", "section", "page"})


def missing_identifiers(question: str, texts: Iterable[str]) -> tuple[str, ...]:
    """Identifiers named in the question that occur nowhere in the searched text (spacing/hyphen lenient)."""
    wanted = {
        m.group(0): re.compile(
            rf"(?<![a-z]){re.escape(m.group(1).lower())}[\s\-\u2010\u2011\u2013_]*{re.escape(m.group(2))}(?!\d)"
        )
        for m in _IDENTIFIER_RE.finditer(question)
        if m.group(1).lower() not in _NOT_IDENTIFIERS
    }
    for text in texts:
        if not wanted:
            break
        lowered = unicodedata.normalize("NFKC", text).lower()
        for name in [n for n, pattern in wanted.items() if pattern.search(lowered)]:
            del wanted[name]
    return tuple(wanted)


_REFUSAL_RE = re.compile(
    r"(?is)^\W*(?:insufficient[_ ]evidence|(?:the )?(?:uploaded |provided )?(?:papers|passages|sources|documents)?\s*"
    r"(?:do(?:es)? not|don't|doesn't)\s+(?:contain|provide|include|have|state|report|mention)\b[^.]{0,80}(?:evidence|information|answer))"
)


# D9-10: reworded refusals. The subject must be the passages or the model itself, so that a finding
# such as "the paper does not report latency" stays an answer.
_SRC = r"(?:(?:provided|retrieved|uploaded|given|supplied) (?:text|papers?|documents?|information)|passages?|excerpts?|sources|context)"
_REWORDED_REFUSAL_RE = re.compile(
    rf"(?i)^\W*(?:(?:the |these )?(?:(?:provided|retrieved|uploaded|given|supplied) )?{_SRC}\s+(?:do(?:es)? not|don't|doesn't)\s+"
    r"(?:say|specify|address|discuss|cover|indicate|give|report|mention|state|contain|provide|include|describe)\b"
    r"|I (?:cannot|can't|could not|couldn't|am unable to|was unable to) (?:answer|determine|find|tell|confirm|identify)\b"
    rf"|there is no (?:information|mention|evidence|details?)\b[^.]{{0,80}}\b(?:in|within) (?:the|these) {_SRC}"
    rf"|[^.]{{0,100}}\b(?:is|are) not (?:mentioned|specified|stated|reported|discussed|addressed|given|provided) "
    rf"(?:in|by) (?:the|these|any of the) {_SRC})"
)


def looks_like_refusal(answer: str) -> bool:
    """True when a model answer is itself a statement of insufficient evidence (LLM mode, Q2)."""
    head = answer.strip()[:240]
    short = len(answer.strip()) <= 300 and not re.search(r"(?i)\b(but|however|although|though)\b", answer)
    return bool(
        (short and _REWORDED_REFUSAL_RE.search(head))
        or _REFUSAL_RE.search(head)
        or re.search(r"(?i)\b(insufficient evidence|not enough evidence|cannot be answered from)\b", head)
    )


def _focus_window(sentence: str, terms: Sequence[str], max_chars: int) -> str:
    """A window of one over-long sentence centred on the first matched term, marked with ellipses."""
    lower = sentence.lower()
    hits = [lower.find(t) for t in terms if t and t in lower]
    pos = min(hits) if hits else 0
    width = max(1, max_chars - 6)  # room for the two ellipses
    start = max(0, min(pos - width // 3, len(sentence) - width))
    end = min(len(sentence), start + width)
    body = sentence[start:end].strip()
    return ("..." if start > 0 else "") + body + ("..." if end < len(sentence) else "")


def best_sentences(text: str, terms: Sequence[str], *, max_sentences: int = 3, max_chars: int = 400) -> str:
    """Pick the sentences of ``text`` that best overlap the question terms (extractive Q&A).

    Sentences are added in score order while they fit the ``max_chars`` budget, and the chosen ones are
    returned in document order. A selected sentence is never cut off at the end; only a single sentence
    longer than the whole budget is reduced to a window around the matched term.
    """
    sentences = [" ".join(s.split()) for s in _SENT_SPLIT_RE.split(" ".join(text.split("\n\n"))) if s and s.strip()]
    if not sentences:
        return " ".join(text.split())[:max_chars]
    termset = set(terms)
    scored = [(len(termset & set(tokens(s))), i, s) for i, s in enumerate(sentences) if len(s) >= 25]
    scored = [x for x in scored if x[0] > 0] or [(0, i, s) for i, s in enumerate(sentences[:2])]
    chosen: list[tuple[int, str]] = []
    used = 0
    for _, i, s in sorted(scored, key=lambda x: (-x[0], x[1])):
        if len(chosen) >= max_sentences:
            break
        extra = len(s) + (1 if chosen else 0)
        if used + extra <= max_chars:
            chosen.append((i, s))
            used += extra
        elif not chosen:
            return _focus_window(s, terms, max_chars)
    if not chosen:
        return _focus_window(sentences[0], terms, max_chars)
    return " ".join(s for _, s in sorted(chosen))


# D9-05: "reference [4]" is looked up by number; digits are never search terms.
_REFERENCE_ASK_RE = re.compile(r"(?i)\b(?:reference|ref\.|citation)\s*(?:number\s+|no\.\s*)?\[?(\d{1,3})\b\]?")


def asked_reference(question: str) -> int | None:
    match = _REFERENCE_ASK_RE.search(question)
    return int(match.group(1)) if match else None


def find_reference_entry(chunks: Sequence[DocumentChunk], number: int) -> tuple[str, DocumentChunk] | None:
    """The reference-list entry starting "[n]", from the references section only."""
    entry = re.compile(rf"(?ms)^[ \t]*\[{number}\][ \t]*(.+?)(?=^[ \t]*\[\d{{1,3}}\]|\n[ \t]*\n|\Z)")
    found = [
        (" ".join(m.group(1).split()), chunk)
        for chunk in chunks
        if chunk.kind == "references"
        for m in entry.finditer(chunk.text)
    ]
    return max(found, key=lambda x: len(x[0])) if found else None


# --------------------------------------------------------------------------------------------
# F7: field evidence selection (summary fields and comparison dimensions)
# --------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class FieldSpec:
    sections: re.Pattern[str]
    cues: tuple[re.Pattern[str], ...]
    numeric_bonus: bool = False
    fallback_to_abstract: bool = False


def _rx(*patterns: str) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(p, re.IGNORECASE) for p in patterns)


FIELD_SPECS: dict[str, FieldSpec] = {
    "research_problem": FieldSpec(
        re.compile(r"abstract|introduction|motivation|background|problem", re.I),
        _rx(r"\bproblem\b", r"\bchallenge", r"\bhowever\b", r"\bremains?\b", r"\blimited\b", r"\bexisting\b",
            r"\black", r"\bdifficult", r"\bobstacle", r"\bstruggle", r"\bunsolved|open problem", r"\bgap\b",
            r"\binconsistent", r"\bhard to\b", r"\bnot (?:well )?understood", r"\bmiss(?:es|ed)?\b", r"\binconsistently\b"),
        fallback_to_abstract=True,
    ),
    "objective": FieldSpec(
        re.compile(r"abstract|introduction|motivation|goal|objective", re.I),
        _rx(r"\bwe (?:aim|propose|present|study|investigate|introduce|test|measure|examine|evaluate|describe|ask|repeat|explore|develop|track)\b",
            r"\bour (?:objective|goal|aim|purpose|contribution)", r"\bthe (?:goal|aim|objective|purpose) of\b",
            r"\bthis (?:paper|work|study|note|report)\b", r"\bto (?:measure|test|determine|investigate|evaluate) whether\b"),
        fallback_to_abstract=True,
    ),
    "method": FieldSpec(
        re.compile(r"method|approach|model|architecture|design|setup|implementation|system|procedure|protocol", re.I),
        _rx(r"\bwe (?:use|train|implement|apply|adopt|employ|build|compute|replace|stack)\b", r"\bconsists? of\b",
            r"\barchitecture\b", r"\balgorithm\b", r"\bprocedure\b", r"\bis (?:composed|trained|computed|defined) \w*",
            r"\bcompress|\bencode|\bstacks?\b", r"\bproposed (?:pattern|scheme|approach|method|model|algorithm)\b", r"\bour (?:model|method|approach|system)\b", r"\bmethod(?:ology)?\b"),
    ),
    "dataset": FieldSpec(
        re.compile(r"experiment|data|evaluation|setup|benchmark|corpus", re.I),
        _rx(r"\bdata ?sets?\b", r"\bcorpus\b", r"\bbenchmark\b", r"\btrained on\b", r"\bevaluated on\b", r"\btest set\b",
            r"\btraining (?:set|data)\b", r"\btested on\b", r"\bcollection of\b", r"\bsplit\b", r"\bsamples?\b", r"\bexamples\b", r"\bsentence pairs\b"),
        numeric_bonus=True,
    ),
    "evaluation_metrics": FieldSpec(
        re.compile(r"evaluation|experiment|result|metric", re.I),
        _rx(r"\bmetrics?\b", r"\baccuracy\b", r"\bf1\b", r"\bbleu\b", r"\brmse\b|\bmae\b|\bmse\b", r"\bprecision\b|\brecall\b",
            r"\bperplexity\b", r"\bexact match\b", r"\blatency\b", r"\bscore\b", r"\bmeasured (?:by|using|in)\b"),
        numeric_bonus=True,
    ),
    "key_findings": FieldSpec(
        re.compile(r"result|finding|conclusion|evaluation|discussion|abstract|summary", re.I),
        _rx(r"\bachiev", r"\boutperform", r"\bimprov", r"\bredu(?:ce|ces|ced|ction)\b", r"\blower(?:s|ed)?\b(?![- ]case)", r"\bincreas",
            r"\bwe (?:find|found|observe|show|conclude)\b", r"\bresults? (?:show|indicate|suggest|demonstrate)\b", r"\breach(?:es|ed)?\b",
            r"\byield", r"\bdegrad", r"\bnew state[- ]of[- ]the[- ]art\b"),
        numeric_bonus=True,
    ),
    "limitations": FieldSpec(
        re.compile(r"limitation|discussion|conclusion|future|threat|caveat", re.I),
        _rx(r"\blimitations?\b", r"\bcaveat", r"\bweakness", r"\bdrawback", r"\bconstraint",
            r"\bcannot\b|\bdid not\b|\bdoes not\b|\bnot (?:been )?(?:tested|evaluated|studied|explored)\b",
            r"\bonly (?:evaluated|tested|on|one|a single|three|two)\b", r"\bleft for future\b", r"\bunclear\b|\bremains to be\b"),
    ),
}
# Comparison dimension -> field spec key
DIMENSION_FIELD: dict[str, str] = {
    "Objectives": "objective",
    "Methods": "method",
    "Datasets": "dataset",
    "Evaluation Metrics": "evaluation_metrics",
    "Key Findings": "key_findings",
    "Limitations": "limitations",
}

_NEGATED_DATASET_RE = re.compile(r"(?i)\b(?:no|not|without|neither|nor|never)\b[^.]{0,40}\b(?:data ?sets?|corpus|benchmark|data)\b")
_PRIOR_WORK_COMPARE_RE = re.compile(r"(?i)\b(?:shares? (?:some )?similarit(?:y|ies) with|similar to (?:prior|previous|existing)|in contrast to (?:prior|previous))\b")
_NOISE_RE = re.compile(r"(?i)[\w.+-]+@[\w-]+\.\w|[})]\s*@|\b(?:university|institute|google|brain|research|department|laborator(?:y|ies)|inc\.)\b.*\b(?:university|institute|google|brain|research|department|laborator(?:y|ies)|inc\.)\b")
_CAPTION_RE = re.compile(r"(?i)^\s*(?:figure|fig\.|table|algorithm)\s+\d+")
_ARTICLE_STOP = 22  # characters below which a sentence is never evidence


@dataclass(frozen=True)
class FieldEvidence:
    text: str
    chunk: DocumentChunk
    score: float
    page_label: str = ""


def _eligible(chunks: Iterable[DocumentChunk]) -> list[DocumentChunk]:
    return [c for c in chunks if c.kind != "references" and len(c.text.strip()) >= 80]


def _sentences(chunk: DocumentChunk) -> list[str]:
    body = chunk.text
    return [s.strip() for s in _SENT_SPLIT_RE.split(body) if s and len(s.strip()) >= _ARTICLE_STOP]


# D9-06/D9-07: a heading that names the field is evidence in itself; some sections never describe this paper.
def _heading(words: str) -> re.Pattern[str]:
    return re.compile(rf"(?i)^\W*(?:[\divx]+(?:\.\d+)*\.?\s+)?(?:our\s+|proposed\s+)?(?:{words})\b")


_NAMING_HEADINGS = {
    "research_problem": _heading(r"problem|motivation|background"),
    "objective": _heading(r"aim|objective|goal"),
    "method": _heading(r"method|approach|model architecture|architecture"),
    "dataset": _heading(r"data\b|dataset|corpus|benchmark"),
    "evaluation_metrics": _heading(r"evaluation metrics?|metrics?"),
    "key_findings": _heading(r"results?|findings?"),
    "limitations": _heading(r"limitations?|caveats?|threats to validity"),
}
_EXCLUDED_SECTIONS = {
    "method": re.compile(r"(?i)related work|prior work|background"),
    "limitations": re.compile(r"(?i)related work|prior work|background|introduction|abstract"),
}
_PROSE_FIELDS = frozenset({"research_problem", "objective", "method", "limitations"})


def _without_heading(sentence: str, section: str | None) -> str:
    if section and sentence.startswith(section):
        return sentence[len(section) :].strip()
    return sentence


def _opening_paragraph(chunk: DocumentChunk) -> str:
    """The first paragraph after this chunk's section heading, if the heading is in the chunk."""
    start = chunk.text.find(chunk.section) if chunk.section else -1
    if start < 0:
        return ""
    return chunk.text[start + len(chunk.section) :].lstrip().split("\n\n")[0]


def select_field_evidence(
    chunks: Sequence[DocumentChunk],
    field_key: str,
    *,
    focus_tokens: Iterable[str] = (),
    max_sentences: int = 2,
    max_chars: int = 320,
) -> FieldEvidence | None:
    """Return the best evidence (1-2 sentences of one chunk) for a field, or None when nothing qualifies.

    ``None`` is the only route to "Not found"/"Not specified": a field is never filled by the first
    chunk of a tie, nor by author blocks, captions or reference lists.
    """
    spec = FIELD_SPECS[field_key]
    focus = {stem(t) for t in focus_tokens if t}
    best: tuple[float, DocumentChunk, list[tuple[float, int, str]]] | None = None
    excluded = _EXCLUDED_SECTIONS.get(field_key)
    for chunk in _eligible(chunks):
        if excluded and chunk.section and excluded.search(chunk.section):
            continue
        named = bool(chunk.section and _NAMING_HEADINGS[field_key].search(chunk.section))
        if named and field_key == "limitations":
            max_sentences, max_chars = max(max_sentences, 4), max(max_chars, 600)
        sec_match = bool(chunk.section and spec.sections.search(chunk.section))
        scored: list[tuple[float, int, str]] = []
        opening = _opening_paragraph(chunk) if named else ""
        for idx, raw_sent in enumerate(_sentences(chunk)):
            sent = _without_heading(raw_sent, chunk.section)
            if len(sent) < _ARTICLE_STOP or (field_key in _PROSE_FIELDS and not re.search(r"[.!?:]\W*(?:\[\d+\])?$", sent)):
                continue
            if _NOISE_RE.search(sent) or _CAPTION_RE.match(sent):
                continue
            if field_key == "dataset" and _NEGATED_DATASET_RE.search(sent):
                continue
            if field_key == "method" and _PRIOR_WORK_COMPARE_RE.search(sent):
                continue
            cue_hits = sum(1 for rx in spec.cues if rx.search(sent))
            focus_hits = len(focus & set(tokens(sent))) if focus else 0
            if cue_hits == 0 and sent not in opening:
                continue
            # Bare negation cues (e.g., "does not") outside limitation/discussion/conclusion sections
            # describe technical behavior rather than paper limitations (D9-06).
            if field_key == "limitations" and not sec_match and not re.search(
                r"(?i)\b(?:limitations?|caveat|weakness|drawback|constraint|only (?:evaluated|tested)|not (?:been )?(?:tested|evaluated|studied|explored)|unclear|remains to be|left for future)\b",
                sent,
            ):
                continue
            # D9-08: the focus only breaks ties; it never makes a sentence evidence for a field.
            score = 2.0 * cue_hits + 0.1 * min(focus_hits, 4)
            if spec.numeric_bonus and re.search(r"\d", sent):
                score += 2.5 if field_key in ("evaluation_metrics", "key_findings") else 1.0
            if sec_match:
                score += 2.0
            if named:
                score += 4.0
            if chunk.page_start == 1 and chunk.chunk_index < 3:
                score += 0.5  # tie-break prior: abstract/intro material is more representative
            scored.append((score, idx, sent))
        if not scored:
            continue
        top = sorted(scored, key=lambda x: (-x[0], x[1]))[:max_sentences]
        chunk_score = top[0][0] + 0.25 * sum(s for s, _, _ in top[1:])
        # strict '>' keeps the earliest chunk on exact ties (deterministic)
        if best is None or chunk_score > best[0]:
            best = (chunk_score, chunk, top)
            best_chars = max_chars
    if best is None:
        if spec.fallback_to_abstract:
            for chunk in _eligible(chunks):
                if chunk.section and re.search(r"abstract", chunk.section, re.I):
                    sents = [
                        _without_heading(s, chunk.section)
                        for s in _sentences(chunk)
                        if not _NOISE_RE.search(s) and re.search(r"[.!?]$", s)  # not a title or author line
                    ]
                    if sents:
                        text = " ".join(sents[:2])
                        return FieldEvidence(_clip(text, max_chars), chunk, 0.5)
        return None
    score, chunk, top = best
    ordered = [s for _, _, s in sorted(top, key=lambda x: x[1])]
    return FieldEvidence(_clip(" ".join(" ".join(s.split()) for s in ordered), best_chars), chunk, score)


def top_field_chunks(
    chunks: Sequence[DocumentChunk], field_key: str, *, focus_tokens: Iterable[str] = (), limit: int = 3
) -> list[DocumentChunk]:
    """The best ``limit`` chunks for a field, best first (D11-02: context for a language model)."""
    rest, found, focus = list(chunks), [], list(focus_tokens)
    while len(found) < limit and (fe := select_field_evidence(rest, field_key, focus_tokens=focus)) is not None:
        found.append(fe.chunk)
        rest = [c for c in rest if c.chunk_index != fe.chunk.chunk_index]
    return found


_METRIC_NAMES = {
    "RMSE": r"\brmse\b", "MAE": r"\bmae\b", "MSE": r"\bmse\b", "BLEU": r"\bbleu\b", "ROUGE": r"\brouge\b",
    "F1": r"\bf1\b", "accuracy": r"\baccuracy\b", "precision": r"\bprecision\b", "recall": r"\brecall\b",
    "perplexity": r"\bperplexity\b", "latency": r"\blatency\b", "exact match": r"\bexact match\b",
}
# A name with at least two capitals, e.g. "SYN-Tide-12" or "SQuAD".
_DATA_NAME_RE = re.compile(r"\b(?=[A-Za-z0-9-]*[A-Z][A-Za-z0-9-]*[A-Z])[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)*\b")
_NOT_DATA_NAMES = frozenset({"GPU", "GPUs", "CPU", "CPUs", "API"}) | frozenset(n.upper() for n in _METRIC_NAMES)


def describe_overlap(passages: dict[str, dict[str, str]]) -> str:
    """D11-03: which dataset and metric names the papers' extracted passages share or do not share.

    ``passages`` maps a paper label to {dimension: extracted text, or "" when nothing was found}.
    Word matching only: it says nothing about whether the results agree."""

    def names(cells: dict[str, str], kind: str) -> set[str]:
        if kind == "Dataset":
            return set(_DATA_NAME_RE.findall(cells.get("Datasets", ""))) - _NOT_DATA_NAMES
        text = f"{cells.get('Evaluation Metrics', '')} {cells.get('Key Findings', '')}".lower()
        return {name for name, rx in _METRIC_NAMES.items() if re.search(rx, text)}

    lines: list[str] = []
    for kind in ("Dataset", "Metric"):
        found = {label: names(cells, kind) for label, cells in passages.items()}
        shared = set.intersection(*found.values()) if found else set()
        if shared:
            lines.append(f"{kind} names in every paper's passages: {', '.join(sorted(shared))}.")
        else:
            lines.append(f"No {kind.lower()} name was found in every paper's passages.")
        others = [f"{label}: {', '.join(sorted(v - shared))}" for label, v in found.items() if v - shared]
        if others:
            lines.append(f"{kind} names not shared by all ({'; '.join(others)}).")
    missing = [
        f"{label}: {', '.join(d for d, text in cells.items() if not text)}"
        for label, cells in passages.items() if not all(cells.values())
    ]
    if missing:
        lines.append(f"No passage found for ({'; '.join(missing)}).")
    lines.append("These are word matches in the extracted passages, not a judgment about the results.")
    return "\n".join(lines)


_QUESTION_NUMBER_RE = re.compile(r"(?<![\w.-])(\d+(?:\.\d+)?)(?:\s*(million|billion|thousand)\b)?(?![\w-]|\.\d)", re.I)
_SCALE_FORMS = {"million": r"(?:million|m\b)", "billion": r"(?:billion|bn\b|b\b)", "thousand": r"(?:thousand|k\b)"}


def unseen_quantities(question: str, texts: Iterable[str]) -> list[str]:
    """D10-08: numbers stated in the question that appear nowhere in the searched papers."""
    body = re.sub(r"(?<=\d),(?=\d{3})", "", " ".join(texts).lower())
    question = re.sub(r"(?<=\d),(?=\d{3})", "", question)
    missing = []
    for number, scale in _QUESTION_NUMBER_RE.findall(question):
        pattern = rf"(?<![\d.]){re.escape(number)}(?!\d|\.\d)"
        if scale:
            pattern += rf"[\s-]*{_SCALE_FORMS[scale.lower()]}"
        if not re.search(pattern, body):
            missing.append(f"{number} {scale}".strip())
    return missing


def _clip(text: str, max_chars: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= max_chars else text[: max_chars - 3].rstrip() + "..."


# --------------------------------------------------------------------------------------------
# F5: conflict signals (deterministic, cue-based; never used to assert absence of conflict)
# --------------------------------------------------------------------------------------------
_CONTRADICTION_CUE_RE = re.compile(
    r"(?i)\b(?:could not (?:reproduce|replicate|confirm)|(?:fail(?:ed|s)?|unable) to (?:reproduce|replicate|confirm)|"
    r"did not (?:reproduce|replicate|confirm|hold)|does not hold|do not hold|contradict\w*|in contrast|contrary to|"
    r"inconsistent with|disagree\w*|refut\w*|not robust|no (?:improvement|benefit|effect)|unlike|conflict\w*|"
    r"opposite|rather than (?:helping|improving))\b"
)


@dataclass(frozen=True)
class ConflictSignal:
    citing_document_id: str
    cited_document_id: str
    sentence: str
    chunk: DocumentChunk


def _surname(authors: str | None) -> str | None:
    if not authors:
        return None
    first = re.split(r"[;,]|\band\b", authors)[0].strip()
    parts = first.split()
    return parts[-1] if parts and len(parts[-1]) > 2 else None


def detect_conflict_signals(
    docs: Sequence[tuple[str, str | None, str | None]],  # (doc_id, title, authors)
    chunks_by_doc: dict[str, Sequence[DocumentChunk]],
) -> list[ConflictSignal]:
    """Find sentences in paper B that name paper A (first-author surname) and carry a contradiction cue."""
    signals: list[ConflictSignal] = []
    for cited_id, _title, authors in docs:
        surname = _surname(authors)
        if not surname:
            continue
        name_rx = re.compile(rf"\b{re.escape(surname)}\b")
        for citing_id, _t2, _a2 in docs:
            if citing_id == cited_id:
                continue
            found = False
            for chunk in _eligible(chunks_by_doc.get(citing_id, ())):
                sents = _sentences(chunk)
                for i, sent in enumerate(sents):
                    if not name_rx.search(sent):
                        continue
                    window = " ".join(sents[max(0, i - 1) : i + 2])
                    if _CONTRADICTION_CUE_RE.search(window):
                        signals.append(ConflictSignal(citing_id, cited_id, _clip(window, 300), chunk))
                        found = True
                        break
                if found:
                    break
    return signals


@dataclass
class QuoteValidation:
    kept: list[dict] = field(default_factory=list)
    dropped: int = 0


def _norm(text: str) -> str:
    return " ".join(_TOKEN_RE.findall(text.lower()))


def validate_conflicts(raw_conflicts: object, passages_by_doc: dict[str, str]) -> QuoteValidation:
    """Keep only LLM-reported conflicts whose evidence quotes literally occur in the supplied passages."""
    result = QuoteValidation()
    if not isinstance(raw_conflicts, list):
        return result
    haystack = {k: _norm(v) for k, v in passages_by_doc.items()}
    for entry in raw_conflicts:
        if not isinstance(entry, dict):
            result.dropped += 1
            continue
        a, b = str(entry.get("paper_a", "")), str(entry.get("paper_b", ""))
        qa, qb = _norm(str(entry.get("evidence_a", ""))), _norm(str(entry.get("evidence_b", "")))
        ok = (
            a in haystack and b in haystack and a != b and len(qa) >= 12 and len(qb) >= 12
            and qa in haystack[a] and qb in haystack[b]
        )
        if ok:
            result.kept.append(
                {"paper_a": a, "paper_b": b, "claim": str(entry.get("claim", "")).strip(),
                 "evidence_a": str(entry.get("evidence_a", "")).strip(), "evidence_b": str(entry.get("evidence_b", "")).strip()}
            )
        else:
            result.dropped += 1
    return result
