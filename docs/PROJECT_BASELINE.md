# Project baseline

The starting point is the uploaded project ZIP, imported unchanged as commit `39309a3` (the tip of `main`).
No original Git history came with it.

| Item at baseline | Count |
|---|---|
| Files | 123 |
| Python files under `src/` | 50 |
| Test modules | 31 |
| Markdown documents | README and four files in `docs/` |

It already provided PDF upload, extraction, chunking, ChromaDB search, cited question answering, structured
summaries, paper comparison, a FastAPI backend and a Streamlit interface. Later changes are listed in
[`PROJECT_HISTORY.md`](PROJECT_HISTORY.md); measured behaviour is in
[`TESTING_AND_EVALUATION.md`](TESTING_AND_EVALUATION.md). Baseline accuracy on the ten research papers was not measured
at import time, so no before/after claim is made against this baseline.
