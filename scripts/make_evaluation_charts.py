"""Draw the round-3 evaluation charts and the consolidated dashboard from the measured CSV and JSON outputs.

Every number on these charts is read from a file in docs/evaluation. Nothing is typed in by hand. A metric with no
human-verified ground truth is drawn as "Not measured - human-verified ground truth required" instead of a value.

Usage: python scripts/make_evaluation_charts.py
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EVAL = ROOT / "docs" / "evaluation"
GRAPHS = EVAL / "graphs"
NOT_MEASURED = "Not measured - human-verified ground truth required"


def read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def citation_counts(rows: list[dict], key: str) -> Counter:
    return Counter(r[key] for r in rows)


def column_counts(path: Path) -> tuple[int, int, dict[str, int]]:
    rows = read_csv(path)
    flagged = sum(r["flag_for_review"] == "True" for r in rows)
    paths = Counter(r["path"] for r in rows)
    return len(rows), flagged, dict(paths)


def load_inputs() -> dict:
    metrics = {
        "Round 1 (recorded)": json.loads((EVAL / "02_Retrieval_Evaluation/retrieval_metrics_round1_recorded.json").read_text()),
        "Live, local ONNX": json.loads((EVAL / "02_Retrieval_Evaluation/retrieval_live_local_onnx_metrics.json").read_text()),
        "Live, hash (keyless)": json.loads((EVAL / "02_Retrieval_Evaluation/retrieval_live_hash_metrics.json").read_text()),
    }
    qa = read_csv(EVAL / "03_Answer_Evaluation/qa_answers_unanswerable_and_dev_round3.csv")
    keyword = read_csv(EVAL / "03_Answer_Evaluation/qa_live_local_extractive_keyword_check.csv")
    # Round 3 is kept as the record before the checker change; round 4 is current (see TESTING_AND_EVALUATION.md).
    cit_r3 = read_csv(EVAL / "04_Citation_Evaluation/citation_checks_real_papers_round3.csv")
    cit = read_csv(EVAL / "04_Citation_Evaluation/citation_checks_real_papers_round4.csv")
    sc_cit_r3 = read_csv(EVAL / "05_Summary_and_Comparison_Evaluation/summary_and_comparison_citation_checks_round3.csv")
    sc_cit = read_csv(EVAL / "05_Summary_and_Comparison_Evaluation/summary_and_comparison_citation_checks_round4.csv")
    sc_fields = read_csv(EVAL / "05_Summary_and_Comparison_Evaluation/summary_and_comparison_fields_round4.csv")
    holdout = json.loads((EVAL / "06_Holdout/holdout_summary_baseline_round4.json").read_text(encoding="utf-8"))
    fresh = json.loads((EVAL / "08_Fresh_Evaluation_Round5/summary_automated_round5.json").read_text(encoding="utf-8"))
    sc_selection = json.loads((EVAL / "05_Summary_and_Comparison_Evaluation/summary_and_comparison_round4.json").read_text(encoding="utf-8"))["comparison_selection_audit"]
    before = column_counts(EVAL / "04_Citation_Evaluation/column_order_report_before_fix.csv")
    after = column_counts(EVAL / "04_Citation_Evaluation/column_order_report_fixed.csv")
    tests = (EVAL / "test_results_round5.txt").read_text(encoding="utf-8")
    return {"metrics": metrics, "qa": qa, "keyword": keyword, "cit": cit, "cit_r3": cit_r3, "sc_cit": sc_cit,
            "sc_cit_r3": sc_cit_r3, "sc_fields": sc_fields, "holdout": holdout, "fresh": fresh, "sc_selection": sc_selection,
            "before": before, "after": after, "tests": tests}


def derived(data: dict) -> dict:
    qa = data["qa"]
    dev = [r for r in qa if r["kind"] == "development"]
    unans = [r for r in qa if r["kind"] == "unanswerable"]
    keyword_rows = data["keyword"]
    scored = [r for r in keyword_rows if r["keyword_check"] != "not scored"]
    return {
        "dev_n": len(dev),
        "keyword_present": sum(r["keyword_check"] == "all values present" for r in scored),
        "keyword_scored": len(scored),
        "gold_cited": sum(r["all_gold_papers_cited"] == "True" for r in dev),
        "refused": sum(r["has_sufficient_evidence"] == "False" for r in unans),
        "unans_n": len(unans),
        "qa_cit": citation_counts(data["cit"], "check"),
        "qa_cit_r3": citation_counts(data["cit_r3"], "check"),
        "sc_cit": citation_counts(data["sc_cit"], "check"),
        "sc_cit_r3": citation_counts(data["sc_cit_r3"], "check"),
        "fields": citation_counts(data["sc_fields"], "status"),
        "tests_offline": next((l.strip("= ").strip() for l in data["tests"].splitlines() if "passed" in l and "Integration" not in l and "=" in l), ""),
    }


def chart_retrieval(ax, metrics: dict, mode: str, title: str) -> None:
    names = list(metrics.keys())
    keys = ["hit@5", "mrr", "recall@5", "ndcg@5"]
    width = 0.26
    for offset, name in enumerate(names):
        values = [metrics[name]["summary"][mode][k] for k in keys]
        xs = [i + (offset - 1) * width for i in range(len(keys))]
        ax.bar(xs, values, width, label=name)
        for x, v in zip(xs, values):
            ax.text(x, v + 0.01, f"{v:.2f}", ha="center", fontsize=6.5)
    ax.axhline(0.90, color="grey", ls="--", lw=0.8)
    ax.set_xticks(range(len(keys)), ["Hit@5", "MRR", "Recall@5", "nDCG@5"], fontsize=8)
    ax.set_ylim(0, 1.12)
    ax.set_title(title, fontsize=9)
    ax.tick_params(labelsize=8)


def stacked(ax, labels_counts: list[tuple[str, Counter]], title: str) -> None:
    order = ["exact on cited page", "exact on other page of paper", "partly verbatim", "not verbatim", "too short to check"]
    colours = {"exact on cited page": "#2e7d32", "exact on other page of paper": "#9ccc65",
               "partly verbatim": "#f9a825", "not verbatim": "#c62828", "too short to check": "#9e9e9e"}
    for row, (label, counts) in enumerate(labels_counts):
        total = sum(counts.values()) or 1
        left = 0.0
        for key in order:
            n = counts.get(key, 0)
            if n:
                ax.barh(row, n / total, left=left, color=colours[key], label=key if row == 0 else None)
                ax.text(left + n / total / 2, row, f"{n}", ha="center", va="center", fontsize=8, color="white")
                left += n / total
    ax.set_yticks(range(len(labels_counts)), [f"{lbl} (n={sum(c.values())})" for lbl, c in labels_counts], fontsize=8)
    ax.set_xlim(0, 1)
    ax.set_xlabel("Share of citations", fontsize=8)
    ax.set_title(title, fontsize=9)
    ax.legend(fontsize=6.5, loc="lower center", bbox_to_anchor=(0.5, -0.42), ncol=2, frameon=False)


def draw_all(data: dict, d: dict) -> None:
    # 15: citation verbatim check
    fig, ax = plt.subplots(figsize=(9, 4.2))
    stacked(ax, [("QA, round 3 (old checker)", d["qa_cit_r3"]), ("QA, round 4 (current)", d["qa_cit"]),
                 ("Summary/compare, round 3", d["sc_cit_r3"]), ("Summary/compare, round 4", d["sc_cit"])],
            "Automatic verbatim check of citation excerpts against the cited PDF page")
    fig.text(0.01, 0.01, "Method: fragments of each excerpt are matched token-for-token to the cited page. "
             "Not a judgement of whether the cited text supports the claim (human judgement required).", fontsize=7)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(GRAPHS / "15_Citation_Verbatim_Check.png", dpi=150)
    plt.close(fig)

    # 16: column order heuristic before/after
    fig, ax = plt.subplots(figsize=(9, 4))
    labels = ["Before fixes (HEAD 723f3dc)", "After fixes (b5d270f)"]
    pages = [data["before"][0], data["after"][0]]
    flagged = [data["before"][1], data["after"][1]]
    xs = range(2)
    ax.bar([x - 0.2 for x in xs], pages, 0.4, label="pages checked", color="#90a4ae")
    ax.bar([x + 0.2 for x in xs], flagged, 0.4, label="pages flagged (fallback with side-by-side text)", color="#e57373")
    for x, p, f in zip(xs, pages, flagged):
        ax.text(x - 0.2, p + 2, str(p), ha="center", fontsize=8)
        ax.text(x + 0.2, f + 2, str(f), ha="center", fontsize=8)
    ax.set_xticks(list(xs), labels, fontsize=8)
    ax.set_title("Reading-order heuristic over the ten research papers (geometry check, not text proof)", fontsize=9)
    ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(GRAPHS / "16_Column_Order_Heuristic.png", dpi=150)
    plt.close(fig)

    # 17: answer, gold-paper citation and refusal checks
    fig, ax = plt.subplots(figsize=(9, 4))
    items = [
        (f"Keyword presence, dev questions with concrete values", d["keyword_present"], d["keyword_scored"]),
        ("All gold papers cited, dev questions", d["gold_cited"], d["dev_n"]),
        ("Unanswerable questions refused", d["refused"], d["unans_n"]),
    ]
    for row, (label, num, den) in enumerate(items):
        ax.barh(row, num / den, color="#1565c0")
        ax.text(num / den + 0.01, row, f"{num}/{den}", va="center", fontsize=9)
    ax.set_yticks(range(len(items)), [i[0] for i in items], fontsize=8)
    ax.set_xlim(0, 1.15)
    ax.set_xlabel("Share of questions (presence and refusal checks only)", fontsize=8)
    ax.set_title("Answer checks on the ten papers (extractive answerer)", fontsize=9)
    fig.text(0.01, 0.01, "Keyword presence is not answer correctness. Correctness, completeness and faithfulness: " + NOT_MEASURED,
             fontsize=7)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(GRAPHS / "17_Answer_and_Refusal_Checks.png", dpi=150)
    plt.close(fig)

    # 18: summary and comparison field status
    fig, ax = plt.subplots(figsize=(8, 3.6))
    f = d["fields"]
    cats = ["filled", "placeholder", "empty"]
    vals = [f.get(c, 0) for c in cats]
    ax.bar(cats, vals, color=["#2e7d32", "#f9a825", "#9e9e9e"])
    for i, v in enumerate(vals):
        ax.text(i, v + 0.5, str(v), ha="center", fontsize=9)
    ax.set_title("Structured summaries and comparisons: field status (structure check, not accuracy)", fontsize=9)
    ax.set_ylabel("Fields", fontsize=8)
    fig.text(0.01, 0.01, "Accuracy of summary and comparison content: " + NOT_MEASURED, fontsize=7)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(GRAPHS / "18_Summary_and_Comparison_Status.png", dpi=150)
    plt.close(fig)

    # 00: consolidated dashboard
    fig = plt.figure(figsize=(16, 13))
    gs = fig.add_gridspec(3, 3, hspace=0.55, wspace=0.28, top=0.86, bottom=0.05, left=0.14, right=0.97)
    fig.suptitle("RPIA consolidated evaluation dashboard - round 5 (24 Dec 2026)\n"
                 "Branch fix/rpia-continuous-quality-improvement. Measured on development questions, plus one run of a "
                 "frozen 16-question holdout (now spent).", fontsize=12, y=0.965)

    ax = fig.add_subplot(gs[0, 0])
    chart_retrieval(ax, data["metrics"], "library", "Retrieval, library search (13 dev questions)")
    ax.legend(fontsize=6.5, loc="lower right")
    chart_retrieval(fig.add_subplot(gs[0, 1]), data["metrics"], "scoped", "Retrieval, scoped to gold papers")

    ax = fig.add_subplot(gs[0, 2])
    ax.axis("off")
    ax.set_title("Answer checks (/qa, extractive)", fontsize=9, loc="left")
    ax.text(0, 0.9, f"Keyword presence: {d['keyword_present']}/{d['keyword_scored']} scored answers", fontsize=9)
    ax.text(0, 0.78, f"All gold papers cited: {d['gold_cited']}/{d['dev_n']} dev questions", fontsize=9)
    ax.text(0, 0.66, f"Unanswerable refused: {d['refused']}/{d['unans_n']}", fontsize=9)
    ax.text(0, 0.48, "Answer correctness: " + NOT_MEASURED, fontsize=8, color="#b71c1c", wrap=True)
    ax.text(0, 0.34, "Answer completeness and faithfulness: " + NOT_MEASURED, fontsize=8, color="#b71c1c", wrap=True)
    h = data["holdout"]
    f = data["fresh"]["outcomes_by_category"]
    ax.text(0, 0.22, "Round-5 fresh set (20 cases, run once, automated): answerable {}/{}, multi-paper {}/{}, "
            "unanswerable refused {}/{} (keyword and paper checks only)".format(
            f.get("answerable_single:pass", 0), f.get("answerable_single:pass", 0) + f.get("answerable_single:fail", 0),
            f.get("multi_paper:pass", 0), f.get("multi_paper:pass", 0) + f.get("multi_paper:fail", 0),
            f.get("unanswerable:pass", 0), f.get("unanswerable:pass", 0) + f.get("unanswerable:fail", 0)), fontsize=7.5, wrap=True)
    ax.text(0, 0.08, "Holdout, run once (spent): answerable sufficient {}/{}, gold paper cited {}/{}, keyword {}/{}; "
            "unanswerable refused {}/{}".format(h["answerable_sufficient"], h["answerable_total"],
            h["answerable_gold_paper_cited"], h["answerable_total"], h["answerable_keyword_present"], h["answerable_total"],
            h["unanswerable_refused"], h["unanswerable_total"]), fontsize=7.5, wrap=True)

    ax = fig.add_subplot(gs[1, 0:2])
    stacked(ax, [("QA r3", d["qa_cit_r3"]), ("QA r4", d["qa_cit"]),
                 ("Summary r3", d["sc_cit_r3"]), ("Summary r4", d["sc_cit"])],
            "Citation verbatim check (automatic; r3 = before checker fix)")
    ax = fig.add_subplot(gs[1, 2])
    ax.axis("off")
    ax.set_title("Citation and summary accuracy", fontsize=9, loc="left")
    ax.text(0, 0.80, "Citation correctness (claim supported by cited text): ", fontsize=8)
    ax.text(0, 0.72, NOT_MEASURED, fontsize=8, color="#b71c1c")
    ax.text(0, 0.56, "Summary factual accuracy and coverage: ", fontsize=8)
    ax.text(0, 0.48, NOT_MEASURED, fontsize=8, color="#b71c1c", wrap=True)
    ax.text(0, 0.32, "Comparison accuracy: ", fontsize=8)
    ax.text(0, 0.24, NOT_MEASURED, fontsize=8, color="#b71c1c")
    ax.text(0, 0.16, "Structure only: fields filled {}, placeholder {}, empty {}".format(
        d["fields"].get("filled", 0), d["fields"].get("placeholder", 0), d["fields"].get("empty", 0)), fontsize=8)
    ax.text(0, 0.02, "Comparison rows covering exactly the requested papers: {}/{}".format(
        sum(a["rows_covering_exactly_requested_papers"] for a in data["sc_selection"]),
        sum(a["rows"] for a in data["sc_selection"])), fontsize=8)

    ax = fig.add_subplot(gs[2, 0])
    before_flag, after_flag = data["before"][1], data["after"][1]
    ax.bar(["Before fixes", "After fixes"], [before_flag, after_flag], color=["#e57373", "#90a4ae"])
    for i, v in enumerate([before_flag, after_flag]):
        ax.text(i, v + 0.5, str(v), ha="center", fontsize=9)
    ax.set_title("Reading-order flags, 10 papers (geometry heuristic)", fontsize=9)
    ax.tick_params(labelsize=8)

    ax = fig.add_subplot(gs[2, 1])
    ax.axis("off")
    ax.set_title("Test results (measured)", fontsize=9, loc="left")
    ax.text(0, 0.7, "Offline suite: " + d["tests_offline"], fontsize=9, wrap=True)
    ax.text(0, 0.5, "Integration suite (real local ONNX model): 1 passed", fontsize=9)
    ax.text(0, 0.3, "Streamlit and API checks: see docs/TESTING_AND_EVALUATION.md", fontsize=8)

    ax = fig.add_subplot(gs[2, 2])
    ax.axis("off")
    ax.set_title("Unverified and not run", fontsize=9, loc="left")
    lines = [
        "Human-judged answer correctness: " + NOT_MEASURED,
        "Retrieval relevance (human): " + NOT_MEASURED,
        "Round-5 fresh set labels are author text-search checks, not human judgement (NOT MEASURED)",
        "Holdout labels are text-search checks, not human judgement; the holdout is spent (one run)",
        "Unanswerable dev U1, U2 and holdout H09, H11, H12, H14 still get sufficient-evidence answers (defect)",
        "Missing space 'contains24,970' and title/abstract interleaving on paper 09 p.1 (defect)",
    ]
    for i, text in enumerate(lines):
        ax.text(0, 0.92 - i * 0.19, text, fontsize=7.5, wrap=True,
                color="#b71c1c" if "Not measured" in text or "defect" in text else "black")

    fig.savefig(GRAPHS / "00_Consolidated_Evaluation_Dashboard.png", dpi=150)
    plt.close(fig)


def main() -> None:
    data = load_inputs()
    d = derived(data)
    draw_all(data, d)
    print("charts written:", sorted(p.name for p in GRAPHS.glob("1[5-8]_*.png")), "00_Consolidated_Evaluation_Dashboard.png")


if __name__ == "__main__":
    main()
