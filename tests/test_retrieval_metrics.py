"""Hand-checked tests for the paper-level retrieval metrics in scripts/evaluate_retrieval.py."""

import importlib.util
import math
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "evaluate_retrieval", Path(__file__).resolve().parents[1] / "scripts" / "evaluate_retrieval.py"
)
ev = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(ev)


def test_duplicates_are_removed_keeping_first_rank():
    assert ev.unique_in_order(["3", "3", "9", "4", "9"]) == ["3", "9", "4"]


def test_hit_and_recall_at_k():
    ranked = ["4", "9", "10", "6", "9"]
    assert ev.hit_at(ranked, {"2", "9"}, 1) == 0.0
    assert ev.hit_at(ranked, {"2", "9"}, 3) == 1.0
    assert ev.recall_at(ranked, {"2", "9"}, 3) == 0.5
    assert ev.recall_at(ranked, {"4", "9"}, 5) == 1.0


def test_reciprocal_rank_uses_first_gold_paper_and_zero_when_absent():
    assert ev.reciprocal_rank(["3", "7", "9"], {"9"}) == pytest.approx(1 / 3)
    assert ev.reciprocal_rank(["3", "7", "9", "1", "2"], {"8"}) == 0.0


def test_ndcg_matches_hand_calculation():
    # Gold {6, 7}; ranking 7, 9, 6: DCG = 1/log2(2) + 1/log2(4); IDCG = 1/log2(2) + 1/log2(3)
    expected = (1 / math.log2(2) + 1 / math.log2(4)) / (1 / math.log2(2) + 1 / math.log2(3))
    assert ev.ndcg_at(["7", "9", "6"], {"6", "7"}, 5) == pytest.approx(expected)
    assert ev.ndcg_at(["1", "2"], {"6"}, 5) == 0.0


def test_evaluate_reports_library_numbers_matching_the_recorded_csv(tmp_path):
    csv_path = tmp_path / "r.csv"
    csv_path.write_text(
        "question,mode,gold_papers,top5_papers,first_gold_rank,all_gold_papers_in_top5\n"
        "1,library,1,1 1 1 1 3,1,True\n"
        "12,library,4,6 6 6 7 7,none,False\n"
        "13,library,2 9,4 9 10 6 9,2,False\n"
        "14,library,,,none,False\n",
        encoding="utf-8",
    )
    result = ev.evaluate(csv_path)
    summary = result["summary"]["library"]
    assert summary["questions"] == 3  # Q14 has no gold papers and is excluded
    assert result["excluded_questions_without_gold"] == ["Q14 (library)"]
    assert summary["hit@5"] == pytest.approx(2 / 3, abs=1e-4)  # Q1 hit, Q12 miss, Q13 hit (paper 9 at rank 2)
    assert summary["mrr"] == pytest.approx((1.0 + 0.0 + 0.5) / 3, abs=1e-4)
    assert summary["first_gold_rank1_count"] == 1
