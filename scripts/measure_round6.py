"""Measure per-paper processing (time, chunks) and paper-level retrieval on the frozen Round 6 set.

Retrieval (top 5 passages, local or hash embeddings): Hit@5, Recall@5 (gold papers found), Precision@5
(share of passages from a gold paper), MRR (first gold passage), nDCG@5 (one gain per gold paper, at its first passage).
Unanswerable cases have no gold paper and are excluded.
Usage: python scripts/measure_round6.py <pdf folder> <work folder> <out folder> [local|hash]
"""
from __future__ import annotations

import csv
import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_common import build_client  # noqa: E402

CASES = Path(__file__).resolve().parents[1] / "docs/evaluation/datasets/cases_frozen_round6.csv"


def write(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def main(pdf_dir: str, work_dir: str, out_dir: str, provider: str) -> None:
    client = build_client(Path(work_dir), provider)
    out = Path(out_dir)
    paper_of, processing = {}, []
    for pdf in sorted(Path(pdf_dir).rglob("*.pdf"), key=lambda p: p.name):
        started = time.perf_counter()
        r = client.post("/documents/upload", files=[("files", (pdf.name, pdf.read_bytes(), "application/pdf"))],
                        params={"auto_index": "true"})
        r.raise_for_status()
        seconds = time.perf_counter() - started
        doc = r.json()["results"][0]["document"]
        paper_of[doc["id"]] = pdf.name.split("_")[0].lstrip("0")
        chunks = client.app.state.container.chunk_service.get_chunks(doc["id"])
        processing.append({"file": pdf.name, "pages": doc["page_count"], "chunks": len(chunks),
                           "upload_extract_chunk_index_seconds": round(seconds, 2), "status": doc["status"]})
    write(out / f"processing_{provider}.csv", processing)
    rows = []
    for c in list(csv.DictReader(CASES.open(encoding="utf-8"))):
        gold = set(c["gold_papers"].split())
        if not gold:
            continue
        hits = client.post("/search", json={"query": c["question"], "top_k": 5}).json()["results"]
        ranked = [paper_of[h["document_id"]] for h in hits]
        seen: set[str] = set()
        dcg = 0.0
        for i, p in enumerate(ranked):
            if p in gold and p not in seen:
                seen.add(p)
                dcg += 1 / math.log2(i + 2)
        ideal = sum(1 / math.log2(i + 2) for i in range(len(gold)))
        rank = next((i + 1 for i, p in enumerate(ranked) if p in gold), 0)
        rows.append({"case_id": c["case_id"], "category": c["category"], "gold": c["gold_papers"], "top5": " ".join(ranked),
                     "hit5": int(bool(seen)), "recall5": len(seen) / len(gold),
                     "precision5": sum(p in gold for p in ranked) / 5, "rr": 1 / rank if rank else 0.0, "ndcg5": dcg / ideal})
    write(out / f"retrieval_{provider}.csv", rows)
    mean = {k: round(sum(r[k] for r in rows) / len(rows), 3) for k in ("hit5", "recall5", "precision5", "rr", "ndcg5")}
    mean["queries"] = len(rows)
    (out / f"retrieval_{provider}_metrics.json").write_text(json.dumps(mean, indent=2), encoding="utf-8")
    print(provider, mean, "chunks", sum(p["chunks"] for p in processing), "pages", sum(p["pages"] for p in processing))


if __name__ == "__main__":
    main(*sys.argv[1:5])
