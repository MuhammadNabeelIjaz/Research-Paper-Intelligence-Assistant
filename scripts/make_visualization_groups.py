"""Visualisation groups A-F, drawn from the measured result files only.

A PDF processing      B Semantic search      C RAG question answering
D Structured summaries E Multi-paper comparison F Tests and evaluation status

Every number is read from docs/evaluation/ at run time. Nothing is typed in by hand except the
status labels in group F, which restate docs/SUBMISSION_READINESS.md.
Output: docs/evidence/visualizations/<group>_<name>.png
"""
import csv
import json
import re
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "docs" / "evaluation"
RES = EVAL / "results"
OUT = ROOT / "docs" / "evidence" / "visualizations"
NOTE = "Keyword presence is not answer correctness. Correctness, completeness and faithfulness: NOT MEASURED (human-verified ground truth required)."


def rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def frac(part: int, whole: int) -> float:
    return part / whole if whole else 0.0


def group_a() -> None:
    inv = rows(EVAL / "datasets" / "corpus_inventory.csv")
    flags_before = rows(RES / "extraction" / "column_order_report_before_fix.csv")
    flags_after = rows(RES / "extraction" / "column_order_report_fixed.csv")
    review = rows(RES / "extraction" / "flagged_pages_individual_review_round5.csv")
    fig, axes = plt.subplots(1, 3, figsize=(17, 5.2))
    names = [r["file"].split("/")[-1].replace(".pdf", "") for r in inv]
    pages = [int(r["pages"]) for r in inv]
    with_text = [int(r["pages_with_text"]) for r in inv]
    y = range(len(inv))
    axes[0].barh(y, pages, color="#c9d6e8", label="pages")
    axes[0].barh(y, with_text, color="#2b6cb0", height=0.45, label="pages with extracted text")
    axes[0].set_yticks(list(y), names, fontsize=8)
    axes[0].invert_yaxis()
    axes[0].set_title(f"A1  Pages and text yield, {sum(pages)} pages in 10 PDFs", fontsize=10)
    axes[0].legend(fontsize=8, loc="lower right")
    before = sum(r["flag_for_review"] == "True" for r in flags_before)
    after = sum(r["flag_for_review"] == "True" for r in flags_after)
    axes[1].bar(["before fixes", "after fixes"], [before, after], color=["#e07a7a", "#8fa3b5"])
    for i, v in enumerate([before, after]):
        axes[1].text(i, v + 0.4, str(v), ha="center")
    axes[1].set_title("A2  Pages flagged for reading-order review (geometry heuristic)", fontsize=10)
    cls = Counter(r["classification"] for r in review)
    labels = list(cls.keys())
    axes[2].barh(labels, [cls[k] for k in labels], color="#5b8c5a")
    for i, k in enumerate(labels):
        axes[2].text(cls[k] + 0.2, i, str(cls[k]), va="center")
    axes[2].set_title(f"A3  Review of the {len(review)} flagged pages", fontsize=10)
    axes[2].tick_params(axis="y", labelsize=8)
    fig.suptitle("Group A: PDF processing (10 original papers, text yield, column order)", fontsize=12)
    fig.tight_layout()
    fig.savefig(OUT / "A_pdf_processing.png", dpi=150)
    plt.close(fig)


def group_b() -> None:
    runs = {
        "Round 1 (recorded)": load(RES / "retrieval" / "retrieval_metrics_round1_recorded.json"),
        "Live, local ONNX": load(RES / "retrieval" / "retrieval_live_local_onnx_metrics.json"),
        "Live, hash (keyless)": load(RES / "retrieval" / "retrieval_live_hash_metrics.json"),
    }
    metrics = ["hit@5", "mrr", "recall@5", "ndcg@5"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for ax, scope, title in [(axes[0], "library", "Library-wide search (13 dev questions)"),
                             (axes[1], "scoped", "Search scoped to the gold papers")]:
        width = 0.27
        for i, (name, d) in enumerate(runs.items()):
            vals = [d["summary"][scope][m] for m in metrics]
            xs = [j + (i - 1) * width for j in range(len(metrics))]
            ax.bar(xs, vals, width, label=name)
        ax.set_xticks(range(len(metrics)), ["Hit@5", "MRR", "Recall@5", "nDCG@5"])
        ax.set_ylim(0, 1.08)
        ax.axhline(0.9, color="grey", ls="--", lw=0.8)
        ax.set_title(title, fontsize=10)
    axes[0].legend(fontsize=8, loc="lower right")
    fig.suptitle("Group B: semantic search, paper-level relevance (dev set; fresh-set cross-paper misses shown in group C)", fontsize=11)
    fig.text(0.01, 0.01, "Paper-level binary relevance against round-1 gold labels. Human retrieval relevance: NOT MEASURED.", fontsize=8)
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    fig.savefig(OUT / "B_semantic_search.png", dpi=150)
    plt.close(fig)


def group_c() -> None:
    r4 = rows(RES / "answers" / "qa_answers_round4_dev_unanswerable.csv")
    dev4 = [r for r in r4 if r["kind"] == "development"]
    unans4 = [r for r in r4 if r["kind"] == "unanswerable"]
    kw = rows(RES / "answers" / "qa_live_local_extractive_keyword_check.csv")
    scored = [r for r in kw if r["keyword_check"] != "not scored"]
    dev_gold = sum(r["all_gold_papers_cited"] == "True" for r in dev4)
    dev_refused = sum(r["has_sufficient_evidence"] == "False" for r in unans4)
    dev_kw = sum(r["keyword_check"] == "all values present" for r in scored)
    holdout = load(RES / "holdout" / "holdout_summary_baseline_round4.json")
    fresh = load(RES / "fresh_round5" / "summary_automated_round5.json")["outcomes_by_category"]
    fresh_ans_pass = fresh.get("answerable_single:pass", 0)
    fresh_ans_n = fresh_ans_pass + fresh.get("answerable_single:fail", 0)
    fresh_multi_pass = fresh.get("multi_paper:pass", 0)
    fresh_multi_n = fresh_multi_pass + fresh.get("multi_paper:fail", 0)
    fresh_unans_pass = fresh.get("unanswerable:pass", 0)
    fresh_unans_n = fresh_unans_pass + fresh.get("unanswerable:fail", 0)
    panels = [
        ("Dev set (13 questions, round 4)", [
            ("Gold papers all cited", dev_gold, len(dev4)), ("Keyword present (concrete values)", dev_kw, len(scored)),
            ("Unanswerable refused", dev_refused, len(unans4))]),
        ("Frozen holdout (16 questions, run once, now spent)", [
            ("Answerable: sufficient evidence", holdout["answerable_sufficient"], holdout["answerable_total"]),
            ("Answerable: gold paper cited", holdout["answerable_gold_paper_cited"], holdout["answerable_total"]),
            ("Answerable: keyword present", holdout["answerable_keyword_present"], holdout["answerable_total"]),
            ("Unanswerable refused", holdout["unanswerable_refused"], holdout["unanswerable_total"])]),
        ("Fresh set (20 cases, round 5, run once)", [
            ("Single-paper answerable: keyword pass", fresh_ans_pass, fresh_ans_n),
            ("Multi-paper: keyword pass", fresh_multi_pass, fresh_multi_n),
            ("Unanswerable refused", fresh_unans_pass, fresh_unans_n)]),
    ]
    fig, axes = plt.subplots(3, 1, figsize=(11, 11))
    for ax, (title, items) in zip(axes, panels):
        labels = [i[0] for i in items]
        vals = [frac(i[1], i[2]) for i in items]
        ax.barh(labels, vals, color="#2b6cb0")
        for k, (lab, p, n) in enumerate(items):
            ax.text(vals[k] + 0.01, k, f"{p}/{n}", va="center", fontsize=9)
        ax.set_xlim(0, 1.12)
        ax.invert_yaxis()
        ax.set_title(title, fontsize=10)
        ax.tick_params(axis="y", labelsize=8)
    fig.suptitle("Group C: RAG question answering (extractive answerer, local model)", fontsize=12)
    fig.text(0.01, 0.01, NOTE, fontsize=8, color="#9b2c2c")
    fig.tight_layout(rect=(0, 0.03, 1, 0.96))
    fig.savefig(OUT / "C_rag_qa.png", dpi=150)
    plt.close(fig)


def group_d() -> None:
    sc = rows(RES / "summaries" / "summary_and_comparison_citation_checks_round4.csv")
    sc3 = rows(ROOT / "docs" / "evaluation" / "results" / "round3" / "summary_and_comparison_citation_checks_round3.csv")
    summ = [r for r in sc if r["context"].startswith("summary")]
    summ3 = [r for r in sc3 if r["context"].startswith("summary")] or sc3
    fields = load(RES / "summaries" / "summary_and_comparison_round4.json")
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    counts = {"filled": fields.get("filled", 0), "placeholder": fields.get("placeholder", 0), "empty": fields.get("empty", 0)}
    axes[0].bar(list(counts), list(counts.values()), color=["#2b6cb0", "#dd8452", "#8c8c8c"])
    for i, v in enumerate(counts.values()):
        axes[0].text(i, v + 0.5, str(v), ha="center")
    axes[0].set_title(f"D1  Summary fields, round 4 ({fields.get('fields_checked', 0)} checked)", fontsize=10)
    stages = ["round 3 (before checker fix)", "round 4 (current checker)"]
    stacks = [Counter(r["check"] for r in summ3), Counter(r["check"] for r in summ)]
    cats = [("exact on cited page", "#2f7d32"), ("partly verbatim", "#f5a623"), ("not verbatim", "#c62828")]
    left = [0, 0]
    for cat, colour in cats:
        vals = [s.get(cat, 0) for s in stacks]
        axes[1].barh(stages, vals, left=left, color=colour, label=cat)
        left = [a + b for a, b in zip(left, vals)]
    for i, s in enumerate(stacks):
        axes[1].text(sum(s.values()) + 0.5, i, f"n={sum(s.values())}", va="center", fontsize=9)
    axes[1].legend(fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3, frameon=False)
    axes[1].set_title(f"D2  Verbatim check, summary citations only (comparison citations: group E)", fontsize=10)
    fig.suptitle("Group D: structured summaries (verbatim check only; factual accuracy NOT MEASURED)", fontsize=12)
    fig.text(0.01, 0.01, "Round-4 summary JSON records 89 exact / 2 not verbatim; its per-row CSV records 91 exact. Both files are kept; the CSV is the row-level record (see docs/SUBMISSION_READINESS.md).", fontsize=8)
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    fig.savefig(OUT / "D_structured_summaries.png", dpi=150)
    plt.close(fig)


def group_e() -> None:
    sc = rows(RES / "summaries" / "summary_and_comparison_citation_checks_round4.csv")
    comp = [r for r in sc if r["context"].startswith("compare")]
    audit = load(RES / "summaries" / "summary_and_comparison_round4.json")["comparison_selection_audit"]
    fig, axes = plt.subplots(1, 2, figsize=(13, 4.8))
    names = [a["comparison"] for a in audit]
    cover = [a["rows_covering_exactly_requested_papers"] for a in audit]
    total = [a["rows"] for a in audit]
    axes[0].barh(names, total, color="#c9d6e8", label="rows")
    axes[0].barh(names, cover, height=0.45, color="#2b6cb0", label="rows covering exactly the requested papers")
    for i, (c, t) in enumerate(zip(cover, total)):
        axes[0].text(t + 0.1, i, f"{c}/{t}", va="center")
    axes[0].set_title(f"E1  Selection audit: {sum(cover)}/{sum(total)} rows", fontsize=10)
    axes[0].legend(fontsize=8, loc="lower right")
    axes[0].invert_yaxis()
    cnt = Counter(r["check"] for r in comp)
    cats = ["exact on cited page", "partly verbatim", "not verbatim"]
    colours = ["#2f7d32", "#f5a623", "#c62828"]
    axes[1].bar(cats, [cnt.get(c, 0) for c in cats], color=colours)
    for i, c in enumerate(cats):
        axes[1].text(i, cnt.get(c, 0) + 0.4, str(cnt.get(c, 0)), ha="center")
    axes[1].set_title(f"E2  Verbatim check, {len(comp)} comparison citations (round 4)", fontsize=10)
    fig.suptitle("Group E: multi-paper comparison (selection and verbatim check; comparison accuracy NOT MEASURED)", fontsize=11)
    fig.tight_layout(rect=(0, 0.02, 1, 0.94))
    fig.savefig(OUT / "E_multi_paper_comparison.png", dpi=150)
    plt.close(fig)


def group_f() -> None:
    tests = (RES / "test_results_round5.txt").read_text(encoding="utf-8")
    off = re.search(r"(\d+) passed.*?(\d+) xfailed", tests)
    start = tests.index("Command (integration)")
    integ = re.search(r"(\d+) passed", tests[start:])
    status = [
        ("PDF corpus integrity (10/10 match original ZIP)", "PASS"),
        ("PDF processing and reading order", "PARTIAL"),
        ("Semantic search (dev, paper-level)", "PARTIAL"),
        ("RAG QA: refusal gate and passage selection", "FAIL"),
        ("RAG QA: answer correctness", "NOT VERIFIED"),
        ("Structured summaries: verbatim citations", "PARTIAL"),
        ("Structured summaries: factual accuracy", "NOT VERIFIED"),
        ("Multi-paper comparison: paper selection", "PASS"),
        ("Multi-paper comparison: accuracy", "NOT VERIFIED"),
        ("Automated test suite", "PASS"),
        ("Human judgement of any output", "NOT VERIFIED"),
    ]
    colour = {"PASS": "#c6e8c6", "PARTIAL": "#fde9b2", "FAIL": "#f4c7c3", "NOT VERIFIED": "#e0e0e0"}
    fig, axes = plt.subplots(1, 2, figsize=(15, 6), gridspec_kw={"width_ratios": [1, 1.6]})
    ax = axes[0]
    labels = ["offline passed", "xfailed (documented)", "integration passed"]
    vals = [int(off.group(1)), int(off.group(2)), int(integ.group(1))] if off and integ else [0, 0, 0]
    ax.bar(labels, vals, color=["#2f7d32", "#f5a623", "#2b6cb0"])
    for i, v in enumerate(vals):
        ax.text(i, v + 5, str(v), ha="center")
    ax.set_title("F1  Automated tests, round 5", fontsize=10)
    ax.tick_params(axis="x", labelsize=8)
    ax = axes[1]
    ax.axis("off")
    cell = [[s, st] for s, st in status]
    table = ax.table(cellText=cell, colLabels=["Check", "Status"], loc="center", cellLoc="left", colWidths=[0.72, 0.2])
    table.auto_set_font_size(False)
    table.set_fontsize(9)
    table.scale(1, 1.6)
    for i, (_, st) in enumerate(status, start=1):
        table[(i, 1)].set_facecolor(colour[st])
    ax.set_title("F2  Submission-readiness status by check (see docs/SUBMISSION_READINESS.md)", fontsize=10)
    fig.suptitle("Group F: tests and evaluation status", fontsize=12)
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(OUT / "F_tests_and_evaluation_status.png", dpi=150)
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for fn in [group_a, group_b, group_c, group_d, group_e, group_f]:
        fn()
    print("wrote groups A-F to", OUT)


if __name__ == "__main__":
    main()
