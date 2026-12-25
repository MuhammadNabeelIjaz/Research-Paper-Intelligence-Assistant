"""Ask the development questions and the unanswerable questions through /qa, then verify each citation.

Outputs (written to the given output folder):
  qa_answers.csv       one row per question: answer, sufficiency flag, cited papers, and whether the gold papers are cited
  citation_checks.csv  one row per citation: the excerpt, the cited page, and the automatic verbatim check
  summary.json         counts per check, for the evaluation dashboard

Unanswerable questions were written for this corpus. Their absence from the papers was checked with a keyword search
of the extracted text (see the 'absence_terms' list); it is a check, not a proof.

Usage: python scripts/run_citation_check.py <pdf folder> <work folder> <out folder> [hash|local]
Run with the project's src on PYTHONPATH.
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from eval_common import build_client, upload_library  # noqa: E402
from run_live_retrieval import GOLD, QUESTIONS  # noqa: E402
from verify_citations import check_excerpt  # noqa: E402

UNANSWERABLE = {
    "U1": ("What batch size and learning rate did the authors use to train the Transformer translation model?",
           ["transformer translation"]),
    "U2": ("What was the total cost in US dollars of training the BERT models?", ["dollar", "$"]),
    "U3": ("What is the population of the city where the cardiovascular study took place?", ["population of"]),
    "U4": ("In which programming language was the Lost in the Middle experiment code written?", ["python", "programming language"]),
}


def load_reference(pdf_dir: Path) -> dict[str, dict[int, str]]:
    from research_assistant.documents.processor import extract_pdf_content

    reference = {}
    for pdf in sorted(pdf_dir.rglob("*.pdf")):
        result = extract_pdf_content(pdf)
        reference[pdf.name.split("_")[0].lstrip("0")] = {p.page_number: p.text for p in result.pages}
    return reference


def main(pdf_dir: str, work_dir: str, out_dir: str, provider: str) -> None:
    pdf_root = Path(pdf_dir)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    client = build_client(Path(work_dir), provider)
    paper_of = upload_library(client, pdf_root)
    reference = load_reference(pdf_root)

    questions = [(f"D{q}", text, GOLD[q], "development") for q, text in QUESTIONS.items()]
    questions += [(qid, text, set(), "unanswerable") for qid, (text, _) in UNANSWERABLE.items()]

    qa_rows, cite_rows = [], []
    for qid, text, gold, kind in questions:
        response = client.post("/qa", json={"question": text, "top_k": 5})
        response.raise_for_status()
        body = response.json()
        cited = sorted({paper_of.get(c["document_id"], "?") for c in body["citations"]})
        qa_rows.append({
            "id": qid, "kind": kind, "question": text, "answer": body["answer"].replace("\n", " ")[:1200],
            "has_sufficient_evidence": body["has_sufficient_evidence"], "citation_count": len(body["citations"]),
            "cited_papers": " ".join(cited), "gold_papers": " ".join(sorted(gold, key=int)),
            "all_gold_papers_cited": bool(gold) and all(g in cited for g in gold),
            "warnings": " | ".join(body.get("warnings", []))[:300],
        })
        for c in body["citations"]:
            paper = paper_of.get(c["document_id"], "?")
            pages = list(range(c["page_start"], c["page_end"] + 1))
            check = check_excerpt(c["excerpt"], pages, reference.get(paper, {}))
            cite_rows.append({
                "id": qid, "kind": kind, "paper": paper, "page_start": c["page_start"], "page_end": c["page_end"],
                "section": c.get("section") or "", "excerpt": c["excerpt"].replace("\n", " ")[:400],
                "excerpt_full": c["excerpt"].replace("\n", " "), "check": check,
            })

    with open(out / "qa_answers.csv", "w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=list(qa_rows[0].keys())); w.writeheader(); w.writerows(qa_rows)
    with open(out / "citation_checks.csv", "w", newline="", encoding="utf-8") as h:
        w = csv.DictWriter(h, fieldnames=list(cite_rows[0].keys())) if cite_rows else None
        if w:
            w.writeheader(); w.writerows(cite_rows)
    summary = {
        "provider": provider,
        "questions": {k: sum(1 for r in qa_rows if r["kind"] == k) for k in ("development", "unanswerable")},
        "citations_checked": len(cite_rows),
        "citation_checks": dict(Counter(r["check"] for r in cite_rows)),
        "unanswerable_refused": sum(1 for r in qa_rows if r["kind"] == "unanswerable" and not r["has_sufficient_evidence"]),
        "unanswerable_total": sum(1 for r in qa_rows if r["kind"] == "unanswerable"),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "local")
