# Submission readiness (round 5)

**Recommendation: NOT READY TO SUBMIT.** The application runs end to end and the automated tests pass. Two core behaviours fail on the evidence: the answer gate does not refuse several unanswerable questions, and multi-paper retrieval missed a gold paper in both fresh multi-paper cases. Answer correctness, summary accuracy and comparison accuracy have never been measured against human-verified ground truth, so no quality claim can be made about them.

Commit under review: branch `fix/rpia-continuous-quality-improvement`, commit `d067f35` plus the round-5 reorganisation (see `docs/evaluation/MOVE_LOG.csv`). `main` is unchanged at `39309a3`. Nothing has been merged or pushed.

## Status by item

Status key: **PASS** (measured and meets the stated check), **PARTIAL** (measured, with a known defect or gap), **FAIL** (measured and does not meet the check), **NOT VERIFIED** (no measurement exists).

| # | Item | Status | Evidence and limit |
|---|---|---|---|
| 1 | Assignment brief | NOT VERIFIED | The assignment PDF is not in the attachments or the workspace. Scope is taken from the "Coverage of the project brief" section of `docs/PROJECT_HISTORY.md`. |
| 2 | Research corpus: 10 original PDFs | PASS | `docs/evaluation/datasets/corpus_inventory.csv`: 10 files, 217 pages, every page yields text. The scratchpad copies match the original ZIP byte-for-byte (SHA-256, 10/10). |
| 3 | PDF processing: text extraction | PARTIAL | Text extracted from all 217 pages. Reading-order heuristic flags 27 pages after fixes (30 before). Manual review of the 27 (`docs/evaluation/results/extraction/flagged_pages_individual_review_round5.csv`): 9 false positives, 12 figure rows, 3 full-width tables, 1 caption interleave, and 2 side-by-side table merges that are a real defect (xfail test `tests/test_side_by_side_table_order.py`). A missing space in paper 09 p.1 (`contains24,970`) is also a defect. |
| 4 | Semantic search, library-wide (13 dev questions, paper-level) | PARTIAL | Local ONNX model: Hit@5 0.923, MRR 0.885, Recall@5 0.846, nDCG@5 0.846 (`results/retrieval/retrieval_live_local_onnx_metrics.json`). Relevance labels are the round-1 owner labels, not new human judgements. |
| 5 | Semantic search, scoped to gold papers | PASS (dev) | Hit@5 1.000, MRR 1.000 on the same 13 questions. |
| 6 | Semantic search, cross-paper (fresh set) | FAIL | Multi-paper cases F12 and F13: gold paper missing from the top 5 in both (`results/fresh_round5/results_automated_round5.csv`). |
| 7 | RAG QA: refusal of unanswerable questions | FAIL | Dev 2/4 refused; holdout 4/8 (spent, one run); fresh 4/7. Defects: a single absent term passes the vocabulary gate, and token overlap answers from unrelated text (F15, F16, F19). |
| 8 | RAG QA: passage selection and gold-paper citation | PARTIAL | Gold paper cited: dev 10/13, holdout 6/8. Fresh single-paper keyword pass 7/11, with failures on passage selection (F02, F04, F07, F09). |
| 9 | RAG QA: citation verbatim check | PARTIAL | Round 4, 57 QA citations: 55 exact, 0 partly, 2 not verbatim (both paper 09 p.1 `contains24,970`). Negative control: 0 of 57 corrupted excerpts accepted. A verbatim match is not citation support. |
| 10 | RAG QA: answer correctness, completeness, faithfulness | NOT VERIFIED | Keyword presence is a proxy only, and it is labelled that way everywhere. No human judgements exist. |
| 11 | Structured summaries: fields | PASS | Round 4: 91 fields filled, 5 placeholders, 0 empty, of 96 checked (`results/summaries/summary_and_comparison_round4.json`). |
| 12 | Structured summaries: citations verbatim | PARTIAL | Per-row CSV (`results/summaries/summary_and_comparison_citation_checks_round4.csv`): 57 summary citations, all exact on the cited page. Round 3 had 41 exact, 3 partly, 13 not verbatim for the same 57. **Discrepancy:** the round-4 summary JSON records 89 exact and 2 not verbatim for 91 citations, while its per-row CSV records 91 exact. Both files are kept unchanged; the CSV is treated as the row-level record until the JSON is regenerated from it. |
| 13 | Structured summaries: factual accuracy and coverage | NOT VERIFIED | No human-verified ground truth. |
| 14 | Multi-paper comparison: paper selection | PASS | 18 of 18 comparison rows cover exactly the requested papers (3 comparisons, 6 rows each). |
| 15 | Multi-paper comparison: citations verbatim | PARTIAL | 34 comparison citations, all exact on the cited page (round 4). |
| 16 | Multi-paper comparison: accuracy | NOT VERIFIED | No human-verified ground truth. |
| 17 | Automated tests | PASS | Offline: 414 passed, 1 xfailed (the documented side-by-side defect). Integration (real local ONNX model): 1 passed. `docs/evaluation/results/test_results_round5.txt`. |
| 18 | Evaluation design hygiene | PARTIAL | The 16-question holdout is spent (it was run once after it was frozen, and its gate was not changed afterwards). The round-5 fresh set was frozen before its single run. Neither is an independent quality claim now that the gate has been looked at. |
| 19 | Human evaluation of any output | NOT VERIFIED | No human judgements were collected. |
| 20 | Screenshots of the running app | PASS | Six screenshots (01–06) recaptured from the running app at device scale 2 with the 10 original papers (`docs/evidence/screenshots/`). Previous set archived under `archive/screenshots/b5d270f/`. |
| 21 | Documentation and evidence organisation | PASS | Reorganised into `docs/evaluation/{datasets,results,reports}`, `docs/evidence/{screenshots,visualizations}` and `archive/`. Every move is logged in `docs/evaluation/MOVE_LOG.csv`; no file was deleted. |

## What would change the recommendation

- A gate that refuses the unanswerable dev, holdout and fresh cases without refusing answerable ones, measured on a new, unused question set (the current holdout cannot show this).
- Fixing or documenting the 2 side-by-side table merges and the missing-space extraction defect as limitations.
- Human-verified judgements for answer correctness, citation support, summary accuracy and comparison accuracy, on a set of questions written before the fix.
- The assignment brief reviewed directly rather than through the documented scope.

## Limitations stated for the reader

- Every answer in the extractive mode is a passage from the paper, not a synthesised answer.
- Keyword checks, paper-level relevance and verbatim citation checks are automatic proxies. They are not correctness measures.
- Results come from a single local machine and one embedding model (`all-MiniLM-L6-v2` via ONNX). No other provider has been evaluated.
