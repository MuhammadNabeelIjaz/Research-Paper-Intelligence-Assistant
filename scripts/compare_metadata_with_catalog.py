"""Compare the title, year and page count the app extracts with the catalogue of the ten papers.

Usage: python scripts/compare_metadata_with_catalog.py <pdf folder> <catalog.csv> <out.csv>
Run with the project's src on PYTHONPATH. The catalogue's Page_Count and Paper_ID columns are used as given.
"""

import csv
import sys
from pathlib import Path

from research_assistant.documents.processor import extract_pdf_content


def main(pdf_dir: str, catalog_csv: str, out_csv: str) -> None:
    catalog = {r["Paper_ID"].lstrip("0"): r for r in csv.DictReader(open(catalog_csv, encoding="utf-8-sig"))}
    rows = []
    for pdf in sorted(Path(pdf_dir).rglob("*.pdf")):
        paper = pdf.name.split("_")[0].lstrip("0")
        result = extract_pdf_content(pdf)
        cat = catalog[paper]
        title_ok = " ".join((result.title or "").split()).lower() == " ".join(cat["Title"].split()).lower()
        rows.append({
            "paper": paper,
            "app_title": result.title or "",
            "catalog_title": cat["Title"],
            "title_matches": title_ok,
            "app_year": result.year,
            "catalog_year": cat["Publication_Year"],
            "year_matches": str(result.year) == cat["Publication_Year"],
            "app_pages": len(result.pages),
            "catalog_pages": cat["Page_Count"],
            "pages_match": str(len(result.pages)) == cat["Page_Count"],
        })
    with open(out_csv, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print("titles match", sum(r["title_matches"] for r in rows), "/", len(rows),
          "| years match", sum(r["year_matches"] for r in rows), "| pages match", sum(r["pages_match"] for r in rows))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3])
