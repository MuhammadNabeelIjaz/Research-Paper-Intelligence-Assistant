# Architecture

This document describes RPIA's actual implementation, verified against the source in `src/research_assistant/`.

## Process model

RPIA runs as two independent local processes:

1. **FastAPI backend** — a single-process ASGI application (`research_assistant.api.app:get_default_app`)
   served by Uvicorn. It owns all state: the SQLite database, the PDF storage directory, and the ChromaDB
   persistent vector store.
2. **Streamlit frontend** — a stateless presentation layer (`research_assistant.ui.app`) that calls the
   backend exclusively over HTTP, using `httpx`. It holds no documents, embeddings, or business logic.

There is no message queue, background worker, or distributed component. PDF processing and indexing run
synchronously inside the HTTP request that triggers them, offloaded to a thread pool
(`fastapi.concurrency.run_in_threadpool`) so the async event loop is not blocked. A module-level
`threading.Lock` around uploads (`upload_lock` in `api/app.py`) serializes PDF processing, because PyMuPDF
is not thread-safe; a separate `threading.RLock` (`SearchService.write_lock`) prevents indexing and
deletion from interleaving on the vector store.

## Data flow

### Ingestion

```
Upload (bytes) → DocumentService.upload_pdfs()
  → duplicate check (content hash, near-duplicate title) [documents/fingerprint.py]
  → PDF text extraction (PyMuPDF) [documents/processor.py]
  → front-matter metadata parsing (title, authors, year, provenance) [documents/metadata.py]
  → persisted to SQLite [documents/repository.py] and to PDF_STORAGE_DIR
  → (if auto_index) ChunkingService.chunk_document() [chunking/chunker.py]
  → EmbeddingProvider.embed_documents() [search/embeddings.py]
  → ChromaVectorStore.upsert_chunks() [search/vector_store.py]
```

Chunking is page- and section-aware: a page's text is first split at detected section headings, then
decomposed into overlapping spans close to `CHUNK_SIZE` characters with `CHUNK_OVERLAP` characters of
overlap between adjacent chunks, snapping overlap boundaries to natural text breaks. Each resulting
`DocumentChunk` carries `page_start`, `page_end`, and `section`.

A **re-indexing failure never destroys existing search results**: if re-chunking or re-embedding fails
partway through, the previous chunks and vectors are restored and the document's `index_state` reflects
the failure (`index_failed`) rather than leaving the paper silently unsearchable with no explanation.

### Semantic search

```
Query (text) → SearchService.search_with_diagnostics()
  → scope resolution (which documents are READY and indexed) [search/service.py::resolve_scope]
  → EmbeddingProvider.embed_query()
  → ChromaVectorStore.query() (cosine similarity; exact rank up to 10,000 candidates, else HNSW)
  → (if using the keyless hash embedding provider) lexical shared-word filtering
  → duplicate-passage collapsing (same text appearing in more than one paper)
  → top_k results with page/section/paper provenance
```

`resolve_scope` distinguishes three outcomes for a requested document: unknown ID (404), known but not yet
processed (`409`, `DocumentNotReadyError`), or processed but not indexed (`409`,
`DocumentNotIndexedError`). Searching the whole library (no explicit scope) instead silently skips
unindexed papers and returns a warning naming them, rather than failing the whole request.

### Grounded question answering (RAG)

```
Question (text) → RAGService.answer_question()
  → SearchService retrieval (as above) restricted to the requested scope
  → evidence selection: similarity + rare-question-term overlap ranking [rag/service.py]
  → passages wrapped in untrusted-content delimiters [rag/prompts.py::delimit]
  → LLMProvider.generate(QA_SYSTEM_PROMPT, evidence + question)
      — or, with LLM_PROVIDER=extractive, a deterministic extractive synthesis that assembles
        the answer directly from retrieved passages instead of calling an external model
  → citation construction (paper, page, optional excerpt)
  → (if GROUNDING_VERIFIER=llm) LLMClaimVerifier re-checks claims against the evidence
  → QAResponse (answer, citations, has_sufficient_evidence, warnings)
```

### Structured summaries and comparison

Both reuse the same retrieval and prompting machinery as Q&A:

- **Summary** (`RAGService.summarize_paper`) retrieves evidence for six fixed fields (research problem,
  objective, method, dataset, key findings, limitations) for a single paper and asks the model to return
  JSON with those exact keys, using `"Not found in paper"` for unsupported fields. Every populated field
  carries its own citation list.
- **Comparison** (`RAGService.compare_papers`) requires at least two `READY` papers, retrieves evidence
  per paper across six fixed dimensions (Objectives, Methods, Datasets, Evaluation Metrics, Key Findings,
  Limitations), and asks the model to return a row-per-dimension table plus a `conflicts` list. Each
  conflict entry must quote verbatim, at-least-12-character excerpts from each paper's passages; entries
  whose quotes cannot be found in the retrieved evidence are discarded before being returned, which keeps
  the "never fabricate quotations" rule enforceable in code rather than relying on the model alone.

## Dependency injection

`api/container.py::build_container()` is the single composition root. It reads `Settings`
(`core/config.py`), then constructs, in order: the SQLite `DatabaseManager`, `DocumentRepository` and
`DocumentService` (with a `Quarantine` for rejected uploads), `ChunkRepository` and `ChunkingService`, the
configured `EmbeddingProvider` and a `ChromaVectorStore`, the `SearchService`, the configured
`LLMProvider` (and an optional second `LLMProvider` acting as a grounding verifier), and finally the
`RAGService`. The resulting `AppContainer` is attached to `app.state.container` and read by every route
handler — there is no global mutable state outside this container.

Both `create_embedding_provider()` and `create_llm_provider()` are plain factory functions keyed by a
string from configuration, so swapping providers is a configuration change, not a code change.

## Error handling

FastAPI exception handlers in `api/app.py` translate internal exceptions to HTTP status codes
consistently: `DocumentNotFoundError` → 404, `DocumentNotReadyError`/`DocumentNotIndexedError`/
`IndexCompatibilityError` → 409, `InsufficientPapersError`/`ValueError`/`DocumentError`/`ChunkingError` →
400, `LLMProviderError` → 502, `SearchError` → 500, `RAGError` → 400, and a locked/damaged SQLite database
→ 503. `GET /health` deliberately performs a trivial database read so that a locked or corrupted database
is visible as an unhealthy service rather than appearing to work until the first real request.

## Why ChromaDB rather than FAISS

The brief allows either. ChromaDB was used because it provides a persistent client, collection-level
cosine-similarity configuration, and a ready-made local ONNX embedding function out of the box, which
removes the need for a separate embedding library for the zero-configuration default path. This is a
single-backend implementation choice, not a partial implementation of the requirement.
