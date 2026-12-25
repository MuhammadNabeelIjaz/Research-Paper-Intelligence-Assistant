# Submission readiness (round 6)

> Historical. Superseded by [`FINAL_PROJECT_AUDIT.md`](../FINAL_PROJECT_AUDIT.md) (25 December 2026).

**Verdict: READY WITH DOCUMENTED LIMITATIONS.** The application runs end to end, tests pass, and the two core failures
recorded in round 5 (cross-paper retrieval, refusal of unanswerable questions) improved on a new frozen set. Answer
correctness, citation support, summary accuracy and comparison accuracy have **never been human-verified**, so no
overall accuracy figure is claimed.

All of this work is now in local `main`, the only branch. Nothing has been pushed to GitHub.
The assignment brief is not available in the workspace, so scope follows the "Coverage of the project brief"
section of [`PROJECT_HISTORY.md`](PROJECT_HISTORY.md). Check the real brief before submitting.

## Measured results

| Feature | Tests | Correct | Incorrect | % | Method | Data / type |
|---|---|---|---|---|---|---|
| PDF text extraction | 217 pages | 217 yield text | 0 | 100 | non-empty text per page (not reading-order correctness) | ten papers |
| Retrieval Hit@5 (local) | 22 queries | 22 | 0 | 100 | gold paper in top 5 | Round 6 frozen set |
| Cross-paper | 6 | 6 (Round 5 code: 2) | 0 | 100 | all gold papers cited | Round 6 frozen set |
| RAG answers, single-paper | 16 | 12 (Round 5 code: 12) | 4 | 75 | keyword present and gold paper cited; **answer correctness NOT MEASURED** | Round 6 frozen set |
| Unanswerable refusal | 10 | 8 (Round 5 code: 6) | 2 | 80 | refusal flag | Round 6 frozen set |
| Citation excerpts, QA | 91 | 90 | 1 | 98.9 | verbatim on cited page; **factual support NOT MEASURED** | Round 6 frozen set |
| Citation excerpts, summary and comparison | 91 | 91 | 0 | 100 | verbatim on cited page | ten papers |
| Summary fields filled | 60 | 57 | 3 | 95 | structure only; **factual accuracy NOT MEASURED** | ten papers |
| Comparison cells filled | 36 | 34 | 2 | 94.4 | structure only; **comparison accuracy NOT MEASURED** | 3 comparisons |
| API | 10 uploads plus live /health, /search, /qa, summary and compare calls | all succeeded | 0 | n/a | smoke run and offline suite | development |
| Streamlit | 8 screenshot workflows | 8 rendered | 0 logged errors | n/a | Playwright capture | development |

## Known limitations

- The Round 6 set (`evaluation/datasets/cases_frozen_round6.csv`) was written from the papers' text by the same
  developer that wrote the fixes, after the fix commit (`4af0bfe`) and before its first run (`c35409c`). It is frozen
  and was not tuned against, but it is **not blind and not human-verified**, and it is small (32 cases). Its cross-paper
  questions mostly name papers by title words, which suits the title-match ranking.
- Still failing (local model): N02, N06, N07, N12 (the answer lacks the expected value, although the gold paper is
  cited); N24, N26 (unanswerable but answered); N08 has one excerpt that is not verbatim.
- Hash embeddings: overall 22/32 to 24/32, but N13 (answerable) and N29 (cross-paper) pass on Round 5 code and fail on Round 6.
- A single absent ordinary word still does not cause refusal (strict xfail in `tests/test_absent_term_gate.py`).
- Extraction: side-by-side tables can merge (RAG p.8, SWE-bench p.5; strict xfail) and a figure caption can
  interleave (SWE-bench p.7). 27 pages remain flagged by the reading-order heuristic.
- Extractive mode returns passages from the papers, not written answers. No other LLM provider was evaluated.
