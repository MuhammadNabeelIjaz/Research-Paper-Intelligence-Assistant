"""Draw the retrieval comparison from the measured metric files only (no hand-entered values).

Inputs: the recorded round-1 metrics JSON and the two live-run metrics JSON files, all written by
scripts/evaluate_retrieval.py. Output: a PNG.
Usage: python scripts/make_retrieval_graph.py <out.png>
"""

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1] / "docs" / "evaluation" / "02_Retrieval_Evaluation"
SOURCES = [
    ("Round 1 (recorded)", ROOT / "retrieval_metrics_round1_recorded.json"),
    ("Live, local ONNX", ROOT / "retrieval_live_local_onnx_metrics.json"),
    ("Live, hash (keyless)", ROOT / "retrieval_live_hash_metrics.json"),
]
METRICS = ["hit@5", "mrr", "recall@5", "ndcg@5"]


def main(out_png: str) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5), sharey=True)
    width = 0.26
    for ax, mode in zip(axes, ["library", "scoped"]):
        for offset, (label, path) in enumerate(SOURCES):
            summary = json.loads(path.read_text(encoding="utf-8"))["summary"][mode]
            values = [summary[m] for m in METRICS]
            xs = [i + (offset - 1) * width for i in range(len(METRICS))]
            bars = ax.bar(xs, values, width, label=label)
            for x, v in zip(xs, values):
                ax.text(x, v + 0.01, f"{v:.2f}", ha="center", fontsize=7)
        ax.axhline(0.90, color="grey", ls="--", lw=0.8)
        ax.axhline(0.85, color="grey", ls=":", lw=0.8)
        ax.set_xticks(range(len(METRICS)), ["Hit@5", "MRR", "Recall@5", "nDCG@5"])
        ax.set_title(f"{mode.capitalize()} search (13 questions)")
        ax.set_ylim(0, 1.12)
    axes[0].set_ylabel("Score")
    axes[1].legend(loc="lower right", fontsize=8)
    fig.suptitle("Paper-level retrieval on the ten papers. Dashed 0.90 and dotted 0.85 mark the targets for Hit@5 and MRR.\n"
                 "Gold labels are the round-1 owner labels (not human-verified); development questions only.", fontsize=9)
    fig.tight_layout(rect=(0, 0, 1, 0.92))
    fig.savefig(out_png, dpi=150)
    print("wrote", out_png)


if __name__ == "__main__":
    main(sys.argv[1])
