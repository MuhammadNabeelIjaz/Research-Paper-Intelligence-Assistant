"""D9-01: check that model text is supported by the passages it cites.

A lexical check: it rejects uncited claims, wrong papers/pages, and numbers, names or wording that
the cited passages do not contain, plus some common distortions (reversed direction, overstatement,
dropped hedge, swapped subjects or numbers). It does not understand meaning, so other distortions pass."""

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
# Reject-only checks against the closest source sentence.
_OPPOSITES = [
    (re.compile(a), re.compile(b)) for a, b in (
        (r"\b(?:increas\w*|higher|greater|more|rise[sn]?|rose|exceed\w*)\b",
         r"\b(?:decreas\w*|lower\w*|less|fewer|smaller|reduc\w*|drop(?:s|ped)?|f[ae]ll(?:s|en)?)\b"),
        (r"\b(?:better|best)\b", r"\b(?:worse|worst)\b"),
    )
]
_STRONG = [re.compile(rf"\b(?:{w})\b") for w in (
    "all|every", "always", "only", "first", "best", "caus(?:e|es|ed|ing)", "prov(?:e|es|ed|en)", "guarantee[sd]?",
    "significant(?:ly)?",
)]
_HEDGE_RE = re.compile(r"\b(?:may|might|could|possibly|perhaps|suggests?|some|sometimes|likely)\b")
_RELATION_RE = re.compile(r"(outperform|exceed|surpass|beat|than|preced|replac|caus|predict)\w*")


def _words(text: str) -> list[str]:
    return re.findall(r"\d+(?:[.,]\d+)*|[a-z]+", text.lower())


def _numbers_moved(claim: list[str], source: list[str]) -> bool:
    """True if neither the word before nor the word after each number keeps it with the same number."""
    numbers = {w for w in source if w[0].isdigit()}
    if len(numbers) < 2 or f" {' '.join(claim)} " in f" {' '.join(source)} ":
        return False
    skip = ev.STOPWORDS | {"percent", "percentage"}
    content = [w for w in claim if w[0].isdigit() or (w not in skip and w in source)]

    def bound(word: str, number: str) -> bool:
        """Is this number (or a tie) the closest one to the word in the source?"""
        gaps = {n: min(abs(i - j) for i, a in enumerate(source) if a == word
                       for j, b in enumerate(source) if b == n) for n in numbers}
        return number in gaps and gaps[number] == min(gaps.values())

    def keeps(step: int) -> bool:
        return all(
            0 <= i + step < len(content) and not content[i + step][0].isdigit()
            and bound(content[i + step], w)
            for i, w in enumerate(content) if w in numbers
        )

    return not (keeps(-1) or keeps(1))


def _roles_swapped(claim: list[str], source: list[str]) -> bool:
    """True if words on opposite sides of a relation word (A outperforms B) changed sides."""
    for i, word in enumerate(claim):
        match = _RELATION_RE.fullmatch(word)
        if not match:
            continue
        for j, other in enumerate(source):
            if not other.startswith(match[1]):
                continue
            left, right = set(source[:j]) - ev.STOPWORDS, set(source[j + 1:]) - ev.STOPWORDS
            before, after = set(claim[:i]), set(claim[i + 1:])
            if before & (right - left) and after & (left - right):
                return True
    return False


def _distorts(claim: str, sentence: str, source_text: str) -> bool:
    if _norm(claim) == _norm(sentence):  # copied word for word
        return False
    low, near, everything = claim.lower(), sentence.lower(), source_text.lower()
    for up, down in _OPPOSITES:
        for said, opposite in ((up, down), (down, up)):
            if said.search(low) and not said.search(near) and opposite.search(near):
                return True
    if any(w.search(low) and not w.search(everything) for w in _STRONG):
        return True
    if _HEDGE_RE.search(near) and not _HEDGE_RE.search(low):
        return True
    words, source = (_words(_CITE_RE.sub(" ", x)) for x in (claim, sentence))  # reference markers are not data
    return _numbers_moved(words, source) or _roles_swapped(words, source)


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
    return not _distorts(claim, best, text)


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
