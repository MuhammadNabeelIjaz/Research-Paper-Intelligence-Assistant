"""Ask the round-1 questions through /qa on the ten real papers and score only what can be checked automatically.

Each answer and its citations are written to a CSV. Keyword checks are applied only where the round-1 expected
behaviour names concrete values (for example "15%" for BERT's masking rate). These checks are author-written
expectations, not human judgements, so they can confirm a value is present but cannot confirm an answer is correct,
complete or faithful. Questions without concrete values are left as "not scored". Those judgements need people.

Uses the same library setup as run_live_retrieval.py, with the extractive answerer (no language-model key).

Usage: python scripts/run_live_qa.py <pdf folder> <work folder> <out.csv> [hash|local]
Run with the project's src on PYTHONPATH.
"""

from __future__ import annotations

import csv
import os
import sys
from pathlib import Path

from run_live_retrieval import GOLD, QUESTIONS

# Expected values written from the round-1 "expected behaviour" list (docs/TESTING_AND_EVALUATION.md).
EXPECTED_VALUES: dict[int, list[str]] = {
    1: ["0.001", "0.999"],          # Adam: alpha 0.001, beta2 0.999 (beta1 0.9, epsilon 1e-8)
    2: ["15%", "80%"],              # BERT: 15% of tokens; 80% replaced with [MASK]
    5: ["378,256", "75"],           # cardiovascular cohort size; 75/25 split
    6: ["2,294", "12"],             # SWE-bench instances and repositories
    7: ["0.764", "0.728"],          # neural network AUC; ACC/AHA baseline
}


def main(pdf_dir: str, work_dir: str, out_csv: str, provider: str) -> None:
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    os.environ.update({
        "DATA_DIR": str(work / "data"),
        "DB_PATH": str(work / "data" / "app.db"),
        "PDF_STORAGE_DIR": str(work / "data" / "pdfs"),
        "CHROMA_PERSIST_DIR": str(work / "data" / "chroma"),
        "EMBEDDING_PROVIDER": provider,
        "LLM_PROVIDER": "extractive",
        "APP_ENV": "development",
        "API_TOKEN": "eval-run-token-" + "x" * 20,
    })
    from fastapi.testclient import TestClient
    from research_assistant.api.app import create_app
    from research_assistant.api.container import build_container

    client = TestClient(create_app(build_container()), base_url="http://127.0.0.1:8000",
                        headers={"Authorization": "Bearer " + os.environ["API_TOKEN"]})
    pdfs = sorted(Path(pdf_dir).rglob("*.pdf"))
    upload = client.post("/documents/upload", files=[("files", (p.name, p.read_bytes(), "application/pdf")) for p in pdfs])
    upload.raise_for_status()
    paper_of = {}
    for item in upload.json()["results"]:
        if item.get("document"):
            paper_of[item["document"]["id"]] = item["filename"].split("_")[0].lstrip("0")

    rows = []
    for qid, question in QUESTIONS.items():
        response = client.post("/qa", json={"question": question, "top_k": 5})
        response.raise_for_status()
        body = response.json()
        answer = body["answer"]
        cited = sorted({paper_of.get(c["document_id"], "?") for c in body["citations"]}, key=lambda x: int(x) if x.isdigit() else 99)
        expected = EXPECTED_VALUES.get(qid)
        if expected is None:
            check = "not scored"
        else:
            check = "all values present" if all(v in answer for v in expected) else "missing value"
        gold_cited = all(g in cited for g in GOLD[qid])
        rows.append({
            "question": qid,
            "answer": answer.replace("\n", " ")[:900],
            "cited_papers": " ".join(cited),
            "gold_papers": " ".join(sorted(GOLD[qid], key=int)),
            "all_gold_papers_cited": gold_cited,
            "has_sufficient_evidence": body["has_sufficient_evidence"],
            "keyword_check": check,
            "expected_values": " ".join(expected or []),
            "warnings": " | ".join(body.get("warnings", []))[:200],
        })
    with open(out_csv, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} answers to {out_csv}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "local")
