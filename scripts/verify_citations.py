"""Check citation excerpts against the cited page of the source PDF.

An excerpt is often several verbatim fragments joined with "..." (or the ellipsis character), and sometimes
stitches sentences from different parts of a page. So each fragment is checked on its own.

Method (automatic, deterministic, no language model):
  1. Lowercase, keep alphanumeric tokens, and map the Unicode minus to a hyphen.
  2. Split the excerpt into fragments at ellipses; keep fragments of at least MIN_TOKENS tokens.
  3. A fragment is found on the cited page if its tokens appear contiguously there; "elsewhere" if it appears on
     another page of the same paper; otherwise "missing".
  4. Verdict for the citation:
       exact on cited page            every checked fragment is on the cited page
       exact on other page of paper   every checked fragment is on the same paper, but not all on the cited page
       partly verbatim                some fragments are found, some are missing
       not verbatim                   no fragment is found
       too short to check            no fragment reaches MIN_TOKENS

This measures whether quoted text is really in the paper, and where. It does not decide whether the quote supports
the answer; that needs human judgement.
"""

from __future__ import annotations

import re

MIN_TOKENS = 6
_TOKEN = re.compile(r"[a-z0-9]+")
_ELLIPSIS = re.compile(r"\.\.\.|\u2026")


def tokens(text: str) -> list[str]:
    return _TOKEN.findall(text.lower().replace("\u2212", "-"))


def contains_sequence(haystack: list[str], needle: list[str]) -> bool:
    if not needle or len(needle) > len(haystack):
        return False
    first = needle[0]
    for i, tok in enumerate(haystack):
        if tok == first and haystack[i:i + len(needle)] == needle:
            return True
    return False


def contains_fragment(haystack: list[str], needle: list[str]) -> bool:
    """Exact contiguous match, except that the last token may be a cut-off prefix of the page word.

    Excerpts are cut at a character limit, so a fragment often ends mid-word ("considerab" for "considerably",
    or "b" for "by"). That is a truncation, not a misquote, so any non-empty prefix of the page word is allowed
    when the preceding tokens match exactly. A single-token fragment still needs at least three characters.
    """
    if not needle:
        return False
    if len(needle) == 1:
        return any(tok.startswith(needle[0]) for tok in haystack) and len(needle[0]) >= 3
    if len(needle) >= MIN_TOKENS and len(needle[0]) >= 4:
        # Leading cut: the excerpt starts mid-word ("cation dataset" for "classification dataset"). The first
        # token must be a suffix of the page word and the rest of the fragment must match exactly.
        rest = needle[1:]
        for i in range(len(haystack) - len(rest)):
            if haystack[i + 1:i + 1 + len(rest)] == rest and haystack[i].endswith(needle[0]):
                return True
    head, tail = needle[:-1], needle[-1]
    # The head must match exactly (at least MIN_TOKENS - 1 tokens, since fragments are that long). A final
    # token cut to one or two letters is a truncation at the excerpt's character limit, so any prefix is accepted.
    for i in range(len(haystack) - len(head)):
        if haystack[i:i + len(head)] == head and i + len(head) < len(haystack):
            word = haystack[i + len(head)]
            if word == tail or word.startswith(tail):
                return True
    return False


def fragments(excerpt: str) -> list[list[str]]:
    parts = [tokens(part) for part in _ELLIPSIS.split(excerpt)]
    return [p for p in parts if len(p) >= MIN_TOKENS]


def check_excerpt(excerpt: str, cited_pages: list[int], page_texts: dict[int, str]) -> str:
    checked = fragments(excerpt)
    if not checked:
        return "too short to check"
    cited_tokens = tokens(" ".join(page_texts.get(p, "") for p in cited_pages))
    other_tokens = {n: tokens(t) for n, t in page_texts.items() if n not in cited_pages}
    on_cited = [contains_fragment(cited_tokens, f) for f in checked]
    if all(on_cited):
        return "exact on cited page"
    elsewhere = [any(contains_fragment(t, f) for t in other_tokens.values()) for f in checked]
    if all(a or b for a, b in zip(on_cited, elsewhere)):
        return "exact on other page of paper"
    if any(on_cited) or any(elsewhere):
        return "partly verbatim"
    return "not verbatim"
