# RPIA final report
## Architecture
Streamlit web page -> FastAPI -> PDF extraction (PyMuPDF) -> chunks -> embeddings in ChromaDB, records in SQLite.
Q&A retrieves passages, checks the evidence, then answers with page citations. See [ARCHITECTURE.md](../ARCHITECTURE.md).
## Provider choices
Embeddings: local all-MiniLM-L6-v2 (free, runs offline once downloaded). LLM: extractive fallback (no key).
Gemini, Groq, OpenRouter and Hugging Face are supported by configuration but were not tested.
## Chunking
Section-aware, 1000 characters with 150 overlap (defaults). Each chunk keeps its paper, pages and heading.
## Test set and results
15 questions from docs/RPIA_REAL_RESEARCH_PAPERS/DATASET_README.md on 10 papers.
- Retrieval: right paper first 11/13; precision@5 0.25; relevant passage in top 5 for 7/13.
- Answers fully correct: 0/13. Unanswerable refused: 4/4 runs.
- Citations (sample of 22): 13 correct, 9 garbled, 0 wrong page.
- Cross-paper check: the Q11 answer cites only paper 07, not paper 06. This requirement is not met for that question.
- For Q2, Q5, Q6 and Q7 the key value was in the retrieved passages but missing or incomplete in the answer.
- Summaries 55/120, comparisons 22/48. Tests 372/372.
## Limitations
Mixed two-column text; answers quote passages and often miss the value; some answerable questions are refused;
no real LLM tested; no OCR. See [LIMITATIONS.md](../LIMITATIONS.md). Scores are one reviewer's judgement.
## Future work (RPIA – Accuracy Improvement)
Fix column order, improve passage selection and the refusal check, test with an LLM, repeat the same questions.

> **Note.** "Tests 372/372" is the result recorded during evaluation. A later run of the same code gave 371 passed,
> 1 failed (model download blocked). A later run on 23 December 2026, after the real-model test was separated, gave 374 passed with 1 deselected, and that test passed on its own. See the [roadmap](../RPIA_IMPROVEMENT_ROADMAP.md) for current future work.
