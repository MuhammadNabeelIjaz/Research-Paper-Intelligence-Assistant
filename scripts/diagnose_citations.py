"""Classify citations that the verbatim check does not mark 'exact on cited page'.

For every fragment that fails on the cited page and on the other pages of the paper, the fragment is tested
against the page text with all non-alphanumeric characters removed on both sides:
  spacing_defect   the fragment matches once spaces are removed -> the extracted PDF text joins or splits words
                   (for example "contains24,970"), so the checker fails although the quote is in the paper.
  not_in_paper     no match even then -> either the excerpt is not in the paper (a possible incorrect citation)
                   or the checker cannot see it; these rows need a manual read.
Usage: python scripts/diagnose_citations.py <citation_checks.csv> <pdf folder> <out csv>
"""
from __future__ import annotations

import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_citation_check import load_reference  # noqa: E402
from verify_citations import contains_fragment, fragments, tokens  # noqa: E402

_ALNUM = re.compile(r"[^a-z0-9]")


def squash(text: str) -> str:
    return _ALNUM.sub("", text.lower().replace("\u2212", "-"))


def divergence(frag: list[str], page_tokens: list[str]) -> tuple[int, int]:
    """Longest run of the fragment that matches the page token stream: (tokens matched, start index in page)."""
    best = (0, 0)
    for i in range(len(page_tokens)):
        k = 0
        while k < len(frag) and i + k < len(page_tokens) and page_tokens[i + k] == frag[k]:
            k += 1
        if k > best[0]:
            best = (k, i)
    return best


def classify(frag: list[str], page_tokens: list[str]) -> str:
    """Why a fragment fails. spacing_defect: at the first mismatch the two token streams carry the same characters
    with different word boundaries (e.g. 'contains 24' vs 'contains24'). interleaved_block: the fragment's
    continuation is found elsewhere in the page, after another block's text. not_in_page: none of the above."""
    k, i = divergence(frag, page_tokens)
    if k >= len(frag) - 1:
        return "matches with a cut-off final word"
    a = "".join(frag[k:k + 3])
    b = "".join(page_tokens[i + k:i + k + 3])
    if a and b and (a.startswith(b) or b.startswith(a) or a[:6] == b[:6]):
        return "spacing_defect"
    if contains_fragment(page_tokens, frag[k:]) or k >= 2:
        return "interleaved_block"
    return "not_in_page"


def main(csv_in: str, pdf_dir: str, csv_out: str) -> None:
    reference = load_reference(Path(pdf_dir))
    rows = list(csv.DictReader(open(csv_in, encoding="utf-8")))
    out = []
    for r in rows:
        if r["check"] == "exact on cited page":
            continue
        paper = r["paper"]
        pages = reference.get(paper, {})
        cited = range(int(r["page_start"]), int(r["page_end"]) + 1)
        cited_tokens = tokens(" ".join(pages.get(p, "") for p in cited))
        other_tokens = [tokens(t) for n, t in pages.items() if n not in cited]
        classes, first = [], ""
        for frag in fragments(r["excerpt_full"]):
            if contains_fragment(cited_tokens, frag) or any(contains_fragment(t, frag) for t in other_tokens):
                continue
            classes.append(classify(frag, cited_tokens))
            if not first:
                first = " ".join(frag)[:120]
        label = ("; ".join(sorted(set(classes))) if classes else "all fragments found (checker verdict on re-read)")
        out.append({"id": r["id"], "kind": r["kind"], "paper": paper, "pages": f"{r['page_start']}-{r['page_end']}",
                    "check": r["check"], "failing_fragments": len(classes), "classification": label,
                    "first_failing_fragment": first})
    with open(csv_out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    from collections import Counter
    print(Counter(o["classification"] for o in out))


if __name__ == "__main__":
    main(*sys.argv[1:4])
