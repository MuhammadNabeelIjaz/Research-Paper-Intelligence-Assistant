"""D9-01: check that model text is supported by the passages it cites.

A lexical check: it rejects uncited claims, wrong papers/pages, and numbers, names or wording that
the cited passages do not contain. It does not understand meaning, so other distortions pass."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from research_assistant.rag import evidence as ev

MIN_WORD_SUPPORT = 0.6
# Reporting words a faithful restatement may add.
_FILLER = frozenset(ev.tokens(
    "achieve achieved authors paper study work report reports reported show shows shown use uses used "
    "using propose proposes proposed present presents describe describes model approach according "
    "states found which that with from their this these they also into than the and for are was were"
))
_CITE_RE = re.compile(r"\[([^\[\]]*)\]")
_PAGE_RE = re.compile(r"^(.*?)[,;]?\s*\bpp?\.\s*(\d+)(?:\s*[-–]\s*(\d+))?")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'(])")
_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
_NAME_RE = re.compile(r"\b[A-Za-z]*[A-Z][A-Za-z0-9-]*\b")
_NEGATION_RE = re.compile(r"(?i)\b(?:not|no|never|without|cannot|neither|nor)\b|n't\b")


@dataclass(frozen=True)
class Passage:
    text: str
    page_start: int
    page_end: int
    labels: tuple[str, ...] = ()  # paper title / filename


def _norm(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))


def _cited(marker: str, passages: Sequence[Passage]) -> set[int] | None:
    """Passage indexes a marker points to; None if the marker is not a citation."""
    if marker.strip().isdigit():
        i = int(marker) - 1
        return {i} if 0 <= i < len(passages) else set()
    match = _PAGE_RE.match(marker.strip())
    if not match:
        return None
    label, first = _norm(match[1]), int(match[2])
    last = int(match[3] or first)
    return {
        i for i, p in enumerate(passages)
        if p.page_start <= first and last <= p.page_end
        and (not label or any(label in _norm(l) or _norm(l) in label for l in p.labels if l))
    }


def _claim_supported(claim: str, sources: Sequence[Passage]) -> bool:
    text = " ".join(p.text for p in sources)
    known = text + " " + " ".join(l for p in sources for l in p.labels if l)
    if set(_NUMBER_RE.findall(claim)) - set(_NUMBER_RE.findall(known)):
        return False
    lowered = known.lower()
    names = _NAME_RE.findall(claim)
    first_word = claim.split()[0].strip("\"'(") if claim.split() else ""
    if any(n.lower() not in lowered for n in names if n != first_word or not n[1:].islower()):
        return False
    words = [w for w in ev.tokens(claim) if len(w) > 2 and w not in ev.STOPWORDS and w not in _FILLER]
    if not words:
        return True
    available = set(ev.tokens(known))
    if sum(w in available for w in words) < MIN_WORD_SUPPORT * len(words):
        return False
    # A claim and the sentence it rests on must agree on negation.
    best = max(_SENTENCE_RE.split(" ".join(text.split())), key=lambda s: len(set(words) & set(ev.tokens(s))))
    if bool(_NEGATION_RE.search(claim)) != bool(_NEGATION_RE.search(best)):
        return False
    return True


def supporting_passages(answer: str, passages: Sequence[Passage]) -> list[int] | None:
    """Indexes of the cited passages if every claim is supported, otherwise None."""
    used: set[int] = set()
    checked = 0
    for line in answer.splitlines():
        line = line.strip().lstrip("-*•# ").strip()
        if not line or line.endswith(":"):
            continue
        markers: list[str] = []

        def hide(m: re.Match) -> str:
            markers.append(m[0])
            return f"\x00{len(markers) - 1}\x00"

        hidden = _CITE_RE.sub(hide, line)
        hidden = re.sub(r"([.!?])(\s*(?:\x00\d+\x00\s*)+)", lambda m: f"{m[2].rstrip()}{m[1]} ", hidden)
        pending: list[str] = []
        for sentence in _SENTENCE_RE.split(hidden.strip()):
            restored = re.sub(r"\x00(\d+)\x00", lambda m: markers[int(m[1])], sentence)
            cites = [_cited(m, passages) for m in _CITE_RE.findall(restored)]
            cites = [c for c in cites if c is not None]
            claim = _CITE_RE.sub("", restored).strip(" .")
            if claim:
                pending.append(claim)
            if not cites:
                continue
            if not all(cites):  # a citation that points at no retrieved passage
                return None
            indexes = set().union(*cites)
            sources = [passages[i] for i in sorted(indexes)]
            if not all(_claim_supported(c, sources) for c in pending):
                return None
            checked += len(pending)
            used |= indexes
            pending = []
        if pending:  # uncited text
            return None
    return sorted(used) if checked else None
