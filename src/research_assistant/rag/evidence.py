"""Stop words and stemming used to check that a search hit shares a word with the query."""

from __future__ import annotations

STOPWORDS = frozenset(
    """a an and are as at be been being but by can could did do does doing for from had has have how i if in into is it its
    me more most much many no not of on or our out over so than that the their them then there these they this those to
    too up us use used using very was we were what when where which who whom whose why will with within without would
    you your also both each either other such only same some any all about after again against between during before
    above below should shall may might must off per via vs versus""".split()
)

def stem(token: str) -> str:
    t = token.lower()
    for suf in ("ing", "ed", "es", "s"):
        if len(t) > len(suf) + 3 and t.endswith(suf):
            return t[: -len(suf)]
    return t
