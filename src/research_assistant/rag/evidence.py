"""Deterministic, keyless helpers for matching text and selecting evidence."""

from __future__ import annotations

import re
from collections.abc import Sequence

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


def tokens(text: str) -> list[str]:
    return [stem(t) for t in _TOKEN_RE.findall(text.lower())]


_DOC_CODE_RE = re.compile(r"^[a-z]\d{1,3}$|^\d+$")


def content_terms(question: str) -> list[str]:
    """Distinctive (stop-word-free, non-generic) stemmed terms of a question, deduplicated."""
    seen: dict[str, None] = {}
    for raw in _TOKEN_RE.findall(question.lower()):
        if raw in STOPWORDS or raw in GENERIC_TERMS or len(raw) < 3 or _DOC_CODE_RE.match(raw):
            continue
        seen.setdefault(stem(raw), None)
    return list(seen)


# Per-provider minimum cosine similarity. Only the hash value was examined (Stage 4/5, M01);
# the others are the original author's default and are UNCALIBRATED (no MiniLM/Gemini run was possible).
PROVIDER_MIN_SCORE = {"hash": 0.10, "default": 0.28}


def min_score_for(embedding_name: str | None) -> float:
    return PROVIDER_MIN_SCORE["hash"] if str(embedding_name or "").startswith("hash-") else PROVIDER_MIN_SCORE["default"]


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
