"""Paper-level retrieval metrics computed from recorded retrieval results.

Input: a CSV with one row per (question, mode) holding the gold paper IDs and the ranked paper IDs
returned by the system (``top5_papers``, one entry per returned passage, so a paper can repeat).
Output: JSON with per-mode metrics and the list of questions, so every number can be traced.

Definitions (binary relevance, paper level, duplicates removed keeping the first rank):
- Hit@K: 1 if any gold paper is in the top K unique papers, else 0.
- Recall@K: share of the question's gold papers found in the top K unique papers.
- MRR: reciprocal rank of the first gold paper (0 if none in the top 5).
- nDCG@5: DCG over the top 5 unique papers divided by the ideal DCG for min(|gold|, 5) relevant papers.
Questions with no gold paper are excluded and reported as such.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path


def parse_ids(field: str) -> list[str]:
    return [t for t in field.replace(",", " ").split() if t and t.lower() != "none"]


def unique_in_order(ids: list[str]) -> list[str]:
    seen: dict[str, None] = {}
    for i in ids:
        seen.setdefault(i, None)
    return list(seen)


def hit_at(ranked: list[str], gold: set[str], k: int) -> float:
    return 1.0 if any(p in gold for p in ranked[:k]) else 0.0


def recall_at(ranked: list[str], gold: set[str], k: int) -> float:
    return len(gold & set(ranked[:k])) / len(gold)


def reciprocal_rank(ranked: list[str], gold: set[str], limit: int = 5) -> float:
    for rank, paper in enumerate(ranked[:limit], start=1):
        if paper in gold:
            return 1.0 / rank
    return 0.0


def ndcg_at(ranked: list[str], gold: set[str], k: int = 5) -> float:
    dcg = sum(1.0 / math.log2(i + 1) for i, p in enumerate(ranked[:k], start=1) if p in gold)
    ideal = sum(1.0 / math.log2(i + 1) for i in range(1, min(len(gold), k) + 1))
    return dcg / ideal if ideal else 0.0


def evaluate(csv_path: Path) -> dict:
    rows = list(csv.DictReader(csv_path.open(newline="", encoding="utf-8")))
    modes: dict[str, list[dict]] = {}
    excluded: list[str] = []
    for row in rows:
        gold = set(parse_ids(row["gold_papers"]))
        ranked = unique_in_order(parse_ids(row["top5_papers"]))
        key = f'{row["mode"]}'
        if not gold:
            excluded.append(f'Q{row["question"]} ({key})')
            continue
        per_q = {
            "question": int(row["question"]),
            "gold": sorted(gold),
            "ranked_unique": ranked,
            "hit@1": hit_at(ranked, gold, 1), "hit@3": hit_at(ranked, gold, 3), "hit@5": hit_at(ranked, gold, 5),
            "recall@1": recall_at(ranked, gold, 1), "recall@3": recall_at(ranked, gold, 3), "recall@5": recall_at(ranked, gold, 5),
            "rr": reciprocal_rank(ranked, gold), "ndcg@5": ndcg_at(ranked, gold, 5),
            "csv_first_gold_rank": row["first_gold_rank"], "csv_all_gold_in_top5": row["all_gold_papers_in_top5"],
        }
        modes.setdefault(key, []).append(per_q)

    summary = {}
    for mode, items in modes.items():
        n = len(items)
        mean = lambda name: round(sum(q[name] for q in items) / n, 4)
        summary[mode] = {
            "questions": n,
            "hit@1": mean("hit@1"), "hit@3": mean("hit@3"), "hit@5": mean("hit@5"),
            "recall@1": mean("recall@1"), "recall@3": mean("recall@3"), "recall@5": mean("recall@5"),
            "mrr": mean("rr"), "ndcg@5": mean("ndcg@5"),
            "all_gold_in_top5_count": sum(q["recall@5"] == 1.0 for q in items),
            "first_gold_rank1_count": sum(q["rr"] == 1.0 for q in items),
        }
    return {
        "source": str(csv_path),
        "method": "paper-level, binary relevance; see scripts/evaluate_retrieval.py docstring",
        "excluded_questions_without_gold": excluded,
        "summary": summary,
        "per_question": modes,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv_path", type=Path)
    parser.add_argument("--out", type=Path, help="write JSON here (default: stdout)")
    args = parser.parse_args()
    result = evaluate(args.csv_path)
    text = json.dumps(result, indent=2)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)


if __name__ == "__main__":
    main()
