"""Shared evidence-selection layer for Q&A, summaries and comparison (Stage 6, F2/F5/F7).

Replaces three separate crude selectors (one absolute similarity threshold for Q&A and a
keyword *set-overlap* counter for summary/compare). Everything here is deterministic and keyless,
so it behaves identically under any embedding/LLM provider; embedding-specific calibration is
limited to ``PROVIDER_MIN_SCORE``.
"""

from __future__ import annotations

import re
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
GENERIC_TERMS = frozenset(
    """paper papers study studies work works approach method methods model models result results show shows shown
    propose proposed present presents described describe authors author research achieve achieves achieved report
    reports reported measure measured evaluate evaluated evaluation make makes made give gives given find found
    base based number high low size type kind value values specific two three one
    reach reaches show shows large larger largest small list lists compare compares comparison according accord
    cite cites cited reference references build builds built wrote write written title titled document documents
    year years publish published prove proves behind note notes report reports give state states mention mentions
    differ differs difference describe describes name named first second third last largest highest lowest best
    whether instruction instructions""".split()
)


def stem(token: str) -> str:
    t = token.lower()
    for suf in ("ing", "ed", "es", "s"):
        if len(t) > len(suf) + 3 and t.endswith(suf):
            return t[: -len(suf)]
    return t


GENERIC_STEMS = frozenset(stem(t) for t in GENERIC_TERMS)


def tokens(text: str) -> list[str]:
    return [stem(t) for t in _TOKEN_RE.findall(text.lower())]


_DOC_CODE_RE = re.compile(r"^[a-z]\d{1,3}$|^\d+$")


_BIBLIO_RE = re.compile(r"(?i)\breferences?\b|\bcit(?:e|es|ed|ation|ations)\b|\[\d+\]|\bbibliograph|\bcited (?:by|in)\b")


def is_bibliographic_query(text: str) -> bool:
    """Queries about the reference list itself may search reference chunks; all others skip them."""
    return bool(_BIBLIO_RE.search(text))


def content_terms(question: str) -> list[str]:
    """Distinctive (stop-word-free, non-generic) stemmed terms of a question, deduplicated."""
    seen: dict[str, None] = {}
    for raw in _TOKEN_RE.findall(question.lower()):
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
    if missing and (len(missing) >= 2 or frac >= ABSENT_TERM_FRACTION):
        return EvidenceAssessment(
            False,
            "the uploaded papers never mention: " + ", ".join(missing),
            round(1 - frac, 2),
            missing,
        )
    return EvidenceAssessment(True, "terms present in the papers", round(1 - frac, 2), missing)


_REFUSAL_RE = re.compile(
    r"(?is)^\W*(?:insufficient[_ ]evidence|(?:the )?(?:uploaded |provided )?(?:papers|passages|sources|documents)?\s*"
    r"(?:do(?:es)? not|don't|doesn't)\s+(?:contain|provide|include|have|state|report|mention)\b[^.]{0,80}(?:evidence|information|answer))"
)


def looks_like_refusal(answer: str) -> bool:
    """True when a model answer is itself a statement of insufficient evidence (LLM mode, Q2)."""
    head = answer.strip()[:240]
    return bool(
        _REFUSAL_RE.search(head)
        or re.search(r"(?i)\b(insufficient evidence|not enough evidence|cannot be answered from)\b", head)
    )


def best_sentences(text: str, terms: Sequence[str], *, max_sentences: int = 3, max_chars: int = 400) -> str:
    """Pick the sentences of ``text`` that best overlap the question terms (extractive Q&A)."""
    sentences = [s.strip() for s in _SENT_SPLIT_RE.split(" ".join(text.split("\n\n"))) if s and s.strip()]
    if not sentences:
        return " ".join(text.split())[:max_chars]
    termset = set(terms)
    scored = [(len(termset & set(tokens(s))), -i, s) for i, s in enumerate(sentences) if len(s) >= 25]
    scored = [x for x in scored if x[0] > 0] or [(0, -i, s) for i, s in enumerate(sentences[:2])]
    top = sorted(scored, key=lambda x: (x[0], x[1]), reverse=True)[:max_sentences]
    ordered = [s for _, _, s in sorted(top, key=lambda x: -x[1])]
    out = " ".join(" ".join(s.split()) for s in ordered)
    return out if len(out) <= max_chars else out[: max_chars - 3].rstrip() + "..."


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
