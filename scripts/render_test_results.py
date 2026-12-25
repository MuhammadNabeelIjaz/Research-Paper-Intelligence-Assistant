"""Render docs/evidence/screenshots/07_Test_Results.png from the measured test output.

Reads docs/evaluation/results/round6/test_results_round6.txt and draws its lines as an image.
Nothing is invented: the image shows exactly the text captured from pytest.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "docs" / "evaluation" / "results" / "round6" / "test_results_round6.txt"
OUT = ROOT / "docs" / "evidence" / "screenshots" / "07_Test_Results.png"


def main() -> None:
    lines = [l for l in SRC.read_text(encoding="utf-8").splitlines() if l.strip()]
    height = max(2.0, 0.34 * len(lines) + 0.6)
    fig = plt.figure(figsize=(11, height), dpi=200)
    fig.patch.set_facecolor("white")
    for i, line in enumerate(lines):
        y = 1 - (i + 1) / (len(lines) + 1)
        weight = "bold" if line.startswith("#") else "normal"
        fig.text(0.03, y, line, family="monospace", fontsize=9.5, weight=weight, va="center")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT, facecolor="white")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
