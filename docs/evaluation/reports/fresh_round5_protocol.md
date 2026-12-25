# Round-5 fresh evaluation (frozen cases, run once)

- `cases_frozen.csv`: 20 cases, committed before the run (`96a7c78`; quoting correction `f36f616`, no content change).
- `results_automated_round5.csv`: per-case retrieval, answer, citation and keyword results from one run (local ONNX
  embeddings, extractive answers, gate unchanged).
- `summary_automated_round5.json`: counts from that run.
- `failure_analysis_round5.csv`: failure category and evidence for each case.

## What is measured and what is not

| Measure | Result | Status |
|---|---|---|
| Answerable single-paper cases with automated pass (sufficient, gold paper cited, keyword present) | 7 of 11 | automated; keyword presence is a weak proxy |
| Multi-paper cases with all gold papers cited | 0 of 2 | automated paper-level check |
| Unanswerable cases refused | 4 of 7 | automated refusal flag |
| Gold paper in top-5 search results (answerable, multi) | see CSV column `gold_retrieved_top5` | automated |
| Citation verbatim check (exact on cited page) | 58 of 59 citations | automated text check, not support |
| Answer correctness, citation support, faithfulness | NOT MEASURED — human-verified ground truth required | not measured |

Keyword presence ignores commas and spaces. It does not show that an answer is correct. Every human-verdict field says
NOT MEASURED. These cases were written and labelled by the author using text search of the extracted papers; they have
not been reviewed by a second person.

This set is not a holdout for the existing gate: it was written after the earlier holdout had been seen, and no gate change
was made against it. Any future gate change must be measured on a new set.
