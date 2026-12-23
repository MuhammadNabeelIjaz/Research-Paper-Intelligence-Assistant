"""Run the round-1 retrieval questions against a freshly built library of the ten research papers.

The script uploads the PDFs through the real upload endpoint (which extracts, chunks and indexes them), then asks
each question twice through /search: once against the whole library ("library") and once restricted to the
question's gold papers ("scoped"). Results use the same CSV schema as the recorded round-1 file, so
scripts/evaluate_retrieval.py can score both the same way.

Gold papers are the round-1 labels, taken from docs/evaluation/02_Retrieval_Evaluation/retrieval_paper_level.csv.
They are not human-verified ground truth, and these questions were used during development, so the result is a
development-set measurement only.

Usage (all output goes to a scratch folder outside the repository):
  python scripts/run_live_retrieval.py <pdf folder> <work folder> <out.csv> [hash|local]
Run with the project's src on PYTHONPATH.
"""

from __future__ import annotations

import csv
import json
import os
import sys
from pathlib import Path

QUESTIONS = {
    1: "What default values does Adam suggest for its hyper-parameters?",
    2: "What share of tokens does BERT mask, and how are they replaced?",
    3: "How does ResNet define the degradation problem, and what evidence shows residual learning addresses it?",
    4: "Why might the jointly trained pneumonia model look better internally than externally?",
    5: "How was the cardiovascular cohort selected and split?",
    6: "How many task instances and repositories does SWE-bench contain?",
    7: "Which algorithm had the highest AUC for cardiovascular risk, and what was the baseline?",
    8: "Where must the answer sit for models to use it best?",
    9: "What limitations do the authors report for the pneumonia study?",
    10: "What limitations does the cardiovascular study acknowledge?",
    11: "Compare the retrieval approach in paper 06 with the RAG paradigms described in paper 07.",
    12: "What does paper 04 imply for how a RAG system should order retrieved passages?",
    13: "Compare how papers 02 and 09 assess whether newer models beat established baselines.",
}
GOLD = {1: {"1"}, 2: {"3"}, 3: {"5"}, 4: {"10"}, 5: {"9"}, 6: {"8"}, 7: {"9"}, 8: {"4"}, 9: {"10"},
        10: {"9"}, 11: {"6", "7"}, 12: {"4"}, 13: {"2", "9"}}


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
        "API_TOKEN": "eval-run-token-" + "x" * 20,  # TestClient is not loopback, so the run uses a token
    })
    from fastapi.testclient import TestClient
    from research_assistant.api.app import create_app
    from research_assistant.api.container import build_container

    client = TestClient(create_app(build_container()), base_url="http://127.0.0.1:8000",
                        headers={"Authorization": "Bearer " + os.environ["API_TOKEN"]})
    pdfs = sorted(Path(pdf_dir).rglob("*.pdf"))
    files = [("files", (p.name, p.read_bytes(), "application/pdf")) for p in pdfs]
    upload = client.post("/documents/upload", files=files, params={"auto_index": "true"})
    upload.raise_for_status()
    body = upload.json()
    doc_ids: dict[str, str] = {}
    upload_report = []
    for item in body["results"]:
        name = item["filename"]
        doc = item.get("document") or {}
        doc_ids[name] = doc.get("id")
        upload_report.append({"file": name, "success": item["success"], "indexed_chunks": item["indexed_chunks"],
                              "index_state": item.get("index_state"), "error": item.get("error")})
    paper_of = {doc_ids[p.name]: p.name.split("_")[0].lstrip("0") for p in pdfs if doc_ids.get(p.name)}
    (work / "upload_report.json").write_text(json.dumps(upload_report, indent=2), encoding="utf-8")

    rows = []
    for qid, question in QUESTIONS.items():
        gold_ids = sorted(GOLD[qid], key=int)
        gold_doc_ids = [d for d, num in paper_of.items() if num in GOLD[qid]]
        for mode in ("library", "scoped"):
            payload = {"query": question, "top_k": 5}
            if mode == "scoped":
                payload["document_ids"] = gold_doc_ids
            response = client.post("/search", json=payload)
            response.raise_for_status()
            hits = response.json()["results"]
            top = [paper_of.get(h["document_id"], "?") for h in hits]
            first = next((i for i, p in enumerate(top, start=1) if p in GOLD[qid]), "none")
            all_in = all(g in top for g in GOLD[qid])
            rows.append({"question": qid, "mode": mode, "gold_papers": " ".join(gold_ids),
                         "top5_papers": " ".join(top), "first_gold_rank": first,
                         "all_gold_papers_in_top5": all_in,
                         "top5_scores": " ".join(f"{h['score']:.3f}" for h in hits),
                         "warnings": " | ".join(response.json().get("warnings", []))[:200]})
    with open(out_csv, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    ok = sum(r["success"] for r in upload_report)
    print(f"uploaded {ok}/{len(pdfs)} papers; wrote {len(rows)} rows to {out_csv}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else "hash")
