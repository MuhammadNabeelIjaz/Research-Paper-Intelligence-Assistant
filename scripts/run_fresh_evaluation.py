"""Run the frozen round-5 cases (docs/evaluation/datasets/cases_frozen_round5.csv) once.

Per case: /search (retrieval, paper level, top 5), /qa (answer, sufficiency flag, citations), and the automatic
citation verbatim check on the full excerpt. Automated outcome only; the human verdict is always 'NOT MEASURED'.
Keyword presence ignores commas and spaces on both sides ('24,970' matches '24970'). It is not answer correctness.
Usage: python scripts/run_fresh_evaluation.py <pdf folder> <work folder> <out folder> <hash|local> [cases csv]
"""
from __future__ import annotations

import csv
import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_common import build_client, upload_library  # noqa: E402
from run_citation_check import load_reference  # noqa: E402
from verify_citations import check_excerpt  # noqa: E402

CASES = Path(__file__).resolve().parents[1] / "docs/evaluation/datasets/cases_frozen_round5.csv"
HUMAN = "NOT MEASURED - human-verified ground truth required"


def norm(text: str) -> str:
    return text.lower().replace(",", "").replace(" ", "")


def main(pdf_dir: str, work_dir: str, out_dir: str, provider: str, cases_csv: str = str(CASES)) -> None:
    client = build_client(Path(work_dir), provider)
    paper_of = upload_library(client, Path(pdf_dir))
    reference = load_reference(Path(pdf_dir))
    cases = list(csv.reader(Path(cases_csv).open(encoding="utf-8")))[1:]
    rows = []
    for c in cases:
        case_id, category, question = c[0], c[1], c[2]
        gold = set(c[3].split()) if c[3].strip() else set()
        keyword = c[5] if len(c) > 5 else ""
        hits = client.post("/search", json={"query": question, "top_k": 5}).json()["results"]
        retrieved = {paper_of.get(h["document_id"], "?") for h in hits}
        started = time.perf_counter()
        qa = client.post("/qa", json={"question": question, "top_k": 5}).json()
        seconds = time.perf_counter() - started
        answer = qa["answer"].replace("\n", " ")
        cited = sorted({paper_of.get(x["document_id"], "?") for x in qa["citations"]})
        checks = []
        for x in qa["citations"]:
            pages = list(range(x["page_start"], x["page_end"] + 1))
            checks.append(check_excerpt(x["excerpt"], pages, reference.get(paper_of.get(x["document_id"], "?"), {})))
        sufficient = bool(qa["has_sufficient_evidence"])
        if category == "unanswerable":
            outcome = "pass (refused)" if not sufficient else "fail (answered)"
            kw_present = ""
            gold_ok = ""
        else:
            gold_ok = bool(gold) and gold <= set(cited)
            kw_present = (norm(keyword) in norm(answer)) if keyword else ""
            if category == "multi_paper":
                outcome = "pass (automated: all gold papers cited)" if gold_ok and sufficient else "fail"
            else:
                outcome = ("pass (automated: sufficient, gold paper cited, keyword present)"
                           if sufficient and gold_ok and kw_present else "fail (automated)")
        rows.append({
            "case_id": case_id, "category": category, "question": question,
            "gold_papers": " ".join(sorted(gold)), "gold_retrieved_top5": bool(gold) and gold <= retrieved,
            "sufficient": sufficient, "seconds": round(seconds, 3), "cited_papers": " ".join(cited), "gold_cited": gold_ok,
            "keyword": keyword, "keyword_present": kw_present, "automated_outcome": outcome,
            "citation_checks": " | ".join(checks), "human_verdict": HUMAN, "answer": answer[:600],
        })
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "fresh_results.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    by_cat = Counter((r["category"], r["automated_outcome"].split(" ")[0]) for r in rows)
    summary = {
        "provider": provider,
        "cases": len(rows),
        "outcomes_by_category": {f"{k[0]}:{k[1]}": v for k, v in sorted(by_cat.items())},
        "citation_checks": dict(Counter(x for r in rows for x in r["citation_checks"].split(" | ") if x)),
        "human_verdict": HUMAN,
    }
    (out / "fresh_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:6])
