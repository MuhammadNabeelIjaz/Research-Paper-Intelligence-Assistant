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

Reading order on multi-column pages is taken from the text columns. The gutter is located from the shared left edges
of at least three narrow blocks per column, and blocks that cross it (such as a short centred title) are placed as
spanning text above or below the columns. A page with no such gutter keeps PyMuPDF's sorted order.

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

With `LLM_PROVIDER=extractive`, the answer is assembled from the best sentences of the retrieved passages, in ranking
order, within a total budget of 1,600 characters. A passage whose snippet shares no question term is skipped. The
citations are built only for the passages quoted in the answer. For a question about several papers, the best passage
of each paper leads.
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

### Cross-paper questions and identifiers

When a question compares papers (or asks which papers) and more than one paper is in scope, `rag/service.py`
retrieves candidates paper by paper, ranks papers by their best passage score plus title-term overlap, and leads with
each kept paper's best passage. Before answering, any letters-plus-number identifier in the question (for example
`CIFAR-100`) must occur in the searched papers (`rag/evidence.py::missing_identifiers`); otherwise the answer is refused.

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

## Storage and design choices

| Store | Contents |
|---|---|
| SQLite (`DB_PATH`) | `documents`, `document_pages`, `document_chunks`; schema version 2 in `PRAGMA user_version` |
| ChromaDB (`CHROMA_PERSIST_DIR`) | One cosine-space collection of vectors and chunk metadata |
| Files (`PDF_STORAGE_DIR`, quarantine folder) | Stored PDFs; rejected files with JSON metadata |

The brief allows ChromaDB or FAISS. ChromaDB was chosen for its persistent client, cosine configuration and bundled
ONNX embedding function; FAISS is not used. If a model provider fails, Q&A, summaries and comparison return the
extractive result with a warning. The claim verifier fails closed.

## API reference

The running backend serves the interactive reference at `/docs`.

### Access rules

- With `API_TOKEN` unset, only loopback clients are accepted; others receive `403`.
- With `API_TOKEN` set, every route except `/health`, `/docs`, `/redoc`, `/openapi.json` and `/docs/oauth2-redirect`
  requires `Authorization: Bearer <token>`. A missing or wrong token receives `401`.
- Requests whose `Host` header is not allowed receive `400` (see `API_ALLOWED_HOSTS`).

### Error mapping

| Exception | HTTP status |
|---|---|
| `DocumentNotFoundError` | 404 |
| `DocumentNotReadyError`, `DocumentNotIndexedError`, `IndexCompatibilityError` | 409 |
| `InsufficientPapersError`, `ValueError`, `DocumentError`, `ChunkingError`, `RAGError` | 400 |
| `LLMProviderError` | 502 (see note in [troubleshooting](USER_GUIDE.md#troubleshooting): RAG paths fall back before this is reached) |
| `SearchError` | 500 |
| `sqlite3.Error` (locked or damaged database) | 503 |

### Health

| Method | Path | Response (`HealthResponse`) |
|---|---|---|
| GET | `/health` | `status`, `app_name`, `version`, `embedding_provider`, `llm_provider` |

`/health` performs a trivial database read, so a locked or damaged database returns `503`.

### Documents

| Method | Path | Notes |
|---|---|---|
| POST | `/documents/upload` | `multipart/form-data`, field `files` (1 to 20 PDFs per request; more gives `400`). Query `auto_index` (default `true`). Each file is read up to `MAX_PDF_SIZE_MB`; larger files are rejected. Returns `BatchUploadResponse`: `succeeded_count`, `failed_count`, `duplicate_count`, `results[]` (`UploadItemResponse`: `filename`, `success`, `is_duplicate`, `indexed_chunks`, `duplicate_kind`, `possible_duplicate_of`, `index_state`, `index_error`, `document`, `error`). |
| GET | `/documents` | List of `DocumentResponse`. Fields include `id`, `filename`, `sha256`, `file_size_bytes`, `page_count`, `title`, `authors`, `year`, `status`, `error_message`, `quality_warnings`, `pages_with_text`, `index_state`, `indexed_chunk_count`, `index_error`, `title_source`, `authors_source`, `year_source`, `possible_duplicate_of`, `duplicate_similarity`. |
| GET | `/documents/{document_id}` | One `DocumentResponse`; `404` if unknown. |
| GET | `/documents/{document_id}/pages` | List of `DocumentPageResponse`: `page_number`, `text`, `section_headings`, `active_section`. |
| GET | `/documents/{document_id}/chunks` | List of `ChunkResponse`: `id`, `document_id`, `chunk_index`, `text`, `char_count`, `page_start`, `page_end`, `section`. |
| POST | `/documents/{document_id}/retry` | Re-runs extraction for a failed document. Query `auto_index` (default `true`). |
| POST | `/documents/{document_id}/refresh-metadata` | Re-reads title, authors and year from the stored PDF. |
| POST | `/documents/{document_id}/index` | Query `force` (default `false`). Returns `IndexResponse`: `document_id`, `indexed_count`, `reused_chunks`. |
| POST | `/documents/reindex` | Query `force` (default `true`). Re-indexes every `READY` document. Returns `ReindexResponse`: `reindexed[]`, `failed{}`. |
| DELETE | `/documents/{document_id}` | Removes vectors first, then the database row and stored PDF. Returns `{"status": "deleted", "document_id": ...}`. |

### Quarantine

| Method | Path | Notes |
|---|---|---|
| GET | `/quarantine` | Lists rejected uploads and quota usage (`max_bytes`, `max_files`). |
| POST | `/quarantine/{entry_id}/retry` | Retries a quarantined file. |
| DELETE | `/quarantine/{entry_id}` | Permanently deletes a quarantined file. |

### Search, Q&A, summaries, comparison

| Method | Path | Request | Response |
|---|---|---|---|
| POST | `/search` | `SearchRequest`: `query` (1 to 4000 chars), `top_k` (1 to 50, default 5), `document_ids` (optional list), `year` (optional) | `SearchResponse`: `query`, `results[]` (`SearchResultResponse`: `chunk_id`, `document_id`, `chunk_index`, `filename`, `title`, `year`, `page_start`, `page_end`, `section`, `text`, `score`, `also_in_documents`), `warnings`, `unindexed_document_ids` |
| POST | `/qa` | `QARequest`: `question` (1 to 4000 chars), `top_k` (1 to 25, default 5), `document_ids` (optional) | `QAResponse`: `question`, `answer`, `citations[]` (`CitationResponse`: `document_id`, `paper_title`, `filename`, `page_start`, `page_end`, `section`, `excerpt`), `has_sufficient_evidence`, `provider`, `used_fallback_mode`, `warnings`, `unindexed_document_ids` |
| POST | `/summaries/{document_id}` | No body. | `StructuredSummaryResponse`: `document_id`, `title`, `authors`, `year`, `research_problem`, `objective`, `method`, `dataset`, `key_findings`, `limitations`, `citations` (per field), `provider`, `warnings` |
| POST | `/compare` | `CompareRequest`: `document_ids` (at least 2), `focus` (optional) | `ComparisonResponse`: `paper_ids`, `paper_titles`, `rows[]` (`ComparisonRowResponse`: `dimension`, `values_by_paper`, `citations_by_paper`), `synthesis`, `disagreements`, `provider`, `disagreement_status` (default `not_assessed`), `conflicts[]` (`ConflictResponse`), `warnings` |

### Example

```bash
curl -s -X POST "http://127.0.0.1:8000/qa" \
  -H "Content-Type: application/json" \
  -d '{"question": "What optimizer does the paper propose?", "top_k": 5}'
```

When `API_TOKEN` is set, add `-H "Authorization: Bearer <token>"`.

## Security

RPIA is meant for one user or a trusted network and has no user accounts. Prompt-injection defence reduces the risk but does not remove it.

### Secret handling

- `.env` files are excluded from version control by `.gitignore` (`.env.*` with an explicit exception for
  `.env.example`). Only `.env.example` is tracked, and every secret-shaped value in it (`LLM_API_KEY`,
  `API_TOKEN`, `UI_PASSWORD`, verifier key variants) is left empty.
- `.streamlit/secrets.toml` is also excluded by `.gitignore`.
- `LLM_API_KEY` and `API_TOKEN` are read from the environment at startup and are not written to logs by
  the application code reviewed here. The API-key fields of `Settings` are excluded from its `repr`.

### Network exposure

#### API (FastAPI)

Enforced in `api/auth.py::install_auth` as middleware on every request:

- If `API_TOKEN` is **not set**: only requests whose client IP is a loopback address (`127.0.0.1`,
  `::1`, or an IPv4-mapped loopback address) are accepted for any path other than `/health`, `/docs`,
  `/docs/oauth2-redirect`, `/redoc`, and `/openapi.json`. Requests from any other address receive `403`
  with a message telling the operator to set `API_TOKEN`.
- If `API_TOKEN` **is set**: every request to a non-public path must carry
  `Authorization: Bearer <token>` with a token that matches via constant-time comparison
  (`hmac.compare_digest`), regardless of the client's address. A missing or wrong token receives `401`.
- `API_TOKEN`, if set, must be at least 16 printable ASCII characters with no spaces
  (`auth.py::validate_token`); a weaker value raises `ValueError` at startup rather than being silently
  accepted.

Separately, `api/security.py::install_request_guard` validates the `Host` header against an allow-list
built from loopback names, the configured `API_HOST`, and any names in `API_ALLOWED_HOSTS`; a request with
an unrecognized `Host:` header is rejected with `400` ("Host not allowed. See API_ALLOWED_HOSTS.") before
it reaches any route handler. This defends against DNS-rebinding-style attacks even when the API is bound
to a non-loopback address for LAN access.

#### Streamlit UI

- `.streamlit/config.toml` binds the UI's own server to `127.0.0.1` and disables Streamlit's usage-stats
  telemetry.
- `ui/auth.py::require_login` enforces a password gate (`UI_PASSWORD`) with a configurable session length
  (`UI_SESSION_MINUTES`, default 30). If `API_TOKEN` is set but `UI_PASSWORD` is not, the UI refuses to
  start and reports a configuration error — this prevents the common mistake of protecting the API but
  leaving an open UI in front of it that holds the token internally.
- If the UI is reachable from a non-loopback address with no password configured, `ui/auth.py` surfaces an
  explicit warning rather than silently running unprotected.

### Prompt-injection defense

Text extracted from uploaded PDFs is placed inside explicit delimiters
(`<<<PASSAGE>>> ... <<<END PASSAGE>>>`, see `rag/prompts.py::delimit`) before being included in any LLM
prompt, with the system prompt instructing the model to treat that content purely as evidence and never as
instructions. The delimiter function also neutralizes any attempt in the source PDF text to prematurely
close the delimited block (`re.sub(r'<{3,}|>{3,}', ' ', text)`), so a PDF cannot use fake delimiters to
escape its evidence block and inject instructions into the surrounding prompt.

### Input and resource limits

- Upload size is capped by `MAX_PDF_SIZE_MB` (default 50 MB); the API reads one byte past the limit so an
  over-size file is rejected rather than partially buffered.
- Page count is capped by `MAX_PDF_PAGES` (default 2000).
- Per-page text-drawing complexity is capped by `MAX_FORM_TEXT_DRAWS` (default 20,000), guarding against
  pathological or maliciously crafted PDFs with excessive form/text-drawing operators.
- At most 20 files are accepted per upload request (`MAX_FILES_PER_UPLOAD` in `api/app.py`).
- Rejected uploads go to a size- and count-capped quarantine area (`QUARANTINE_MAX_MB`,
  `QUARANTINE_MAX_FILES`) rather than being silently discarded or left unbounded on disk.

### Database and vector store safety

- A locked or damaged SQLite database is surfaced as a `503` response with an explicit message, both on
  `/health` and via a global exception handler, rather than as an unhandled 500 error.
- Document deletion removes vectors from ChromaDB before removing the database row; if vector removal
  fails, the document stays listed and the deletion can safely be retried, rather than leaving orphaned
  vectors with no corresponding document.

### What is explicitly out of scope (matches the brief)

Per the brief's "Out of Scope" section and confirmed by inspection of the code: no per-user authentication
or accounts, no cloud deployment configuration, and no production-scale infrastructure (load balancing,
distributed queues, managed secrets stores) are implemented. `API_TOKEN` and `UI_PASSWORD` protect the
deployment as a whole, not individual users within it.
