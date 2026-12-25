# Codebase analysis

Packages under `src/research_assistant/` (line counts at round 6).

| Package | Lines | Purpose |
|---|---|---|
| `api/` | 883 | FastAPI backend package. |
| `chunking/` | 727 | Document chunking package. |
| `core/` | 197 | Core configuration and logging utilities. |
| `database/` | 172 | Database package for SQLite connection and schema management. |
| `documents/` | 2309 | PDF document management package. |
| `rag/` | 2234 | RAG Q&A, structured summaries, and multi-paper comparison package. |
| `search/` | 876 | Embeddings, vector database, and semantic search package. |
| `ui/` | 479 | Streamlit UI package. |

**Strengths.** Layered packages with dependency injection ([`ARCHITECTURE.md`](ARCHITECTURE.md)); runs without a paid
key (local embeddings, extractive answers); a large offline test suite; reproducible evaluation scripts in `scripts/`.

**Weaknesses.** `documents/` and `rag/` hold most of the complexity; the answer gate is lexical, so paraphrased or
single-word absences slip through; extraction depends on layout heuristics; retrieval thresholds are tuned constants.
