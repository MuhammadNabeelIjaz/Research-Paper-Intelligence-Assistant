"""Re-run the current citation check over a saved citation CSV, without asking the app again.

Adds a 'check_current' column and keeps the verdict the CSV already had as 'check_previous', so the effect of
a checker change is visible. Usage: python scripts/reverify_citations.py <pdf folder> <citation csv>
Run with the project's src on PYTHONPATH.
"""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from run_citation_check import load_reference  # noqa: E402
from verify_citations import check_excerpt  # noqa: E402


def main(pdf_dir: str, csv_path: str) -> None:
    reference = load_reference(Path(pdf_dir))
    path = Path(csv_path)
    with open(path, encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        pages = list(range(int(row["page_start"]), int(row["page_end"]) + 1))
        row["check_previous"] = row.pop("check")
        # Use the full excerpt when the file has one (rounds before round 4 stored only a 400-character prefix).
        excerpt = row.get("excerpt_full") or row["excerpt"]
        row["check_current"] = check_excerpt(excerpt, pages, reference.get(row["paper"], {}))
        row["check"] = row["check_current"]
    fieldnames = list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)
    from collections import Counter
    print("current:", dict(Counter(r["check_current"] for r in rows)))
    print("previous:", dict(Counter(r["check_previous"] for r in rows)))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
