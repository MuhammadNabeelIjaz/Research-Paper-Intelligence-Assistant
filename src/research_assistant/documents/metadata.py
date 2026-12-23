"""First-page bibliographic metadata extraction (Stage 6, F3/F4).

Embedded PDF metadata rarely contains a publication year and often has an empty
author field, so these rules read the *front matter* of page 1 (and a few
well-defined markers elsewhere on pages 1-2). Every value carries a provenance
label so callers can tell embedded metadata from inferred values. Nothing is
inferred from PDF creation/modification dates, and nothing is taken from the
reference list.

Heuristics were calibrated on the 10 Stage 3 papers only (2 real, 8 synthetic);
their generality is an open item (see STAGE_6 report, limitations).
"""

from __future__ import annotations

import re
from datetime import date

_MIN_YEAR = 1990

_FRONT_END_RE = re.compile(
    r"(?im)^\s*(?:abstract\b|summary\b|(?:1\.?|i\.?)\s+(?:introduction|motivation|background)\b|introduction\b|keywords?\b|index terms\b)"
)
_VENUE_RE = re.compile(
    r"(?i)\b(?:conference|proceedings|workshop|symposium|journal|transactions|congress|neurips|nips|icml|iclr|acl|emnlp|naacl|cvpr|iccv|eccv|aaai|ijcai|kdd|sigir|www)\b[^\n]{0,120}?\(?\b(?:[A-Za-z]+\s*)?'?((?:19|20)\d\d)\)?"
)
_COPYRIGHT_RE = re.compile(r"(?i)(?:©|\(c\)|copyright)\s*(?:by\s+)?((?:19|20)\d\d)")
_ARXIV_ID_RE = re.compile(r"(?i)arxiv:\s*(\d{2})(0[1-9]|1[0-2])\.\d{4,5}")
_YEAR_TOKEN_RE = re.compile(r"(?<![\d.,/-])((?:19|20)\d\d)(?!\d)(?![/%-]|[.,]\d)")

_FOOTNOTE_MARKS = "∗*†‡⋆§¶‖#⁎∗"
_MARK_RE = re.compile(r"[∗*†‡⋆§¶‖#⁎]+|\d+$")
_NAME_TOKEN_RE = re.compile(r"^(?:[^\W\d_][^\W\d_'’.\-]*(?:[-'’][^\W\d_]+)*\.?)$")
_AFFIL_WORDS = frozenset(
    """university universität université institute institut lab labs laboratory laboratories research
    department dept school college faculty center centre foundation group team inc corp corporation ltd llc
    technologies technology google brain facebook meta microsoft deepmind openai amazon apple ibm nvidia
    fictional internal draft synthetic test document abstract keywords page preprint arxiv proceedings
    conference journal workshop submitted prepared""".split()
)
_TITLE_BANNER_RE = re.compile(r"(?i)^(?:page\s+\d+|synthetic test document\b.*|preprint\b.*|draft\b.*)$")


def _max_year() -> int:
    return date.today().year + 1


def _plausible(year: int) -> bool:
    return _MIN_YEAR <= year <= _max_year()


def _front_matter(text: str) -> str:
    """Return the text before the abstract/first section heading (or the first 40 lines)."""
    m = _FRONT_END_RE.search(text)
    head = text[: m.start()] if m else "\n".join(text.splitlines()[:40])
    return head


def extract_year(first_page_text: str, second_page_text: str = "") -> tuple[int | None, str | None]:
    """Return (year, source) from venue/copyright/front-matter/arXiv-id markers, else (None, None)."""
    pages = first_page_text + "\n" + second_page_text
    for rx, label in ((_VENUE_RE, "first_page:venue"), (_COPYRIGHT_RE, "first_page:copyright")):
        for m in rx.finditer(pages):
            year = int(m.group(1))
            if _plausible(year):
                return year, label
    for m in _YEAR_TOKEN_RE.finditer(_front_matter(first_page_text)):
        year = int(m.group(1))
        if _plausible(year):
            return year, "first_page:front_matter"
    m = _ARXIV_ID_RE.search(first_page_text)
    if m:
        year = 2000 + int(m.group(1))
        if _plausible(year):
            return year, "first_page:arxiv_id"
    return None, None


def _split_names(line: str) -> list[str]:
    line = re.sub(r"\s[-–—]\s*(?:19|20)\d\d\b.*$", "", line)  # "Names - 2024 - TAG"
    line = re.sub(r"(?i)^\s*(?:prepared\s+by|by|authors?:?)\s+", "", line)
    line = re.sub(r"(?i)\.\s+(?:internal|draft|preprint|version)\b.*$", "", line)
    parts = re.split(r"\s*(?:,|;|\band\b|&)\s*", line)
    return [p.strip() for p in parts if p.strip()]


def _is_name(part: str) -> bool:
    core = _MARK_RE.sub("", part).strip(" .,;")
    tokens = core.split()
    if not 2 <= len(tokens) <= 5:
        return False
    if any(t.lower().strip(".") in _AFFIL_WORDS for t in tokens):
        return False
    if not all(_NAME_TOKEN_RE.match(t) for t in tokens):
        return False
    return all(t[0].isupper() for t in tokens if len(t.strip(".")) > 1 and t.lower() not in {"van", "von", "de", "der", "da", "di", "del", "la", "le"})


def extract_authors(first_page_text: str, title: str | None = None) -> str | None:
    """Return 'A; B; C' from the front-matter byline, or None when no confident names are found."""
    front = _front_matter(first_page_text)
    lines = [ln.strip() for ln in front.splitlines() if ln.strip()]
    if title:
        tl = " ".join(title.split()).lower()
        # drop title lines (title may be wrapped over several lines)
        acc, keep, skipping = "", [], True
        for ln in lines:
            if skipping:
                joined = " ".join((acc + " " + ln).split()).lower()
                if tl.startswith(joined) or joined in tl:
                    acc = joined
                    if joined == tl:
                        skipping = False
                    continue
                skipping = False
            keep.append(ln)
        lines = keep if keep else lines
    def collect(candidate_lines: list[str]) -> list[str]:
        marked: list[str] = []
        plain: list[str] = []
        for ln in candidate_lines:
            if "@" in ln or _TITLE_BANNER_RE.match(ln):
                continue
            for part in _split_names(ln):
                if _is_name(part):
                    name = _MARK_RE.sub("", part).strip(" .,;")
                    (marked if re.search(f"[{re.escape(_FOOTNOTE_MARKS)}]", part) else plain).append(name)
        return marked or plain

    # A line shaped like a byline ("Name - 2024 - TAG", "Prepared by Name") is the strongest signal.
    strong = [ln for ln in lines if re.search(r"\s[-–—]\s*(?:19|20)\d\d\b", ln) or re.match(r"(?i)\s*(?:prepared\s+by|by)\s", ln)]
    names = collect(strong) or collect(lines)
    seen: dict[str, None] = {}
    for n in names:
        seen.setdefault(n, None)
    out = list(seen)[:30]
    # Grounding check: every name must literally occur in the page-1 text.
    flat = " ".join(first_page_text.split())
    out = [n for n in out if n in flat]
    return "; ".join(out) if out else None


def looks_like_banner(line: str) -> bool:
    return bool(_TITLE_BANNER_RE.match(line.strip())) or (line.isupper() and len(line.split()) > 3)


_BYLINE_RE = re.compile(r"(?i)^\s*(?:prepared\s+by|by)\s+\S|\s[-–—]\s*(?:19|20)\d\d\b")


def title_above_byline(first_page_text: str) -> str | None:
    """Last-resort title: the non-banner line(s) directly above a byline line ('Prepared by X', 'X - 2024 -')."""
    lines = [ln.strip() for ln in first_page_text.splitlines() if ln.strip()]
    for i, ln in enumerate(lines):
        if i > 0 and _BYLINE_RE.search(ln):
            picked: list[str] = []
            j = i - 1
            while j >= 0 and len(picked) < 2:
                cand = lines[j]
                if looks_like_banner(cand) or "@" in cand or cand.endswith("."):
                    break
                picked.insert(0, cand)
                j -= 1
            title = " ".join(picked).strip()
            words = title.split()
            if 2 <= len(words) <= 25 and len(title) <= 200:
                return title
            return None
    return None
