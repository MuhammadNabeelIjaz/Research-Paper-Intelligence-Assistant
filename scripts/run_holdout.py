"""Run the frozen holdout (docs/evaluation/06_Holdout/holdout_questions_frozen.csv) through /qa, once per code version.

Answerable rows: the expected keyword must appear in the answer (keyword presence, not correctness) and the cited
paper must be the gold paper. Unanswerable rows: the system should decline. Outputs go to the folder given.
Usage: python scripts/run_holdout.py <pdf folder> <work folder> <out folder> [hash|local]
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_common import build_client, upload_library  # noqa: E402

FROZEN = Path(__file__).resolve().parents[1] / "docs/evaluation/06_Holdout/holdout_questions_frozen.csv"


def main(pdf_dir: str, work_dir: str, out_dir: str, provider: str) -> None:
    client = build_client(Path(work_dir), provider)
    paper_of = upload_library(client, Path(pdf_dir))
    items = list(csv.DictReader(FROZEN.open(encoding="utf-8")))
    rows = []
    for it in items:
        body = client.post("/qa", json={"question": it["question"], "top_k": 5}).json()
        cited = sorted({paper_of.get(c["document_id"], "?") for c in body["citations"]})
        gold = it["gold_papers"]
        answer = body["answer"].replace("\n", " ")
        if it["kind"] == "answerable":
            keyword_hit = it["expected_fact_keyword"].lower() in answer.lower()
            rows.append({"id": it["id"], "kind": it["kind"], "question": it["question"], "sufficient": body["has_sufficient_evidence"],
                         "gold_paper_cited": gold in cited, "keyword_present": keyword_hit, "cited_papers": " ".join(cited),
                         "answer": answer[:500]})
        else:
            rows.append({"id": it["id"], "kind": it["kind"], "question": it["question"], "sufficient": body["has_sufficient_evidence"],
                         "gold_paper_cited": None, "keyword_present": None, "cited_papers": " ".join(cited), "answer": answer[:500]})
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "holdout_results.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    ans = [r for r in rows if r["kind"] == "answerable"]
    una = [r for r in rows if r["kind"] == "unanswerable"]
    summary = {
        "provider": provider,
        "answerable_total": len(ans),
        "answerable_sufficient": sum(bool(r["sufficient"]) for r in ans),
        "answerable_gold_paper_cited": sum(bool(r["gold_paper_cited"]) for r in ans),
        "answerable_keyword_present": sum(bool(r["keyword_present"]) for r in ans),
        "unanswerable_total": len(una),
        "unanswerable_refused": sum(not r["sufficient"] for r in una),
        "note": "keyword presence and paper-level checks only; not human-verified correctness",
    }
    (out / "holdout_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:5])
