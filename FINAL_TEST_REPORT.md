# Final test report (25 December 2026)

These are **software test** results. They say the code behaves as the tests expect, not that answers are accurate (see `FINAL_ACCURACY_REPORT.md`).

Environment: Linux, Python 3.12.3, clean virtual environment, `pip install -e ".[dev]"`, `pip check` clean. **Not tested on Windows.**

| Run | Passed | Failed | Expected failures | Notes |
|---|---|---|---|---|
| Before changes | 426 | 0 | 2 | 1 integration test deselected |
| After changes, `pytest` | 439 | 0 | 2 | 13 new tests; 1 integration test deselected |
| `pytest -m integration` | 1 | 0 | 0 | used the quantized stand-in model, not the official weights |

Expected failures (known limits): one refusal case and one side-by-side table layout.

| Area | How it was tested |
|---|---|
| PDF upload, extraction, duplicates, damaged files | unit tests, live-server workflow, synthetic evaluation |
| Search, scoped search, RAG, citations, summaries, comparison | unit tests, live-server evaluation |
| API errors, restart persistence, delete | `tests/test_end_to_end_workflow.py` |
| LLM failure fallback | live server pointed at a dead endpoint |
| UI: search, ask, summarise, compare | Streamlit `AppTest` against a live server |
| UI: **file upload widget, delete buttons in a browser, visual layout** | **not tested in a browser in this audit** |
| Real LLM providers, Gemini embeddings | mocked only |
| Large or concurrent load, full memory profile | not tested |
