"""Negative control for the citation checker: does it still reject text that is not in the cited page?

For each citation excerpt (from a saved citation CSV that has full excerpts):
  corrupt:  replace one interior word of each fragment with a nonsense token; the excerpt should not be exact.
  swapped:  use the same excerpt against the cited page of a different paper; it should not be exact on that page.
Prints the share of corrupted or swapped excerpts that the checker still accepts (false accepts).
Usage: python scripts/checker_negative_control.py <citation csv> <pdf folder>
"""
from __future__ import annotations

import csv
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_citation_check import load_reference  # noqa: E402
from verify_citations import check_excerpt, fragments, tokens  # noqa: E402

_WORD = re.compile(r"[A-Za-z]{4,}")


def corrupt(excerpt: str, rng: random.Random) -> str:
    """Replace one interior word (not the first or last word of the excerpt) with a token that occurs nowhere."""
    words = list(_WORD.finditer(excerpt))
    if len(words) < 3:
        return ""
    m = words[rng.randrange(1, len(words) - 1)]
    return excerpt[:m.start()] + "zqxvj" + excerpt[m.end():]


def main(csv_path: str, pdf_dir: str) -> None:
    reference = load_reference(Path(pdf_dir))
    rows = [r for r in csv.DictReader(open(csv_path, encoding="utf-8")) if r.get("excerpt_full")]
    rng = random.Random(7)
    papers = sorted(reference)
    tried_c = acc_c = tried_s = acc_s = 0
    for r in rows:
        pages = list(range(int(r["page_start"]), int(r["page_end"]) + 1))
        ref = reference.get(r["paper"], {})
        bad = corrupt(r["excerpt_full"], rng)
        if bad and fragments(bad):
            tried_c += 1
            acc_c += check_excerpt(bad, pages, ref) == "exact on cited page"
        other = next((p for p in papers if p != r["paper"]), None)
        if other:
            tried_s += 1
            acc_s += check_excerpt(r["excerpt_full"], pages, reference[other]) == "exact on cited page"
    print(f"corrupted excerpts tried {tried_c}, accepted as exact {acc_c} ({acc_c / max(1, tried_c):.1%})")
    print(f"swapped-paper excerpts tried {tried_s}, accepted as exact {acc_s} ({acc_s / max(1, tried_s):.1%})")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
