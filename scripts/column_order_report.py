"""Classify how each PDF page's text is ordered, and flag pages whose columns were not separated.

For every page the script reports which path the extractor took:
  - "columns":   two or more column bands were found and read column by column;
  - "single":    the page has one text band, so plain ordering is correct;
  - "fallback":  columns are present in the geometry but the extractor fell back to plain sorting.
The last group is the interleaving risk, so pages in it are flagged for review.

This is a geometry heuristic. It does not read the text, so it cannot prove order is right, only that
a multi-column page was handled by the column path. Pages should still be checked by reading them.

Usage: python scripts/column_order_report.py <folder with PDFs> <out.csv>
Run with the project's src on PYTHONPATH.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import pymupdf

from research_assistant.documents import processor as p


def classify_page(page: pymupdf.Page) -> tuple[str, int]:
    if page.rotation == 180 or p._is_predominantly_rtl(page.get_text() or ""):
        return "special_script_or_rotation", 0
    width = float(page.rect.width or 0.0)
    blocks = [b for b in page.get_text("blocks") if len(b) >= 7 and b[6] == 0 and str(b[4]).strip()]
    height = float(page.rect.height)
    blocks = [
        b for b in blocks
        if not p._BARE_PAGE_NUMBER_RE.fullmatch(str(b[4]).strip())
        or not (float(b[3]) <= height * p._MARGIN_BAND or float(b[1]) >= height * (1 - p._MARGIN_BAND))
    ]
    stamp_test = getattr(p, "_is_side_margin_stamp", None)  # absent on the pre-fix code
    if stamp_test is not None:
        blocks = [b for b in blocks if not stamp_test(b, width)]
    if width <= 0 or len(blocks) < 4:
        return "single", 0
    clustered = p._cluster_columns_by_xgap(blocks, width)
    if clustered is not None:
        columns, _ = clustered
        return "columns", len([c for c in columns if c])
    # No column split: check whether the geometry still shows two side-by-side bands of body text.
    narrow = [b for b in blocks if (float(b[2]) - float(b[0])) <= width * 0.42]
    lefts = sorted(float(b[0]) for b in narrow)
    if len(narrow) >= 6 and lefts and (max(lefts) - min(lefts)) > width * 0.35:
        mid = width / 2
        left_side = [b for b in narrow if float(b[2]) <= mid + 20]
        right_side = [b for b in narrow if float(b[0]) >= mid - 20]
        if len(left_side) >= 3 and len(right_side) >= 3:
            return "fallback", 2
    return "single", 1


def main(folder: str, out_csv: str) -> None:
    rows = []
    for pdf in sorted(Path(folder).rglob("*.pdf")):
        doc = pymupdf.open(pdf)
        for index, page in enumerate(doc, start=1):
            kind, bands = classify_page(page)
            rows.append({"file": pdf.name, "page": index, "path": kind, "bands": bands,
                         "flag_for_review": kind == "fallback"})
        doc.close()
    with open(out_csv, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    flagged = [r for r in rows if r["flag_for_review"]]
    print(f"pages: {len(rows)}; flagged (fallback with side-by-side body text): {len(flagged)}")
    for r in flagged:
        print(f"  {r['file']} p.{r['page']}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
