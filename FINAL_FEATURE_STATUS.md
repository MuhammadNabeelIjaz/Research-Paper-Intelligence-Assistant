# Final feature status (25 December 2026)

"Works" means the workflow runs. Scores are from the synthetic corpus, MiniLM stand-in, after the phrasing fix.

| Feature | Status | Evidence and limit |
|---|---|---|
| PDF upload, library, duplicates, retry, delete | Works | tests; upload widget not browser-tested |
| Text extraction and metadata | Works on clean PDFs | 100% on synthetic; harder layouts have known faults |
| Chunking, embeddings, ChromaDB | Works | tests and live runs |
| Semantic and scoped search | Works | Hit@5 98.3% / 100% |
| Cross-paper retrieval | Works | Recall@5 100% |
| Cross-paper Q&A | **Weak** | answered 5 of 10 |
| Single-paper Q&A | **Partial** | 76.7% of replies contain the expected value |
| Citations | **Partial** | excerpts are real text (99.4%); precision 40.3% |
| Unanswerable handling | **Partial** | refuses 29 of 30, but also refuses 20% of answerable single-paper questions |
| Structured summaries | **Weak on problem and dataset** | field accuracy 70% |
| Comparison | **Weak on dataset and metrics** | field accuracy 75% |
| FastAPI | Works | live-server tests |
| Streamlit UI | Works for search, ask, summarise, compare | not visually re-checked |
| Gemini, Groq, OpenRouter, Hugging Face | **Unverified** | defaults updated; never called with a real key |
| Extractive fallback | Works | tested with a dead LLM endpoint |
| Classification | Not applicable | no such feature |
