"""Structured summaries and comparisons on the real library, checked automatically.

Checks (all automatic; none is a judgement of factual accuracy):
  - each of the six summary fields is either non-empty or the literal "Not found in paper";
  - each non-placeholder field has at least one citation, and every citation excerpt is checked with
    verify_citations.check_excerpt against the cited page;
  - each comparison row has a value and citations for every compared paper, and each citation is checked the same way.
Results are written to a summary CSV and a citation CSV in the output folder.

Usage: python scripts/run_summary_compare_check.py <pdf folder> <work folder> <out folder> [hash|local]
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from eval_common import build_client, upload_library  # noqa: E402
from run_citation_check import load_reference  # noqa: E402
from verify_citations import check_excerpt  # noqa: E402

FIELDS = ["research_problem", "objective", "method", "dataset", "key_findings", "limitations"]
PLACEHOLDER = "Not found in paper"
COMPARE_SETS = [("BERT vs RAG survey", ["3", "7"]), ("Cardiovascular vs pneumonia", ["9", "10"]),
                ("Adam vs ResNet", ["1", "5"])]


def main(pdf_dir: str, work_dir: str, out_dir: str, provider: str) -> None:
    pdf_root = Path(pdf_dir)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    client = build_client(Path(work_dir), provider)
    paper_of = upload_library(client, pdf_root)
    doc_of = {number: doc_id for doc_id, number in paper_of.items()}
    reference = load_reference(pdf_root)

    summary_rows, cite_rows = [], []
    comparison_audit: list[dict] = []
    for number in sorted(doc_of, key=int):
        response = client.post(f"/summaries/{doc_of[number]}")
        response.raise_for_status()
        body = response.json()
        for field in FIELDS:
            value = body.get(field) or ""
            placeholder = value.strip() == PLACEHOLDER
            cites = body["citations"].get(field, [])
            checks = []
            for c in cites:
                pages = list(range(c["page_start"], c["page_end"] + 1))
                check = check_excerpt(c["excerpt"], pages, reference.get(number, {}))
                checks.append(check)
                cite_rows.append({"context": f"summary paper {number}", "field": field, "paper": number,
                                  "page_start": c["page_start"], "page_end": c["page_end"],
                                  "excerpt": c["excerpt"].replace("\n", " ")[:300], "excerpt_full": c["excerpt"].replace("\n", " "), "check": check})
            summary_rows.append({"context": f"summary paper {number}", "field": field,
                                 "status": "placeholder" if placeholder else ("filled" if value.strip() else "empty"),
                                 "citations": len(cites),
                                 "verbatim_checks": sum(ch == "exact on cited page" for ch in checks)})

    for label, numbers in COMPARE_SETS:
        ids = [doc_of[n] for n in numbers]
        response = client.post("/compare", json={"document_ids": ids})
        response.raise_for_status()
        body = response.json()
        # Verify the selection: every row must carry a value for each requested paper, and no other paper.
        comparison_audit.append({
            "comparison": label, "papers_requested": len(numbers),
            "rows": len(body["rows"]),
            "rows_covering_exactly_requested_papers": sum(
                set(row["values_by_paper"].keys()) == set(ids) for row in body["rows"]),
        })
        for row in body["rows"]:
            for doc_id, number in zip(ids, numbers):
                value = row["values_by_paper"].get(doc_id, "")
                cites = row["citations_by_paper"].get(doc_id, [])
                for c in cites:
                    pages = list(range(c["page_start"], c["page_end"] + 1))
                    check = check_excerpt(c["excerpt"], pages, reference.get(number, {}))
                    cite_rows.append({"context": f"compare {label}", "field": row["dimension"], "paper": number,
                                      "page_start": c["page_start"], "page_end": c["page_end"],
                                      "excerpt": c["excerpt"].replace("\n", " ")[:300], "excerpt_full": c["excerpt"].replace("\n", " "), "check": check})
                summary_rows.append({"context": f"compare {label}", "field": f"{row['dimension']} (paper {number})",
                                     "status": "placeholder" if value.strip() in ("", "Not specified") else "filled",
                                     "citations": len(cites),
                                     "verbatim_checks": sum(1 for c in cites if check_excerpt(
                                         c["excerpt"], list(range(c["page_start"], c["page_end"] + 1)),
                                         reference.get(number, {})) == "exact on cited page")})

    with open(out / "summary_fields.csv", "w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=list(summary_rows[0].keys())); w.writeheader(); w.writerows(summary_rows)
    with open(out / "summary_compare_citations.csv", "w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=list(cite_rows[0].keys())); w.writeheader(); w.writerows(cite_rows)
    result = {
        "fields_checked": len(summary_rows),
        "placeholder": sum(r["status"] == "placeholder" for r in summary_rows),
        "filled": sum(r["status"] == "filled" for r in summary_rows),
        "empty": sum(r["status"] == "empty" for r in summary_rows),
        "citations_checked": len(cite_rows),
        "citation_checks": dict(Counter(r["check"] for r in cite_rows)),
        "comparison_selection_audit": comparison_audit,
    }
    (out / "summary_compare_summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "local")
