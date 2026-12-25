"""End-to-end evaluation on the synthetic corpus, over HTTP against a real API server.

Usage: python scripts/run_synthetic_evaluation.py --embeddings local --out results.json
The language model is always the extractive fallback, so no API key is used.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import re
import socket
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import pymupdf

sys.path.insert(0, str(Path(__file__).parent))
import synthetic_corpus as corpus  # noqa: E402

KS = (1, 3, 5, 10)
SUMMARY_FIELDS = {"research_problem": "problem", "objective": "objective", "method": "method",
                  "dataset": "dataset", "key_findings": "results", "limitations": "limitations"}
COMPARE_FIELDS = {"Objectives": "objective", "Methods": "method", "Datasets": "dataset",
                  "Evaluation Metrics": "metric", "Key Findings": "results", "Limitations": "limitations"}


def words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower())


def norm(text: str) -> str:
    return " ".join(text.replace("-\n", "-").split()).lower()


def overlap(predicted: str, gold: str) -> tuple[float, float, float]:
    """Token precision, recall and F1."""
    p, g = words(predicted), words(gold)
    pool = list(g)
    hit = 0
    for token in p:
        if token in pool:
            pool.remove(token)
            hit += 1
    precision = hit / len(p) if p else 0.0
    recall = hit / len(g) if g else 0.0
    return precision, recall, 2 * precision * recall / (precision + recall) if hit else 0.0


def mean(values) -> float:
    values = list(values)
    return round(statistics.fmean(values), 4) if values else 0.0


def evidence_sentence(paper: dict, field: str, answer: str) -> str:
    return next(s for s in re.split(r"(?<=\.)\s+", paper[field]) if answer.lower() in s.lower())


def ranking_metrics(ranked: list[str], relevant: set[str]) -> dict:
    out = {}
    for k in KS:
        hits = [1 if c in relevant else 0 for c in ranked[:k]]
        ideal = sum(1 / math.log2(i + 2) for i in range(min(k, len(relevant))))
        out[f"precision@{k}"] = sum(hits) / k
        out[f"recall@{k}"] = sum(hits) / len(relevant)
        out[f"hit@{k}"] = float(any(hits))
        out[f"ndcg@{k}"] = sum(h / math.log2(i + 2) for i, h in enumerate(hits)) / ideal
    out["mrr"] = next((1 / (i + 1) for i, c in enumerate(ranked[:10]) if c in relevant), 0.0)
    return out


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def peak_rss_mb(pid: int) -> float | None:
    try:  # Linux only
        status = Path(f"/proc/{pid}/status").read_text()
        return round(int(re.search(r"VmHWM:\s+(\d+)", status).group(1)) / 1024, 1)
    except (OSError, AttributeError):
        return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--embeddings", default="local", choices=["local", "hash"])
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    work = Path(tempfile.mkdtemp(prefix="rpia-eval-"))
    pdfs = corpus.write_pdfs(work / "pdfs")
    port = free_port()
    env = dict(os.environ, DATA_DIR=str(work / "data"), EMBEDDING_PROVIDER=args.embeddings, LLM_PROVIDER="extractive",
               API_TOKEN="", DB_PATH="", PDF_STORAGE_DIR="", CHROMA_PERSIST_DIR="", GROUNDING_VERIFIER="off")
    log = open(work / "server.log", "w")
    started = time.perf_counter()
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "research_assistant.api.app:get_default_app", "--factory",
                               "--host", "127.0.0.1", "--port", str(port)], env=env, stdout=log, stderr=subprocess.STDOUT)
    client = httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=300)
    latency: dict[str, list[float]] = {}

    def call(kind: str, method: str, url: str, **kwargs):
        begin = time.perf_counter()
        response = client.request(method, url, **kwargs)
        latency.setdefault(kind, []).append((time.perf_counter() - begin) * 1000)
        response.raise_for_status()
        return response.json()

    try:
        for _ in range(200):
            try:
                if client.get("/health").status_code == 200:
                    break
            except httpx.HTTPError:
                time.sleep(0.1)
        startup_s = time.perf_counter() - started

        ids, docs = {}, {}
        for paper, path in zip(corpus.PAPERS, pdfs):
            item = call("upload_and_index", "POST", "/documents/upload",
                        files={"files": (path.name, path.read_bytes(), "application/pdf")})["results"][0]
            assert item["success"], item
            ids[paper["key"]] = item["document"]["id"]
            docs[paper["key"]] = item["document"]
        key_of = {v: k for k, v in ids.items()}

        # Extraction: compare stored page text with the text PyMuPDF was asked to draw.
        pages_ok, recalls, precisions, meta = 0, [], [], {"title": [], "authors": [], "year": []}
        for paper in corpus.PAPERS:
            pages = call("pages", "GET", f"/documents/{ids[paper['key']]}/pages")
            expected = corpus.layout(paper)
            pages_ok += len(pages) == len(expected)
            for number, (page, sections) in enumerate(zip(pages, expected), start=1):
                gold = " ".join(f"{h} {t}" for h, t in sections)
                if number == 1:
                    gold = f"{paper['title']} {paper['authors']} Published {paper['year']} {gold}"
                precision, recall, _ = overlap(page["text"], f"{gold} {number}")
                precisions.append(precision)
                recalls.append(recall)
            doc = docs[paper["key"]]
            meta["title"].append(norm(doc["title"] or "") == norm(paper["title"]))
            meta["authors"].append(all(a in (doc["authors"] or "") for a in paper["authors"].split(", ")))
            meta["year"].append(doc["year"] == paper["year"])
        extraction = {"documents": len(corpus.PAPERS), "pages": len(recalls), "page_count_accuracy": pages_ok / len(corpus.PAPERS),
                      "word_precision": mean(precisions), "word_recall_completeness": mean(recalls),
                      "metadata_accuracy": {k: mean(v) for k, v in meta.items()}}

        chunks = {k: call("chunks", "GET", f"/documents/{v}/chunks") for k, v in ids.items()}

        search = {"library": [], "scoped": []}
        qa_cases, citations = [], []
        for paper in corpus.PAPERS:
            key = paper["key"]
            for question, answer, field in paper["qa"]:
                page = corpus.gold_page(paper, field)
                relevant = {c["id"] for c in chunks[key] if answer.lower() in norm(c["text"])}
                assert relevant, (key, question)
                for mode, scope in (("library", None), ("scoped", [ids[key]])):
                    hits = call("search", "POST", "/search", json={"query": question, "top_k": 10, "document_ids": scope})["results"]
                    search[mode].append(ranking_metrics([h["chunk_id"] for h in hits], relevant))
                reply = call("qa", "POST", "/qa", json={"question": question, "top_k": 5})
                body = re.sub(r"\[[^\]]*p\.[^\]]*\]", " ", reply["answer"])
                sentence = evidence_sentence(paper, field, answer)
                answered = reply["has_sufficient_evidence"]
                precision, recall, f1 = overlap(body, sentence) if answered else (0.0, 0.0, 0.0)
                cited = {(key_of[c["document_id"]], p) for c in reply["citations"] for p in range(c["page_start"], c["page_end"] + 1)} if answered else set()
                qa_cases.append({"paper": key, "question": question, "expected": answer, "answer": reply["answer"], "answered": answered,
                                 "contains_expected": answered and answer.lower() in norm(body),
                                 "exact_match": answered and words(body) == words(sentence),
                                 "token_precision": precision, "token_recall": recall, "token_f1": f1,
                                 "citation_precision": (sum(c == (key, page) for c in cited) / len(cited)) if cited else 0.0,
                                 "citation_recall": float((key, page) in cited)})
                if answered:
                    citations += reply["citations"]

        cross = []
        for question, gold in corpus.CROSS:
            hits = call("search", "POST", "/search", json={"query": question, "top_k": 10})["results"]
            ranked = [key_of[h["document_id"]] for h in hits]
            reply = call("qa", "POST", "/qa", json={"question": question, "top_k": 5})
            cited = {key_of[c["document_id"]] for c in reply["citations"]} if reply["has_sufficient_evidence"] else set()
            citations += reply["citations"] if reply["has_sufficient_evidence"] else []
            row = {"question": question, "gold": gold, "cited": sorted(cited), "answered": reply["has_sufficient_evidence"],
                   "answer_recall": len(cited & set(gold)) / 2, "answer_precision": len(cited & set(gold)) / len(cited) if cited else 0.0}
            for k in KS[1:]:
                row[f"recall@{k}"] = len(set(ranked[:k]) & set(gold)) / 2
                row[f"hit@{k}"] = float(bool(set(ranked[:k]) & set(gold)))
            cross.append(row)

        refusals = []
        for question in corpus.UNANSWERABLE:
            reply = call("qa", "POST", "/qa", json={"question": question, "top_k": 5})
            refusals.append({"question": question, "refused": not reply["has_sufficient_evidence"], "answer": reply["answer"]})

        tp = sum(r["refused"] for r in refusals)
        fn = len(refusals) - tp
        fp = sum(not c["answered"] for c in qa_cases) + sum(not c["answered"] for c in cross)
        tn = len(qa_cases) + len(cross) - fp
        ref_precision = tp / (tp + fp) if tp + fp else 0.0
        ref_recall = tp / len(refusals)

        # A citation is verbatim when its excerpt occurs on one of the cited pages.
        page_text = {}

        def verbatim(cit: dict) -> bool:
            key = key_of[cit["document_id"]]
            if key not in page_text:
                with pymupdf.open(work / "pdfs" / f"{key}_{next(p['name'] for p in corpus.PAPERS if p['key'] == key)}.pdf") as pdf:
                    page_text[key] = [norm(p.get_text()) for p in pdf]
            excerpt = norm(cit["excerpt"]).strip(" .…")
            return bool(excerpt) and excerpt in " ".join(page_text[key][cit["page_start"] - 1:cit["page_end"]])

        def field_score(value: str, citations_for: list, paper: dict, field: str) -> dict:
            gold = paper[field]
            empty = value.startswith(("Not found", "Not specified"))
            text = norm(re.sub(r"\[[^\]]*p\.[^\]]*\]", " ", value))
            sentences = [s for s in re.split(r"(?<=\.)\s+", text) if len(words(s)) > 3]
            source = norm(" ".join(f"{h} {t}" for page in corpus.layout(paper) for h, t in page))
            return {"paper": paper["key"], "field": field, "value": value, "expected_present": bool(gold), "filled": not empty,
                    "correct": (empty and not gold) or (not empty and bool(gold) and overlap(text, gold)[1] >= 0.6),
                    "supported": None if empty else mean(s.rstrip(".") in source for s in sentences),
                    "citations_verbatim": [verbatim(c) for c in citations_for]}

        summaries = []
        for paper in corpus.PAPERS:
            reply = call("summary", "POST", f"/summaries/{ids[paper['key']]}")
            summaries += [field_score(reply[name], reply["citations"].get(name, []), paper, field) for name, field in SUMMARY_FIELDS.items()]

        comparisons = []
        by_key = {p["key"]: p for p in corpus.PAPERS}
        for _, pair in corpus.CROSS[::2]:
            reply = call("compare", "POST", "/compare", json={"document_ids": [ids[k] for k in pair]})
            for row in reply["rows"]:
                for key in pair:
                    comparisons.append(field_score(row["values_by_paper"][ids[key]], row["citations_by_paper"][ids[key]],
                                                   by_key[key], COMPARE_FIELDS[row["dimension"]]))

        def fields_summary(rows: list[dict]) -> dict:
            present = [r for r in rows if r["expected_present"]]
            absent = [r for r in rows if not r["expected_present"]]
            flags = [v for r in rows for v in r["citations_verbatim"]]
            return {"fields": len(rows), "field_accuracy": mean(r["correct"] for r in rows),
                    "completeness": mean(r["filled"] for r in present),
                    "absent_fields": len(absent), "absent_correctly_marked": mean(not r["filled"] for r in absent),
                    "extractive_support": mean(r["supported"] for r in rows if r["supported"] is not None),
                    "citations": len(flags), "citations_verbatim_rate": mean(flags),
                    "per_field_accuracy": {f: mean(r["correct"] for r in rows if r["field"] == f) for f in sorted({r["field"] for r in rows})}}

        rss = peak_rss_mb(server.pid)
        embed_chunks = sum(len(c) for c in chunks.values())
    finally:
        client.close()
        server.terminate()
        server.wait(timeout=30)
        log.close()

    average = lambda rows: {m: mean(r[m] for r in rows) for m in rows[0]}  # noqa: E731
    verbatim_flags = [verbatim(c) for c in citations]
    report = {
        "environment": {"python": platform.python_version(), "platform": platform.platform(), "embeddings": args.embeddings, "llm": "extractive"},
        "dataset": {"papers": len(corpus.PAPERS), "pages": extraction["pages"], "chunks": embed_chunks,
                    "answerable": len(qa_cases), "cross_paper": len(cross), "unanswerable": len(refusals)},
        "extraction": extraction,
        "search_library": average(search["library"]), "search_scoped": average(search["scoped"]),
        "cross_paper": {k: mean(r[k] for r in cross) for k in cross[0] if k not in ("question", "gold", "cited")},
        "rag": {m: mean(c[m] for c in qa_cases) for m in ("answered", "contains_expected", "exact_match", "token_precision", "token_recall", "token_f1")},
        "citations": {"precision": mean(c["citation_precision"] for c in qa_cases if c["answered"]),
                      "recall": mean(c["citation_recall"] for c in qa_cases), "count": len(verbatim_flags), "verbatim_rate": mean(verbatim_flags)},
        "unanswerable": {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": round(ref_precision, 4), "recall_refusal_rate": round(ref_recall, 4),
                         "f1": round(2 * ref_precision * ref_recall / (ref_precision + ref_recall), 4) if tp else 0.0},
        "summaries": fields_summary(summaries), "comparisons": fields_summary(comparisons),
        "performance": {"startup_s": round(startup_s, 2), "peak_rss_mb": rss,
                        "latency_ms": {k: {"n": len(v), "mean": round(statistics.fmean(v), 1), "p95": round(sorted(v)[max(0, math.ceil(0.95 * len(v)) - 1)], 1)}
                                       for k, v in latency.items() if k in ("upload_and_index", "search", "qa", "summary", "compare")}},
        "cases": {"qa": qa_cases, "cross": cross, "refusals": refusals, "summaries": summaries, "comparisons": comparisons},
    }
    Path(args.out).write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "cases"}, indent=1))


if __name__ == "__main__":
    main()
