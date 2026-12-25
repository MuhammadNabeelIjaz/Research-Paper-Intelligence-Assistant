"""Draw the Round 6 visualisations from docs/evaluation/results/round6/ only. No value is typed in by hand
except the pipeline diagram's stage names. Usage: python scripts/make_round6_charts.py
"""
import csv
import json
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
R = ROOT / "docs/evaluation/results/round6"
OUT = ROOT / "docs/evidence/visualizations"
BLUE, ORANGE, GREY = "#2563a8", "#e07b00", "#9aa5b1"
NOTE = "Round 6 frozen set: author-written from the papers' text, not human-verified. Automated checks, not answer correctness."


def rows(name):
    return list(csv.DictReader((R / name).open(encoding="utf-8")))


def save(fig, name, note=NOTE):
    fig.text(0.01, 0.005, note, fontsize=8, color="#555")
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    fig.savefig(OUT / name, dpi=160)
    plt.close(fig)
    print("wrote", name)


def passes(version, provider):
    data = rows(f"cases_{version}_{provider}_results.csv")
    out = {}
    for cat in ("answerable_single", "multi_paper", "unanswerable"):
        sub = [r for r in data if r["category"] == cat]
        out[cat] = (sum(r["automated_outcome"].startswith("pass") for r in sub), len(sub))
    return out


def bars_before_after(ax, provider, title):
    b, a = passes("before", provider), passes("after", provider)
    names = ["Answerable\n(keyword + gold cited)", "Cross-paper\n(all gold cited)", "Unanswerable\n(refused)"]
    for off, data, colour, label in ((-0.2, b, GREY, "Round 5 code"), (0.2, a, BLUE, "Round 6 code")):
        vals = [p / n for p, n in data.values()]
        ax.bar([i + off for i in range(3)], vals, 0.38, color=colour, label=label)
        for i, (p, n) in enumerate(data.values()):
            ax.text(i + off, p / n + 0.02, f"{p}/{n}", ha="center", fontsize=9)
    ax.set_xticks(range(3), names, fontsize=9)
    ax.set_ylim(0, 1.18)
    ax.set_title(title)
    ax.legend(fontsize=8, loc="upper center", ncol=2)


def confusion(ax, version, title):
    data = rows(f"cases_{version}_local_results.csv")
    m = [[0, 0], [0, 0]]
    for r in data:
        m[0 if r["category"] != "unanswerable" else 1][0 if r["sufficient"] == "True" else 1] += 1
    ax.imshow(m, cmap="Blues")
    for i in range(2):
        for j in range(2):
            ax.text(j, i, m[i][j], ha="center", va="center", fontsize=16, color="white" if m[i][j] > 11 else "black")
    ax.set_xticks([0, 1], ["answered", "refused"])
    ax.set_yticks([0, 1], ["answerable", "unanswerable"])
    ax.set_title(title, fontsize=10)


def retrieval(ax):
    keys = ["hit5", "recall5", "precision5", "rr", "ndcg5"]
    for off, prov, colour in ((-0.2, "local", BLUE), (0.2, "hash", ORANGE)):
        m = json.loads((R / f"retrieval_{prov}_metrics.json").read_text())
        ax.bar([i + off for i in range(5)], [m[k] for k in keys], 0.38, color=colour, label=f"{prov} embeddings")
        for i, k in enumerate(keys):
            ax.text(i + off, m[k] + 0.01, f"{m[k]:.2f}", ha="center", fontsize=8)
    ax.set_xticks(range(5), ["Hit@5", "Recall@5", "Precision@5", "MRR", "nDCG@5"])
    ax.set_ylim(0, 1.2)
    ax.legend(fontsize=8, ncol=2)
    ax.set_title("Paper-level retrieval, 22 queries")


def per_paper(ax, column, title, colour):
    data = rows("processing_local.csv")
    names = [r["file"].split("_")[0] for r in data]
    vals = [float(r[column]) for r in data]
    ax.bar(names, vals, color=colour)
    for i, v in enumerate(vals):
        ax.text(i, v, f"{v:g}", ha="center", va="bottom", fontsize=8)
    ax.set_title(title, fontsize=10)
    ax.set_xlabel("paper number")


def response_times(ax):
    data = rows("cases_after_local_results.csv")
    ax.bar([r["case_id"] for r in data], [float(r["seconds"]) for r in data], color=BLUE)
    ax.tick_params(axis="x", rotation=90, labelsize=7)
    ax.set_ylabel("seconds")
    ax.set_title("/qa response time per case (local model, this machine)", fontsize=10)


def field_matrix(ax):
    data = [r for r in rows("summary_fields.csv") if r["context"].startswith("summary paper")]
    papers = sorted({r["context"] for r in data}, key=lambda c: int(c.split()[-1]))
    fields = list(dict.fromkeys(r["field"] for r in data))
    status = {(r["context"], r["field"]): r["status"] for r in data}
    ax.imshow([[1 if status[(p, f)] == "filled" else 0 for f in fields] for p in papers], cmap="Blues", vmin=-0.3, vmax=1.2, aspect="auto")
    for i, p in enumerate(papers):
        for j, f in enumerate(fields):
            ax.text(j, i, status[(p, f)], ha="center", va="center", fontsize=7, color="white" if status[(p, f)] == "filled" else "black")
    ax.set_xticks(range(len(fields)), [f.replace("_", " ") for f in fields], fontsize=8, rotation=20)
    ax.set_yticks(range(len(papers)), [p.replace("summary ", "") for p in papers], fontsize=8)
    ax.set_title("Summary fields filled (structure only)", fontsize=10)


def comparison_matrix(ax):
    data = [r for r in rows("summary_fields.csv") if r["context"].startswith("compare")]
    cell, contexts, dims = {}, [], []
    for r in data:
        dim = re.sub(r" \(paper \d+\)", "", r["field"])
        c = r["context"].replace("compare ", "")
        contexts += [c] if c not in contexts else []
        dims += [dim] if dim not in dims else []
        done, total = cell.get((c, dim), (0, 0))
        cell[(c, dim)] = (done + (r["status"] == "filled"), total + 1)
    ax.imshow([[cell[(c, d)][0] / cell[(c, d)][1] for c in contexts] for d in dims], cmap="Blues", vmin=0, vmax=1.3, aspect="auto")
    for i, d in enumerate(dims):
        for j, c in enumerate(contexts):
            ax.text(j, i, "{}/{}".format(*cell[(c, d)]), ha="center", va="center", fontsize=9)
    ax.set_xticks(range(len(contexts)), contexts, fontsize=8)
    ax.set_yticks(range(len(dims)), dims, fontsize=8)
    ax.set_title("Comparison matrix: cells filled per paper (not accuracy)", fontsize=10)


def one(name, title, draw, size=(9, 5)):
    fig, ax = plt.subplots(figsize=size)
    draw(ax)
    fig.suptitle(title, fontsize=12)
    save(fig, name)


def pipeline():
    fig, ax = plt.subplots(figsize=(12, 2.6))
    stages = ["PDF upload\nand validation", "PyMuPDF\nextraction", "Section-aware\nchunking", "Embeddings\n(local ONNX)",
              "ChromaDB +\nSQLite", "Retrieval\n(per paper if\ncross-paper)", "Evidence gate\n(terms, identifiers)", "Cited answer\nor refusal"]
    for i, s in enumerate(stages):
        ax.text(i, 0, s, ha="center", va="center", fontsize=8.5, bbox=dict(boxstyle="round,pad=0.5", fc="#e8f0fa", ec=BLUE))
        if i:
            ax.annotate("", (i - 0.55, 0), (i - 0.45, 0), arrowprops=dict(arrowstyle="<-", color=BLUE))
    ax.set_xlim(-0.6, len(stages) - 0.4)
    ax.set_ylim(-1, 1)
    ax.axis("off")
    fig.suptitle("Processing and question-answering pipeline")
    save(fig, "R6_1_pipeline.png", "Diagram of the implemented stages (no measured values).")


def main():
    pipeline()
    fig, axs = plt.subplots(1, 2, figsize=(12, 4.6))
    per_paper(axs[0], "chunks", "Chunks per paper (1308 total)", BLUE)
    per_paper(axs[1], "upload_extract_chunk_index_seconds", "Seconds to upload, extract, chunk and index", ORANGE)
    fig.suptitle("Document processing (10 papers, 217 pages)")
    save(fig, "R6_2_processing.png", "Measured once on the build machine; timings vary by hardware.")
    one("R6_3_retrieval.png", "Semantic retrieval on the Round 6 set", retrieval)
    fig, axs = plt.subplots(1, 2, figsize=(13, 5))
    bars_before_after(axs[0], "local", "Local ONNX embeddings")
    bars_before_after(axs[1], "hash", "Hash (keyless) embeddings")
    fig.suptitle("Question answering: same frozen questions on Round 5 and Round 6 code")
    save(fig, "R6_4_qa_before_after.png")
    fig, axs = plt.subplots(1, 2, figsize=(9, 4.4))
    confusion(axs[0], "before", "Round 5 code")
    confusion(axs[1], "after", "Round 6 code")
    fig.suptitle("Answer / refuse confusion matrix (local model)")
    save(fig, "R6_5_refusal_confusion.png", "Actual class by row. 'answered' does not mean answered correctly.")
    one("R6_6_response_time.png", "Response time", response_times, (11, 4))
    one("R6_7_summary_fields.png", "Structured summaries", field_matrix, (10, 6))
    one("R6_8_comparison_matrix.png", "Multi-paper comparison", comparison_matrix, (10, 4.8))

    fig, axs = plt.subplots(3, 2, figsize=(16, 16))
    bars_before_after(axs[0][0], "local", "QA checks, local model (before / after)")
    retrieval(axs[0][1])
    confusion(axs[1][0], "after", "Answer / refuse, Round 6, local")
    per_paper(axs[1][1], "chunks", "Chunks per paper", BLUE)
    field_matrix(axs[2][0])
    comparison_matrix(axs[2][1])
    fig.suptitle("RPIA consolidated evaluation dashboard, Round 6 (answer correctness and factual accuracy: NOT MEASURED)", fontsize=15)
    save(fig, "00_Consolidated_Evaluation_Dashboard.png")


if __name__ == "__main__":
    main()
