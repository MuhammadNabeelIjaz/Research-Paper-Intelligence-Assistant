# User guide

Install and start both processes as described in the [README](../README.md#installation), then open
`http://localhost:8501`. The sidebar shows the backend connection and active providers. If a UI password is set, sign
in first.

![Main application](evidence/screenshots/01_Main_Application.png)

## Library & Upload

Select PDFs (50 MB each by default, at most 20) and press **Upload & Index**. The result reports successes, duplicates,
failures and extraction warnings. Each paper shows status, pages, authors, year and index state, and **Inspect extracted
pages** previews what was read. **Delete** asks for confirmation; **Retry** appears for failed papers. Rejected files are
listed under **Quarantine**; they are never searched or cited and stay until deleted. Scanned image-only PDFs have no
readable text because there is no OCR.

![Upload and library](evidence/screenshots/02_PDF_Upload_and_Library.png)

## Semantic Search

Enter a query, optionally filter by papers or year (0 means any), choose 1 to 20 results and press **Search**. Each hit
shows paper, page, section, score and passage.

![Semantic search](evidence/screenshots/03_Semantic_Search.png)

## RAG Q&A

Ask about the whole library or selected papers and press **Ask**. Open the citations to read the supporting excerpts. An
insufficient-evidence warning is an intended result. Check important answers against the cited page.

![Question answering](evidence/screenshots/04_RAG_QA_with_Citations.png)

Questions that compare papers cite a passage from each one; naming the papers by words from their titles helps.
A question naming something the papers never mention (such as `ResNet-200`) is refused:

![Cross-paper answer](evidence/screenshots/08_RAG_Cross_Paper.png)
![Refusal](evidence/screenshots/09_RAG_Unanswerable_Refusal.png)

## Structured Summary

Choose a paper and press **Generate Summary** to get six fields, each with citations.

![Structured summary](evidence/screenshots/05_Structured_Summary.png)

## Compare Papers

Choose at least two papers, optionally add a focus and press **Compare Papers**. You get a synthesis, disagreement
status, a six-dimension table and citations. "not assessed" means no language model judged disagreement. Export to PDF
or CSV is not implemented.

![Comparison](evidence/screenshots/06_Multi_Paper_Comparison.png)

## Configuration

Settings come from the environment or `.env`; restart the backend after changing them.

### Core application settings (`core/config.py::Settings`)

| Variable | Default | Validation |
|---|---|---|
| `APP_NAME` | `Research Paper Intelligence Assistant` | Any string |
| `APP_ENV` | `development` | Any string, lower-cased |
| `LOG_LEVEL` | `INFO` | Must be one of `DEBUG, INFO, WARNING, ERROR, CRITICAL` or startup fails |
| `DATA_DIR` | `data` | Any path |
| `DB_PATH` | `<DATA_DIR>/research_assistant.db` | Any path |
| `PDF_STORAGE_DIR` | `<DATA_DIR>/pdfs` | Any path |
| `MAX_PDF_SIZE_MB` | `50` | Must parse as a positive integer |
| `CHUNK_SIZE` | `1000` | Must parse as a positive integer |
| `CHUNK_OVERLAP` | `150` | Must be `>= 0` and strictly `< CHUNK_SIZE` |
| `CHROMA_PERSIST_DIR` | `<DATA_DIR>/chroma` | Any path |
| `EMBEDDING_PROVIDER` | `local` | One of `local, gemini, hash` |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Passed through to the provider |
| `LLM_PROVIDER` | `auto` (code default); `.env.example` ships `extractive` as the safer shipped default | One of `auto, gemini, groq, openrouter, huggingface, extractive` |
| `LLM_MODEL` | provider default (see below) | Passed through to the provider |
| `LLM_API_KEY` | _(empty)_ | Required for every provider except `extractive` |
| `LLM_BASE_URL` | provider default (Groq/OpenRouter only) | Any URL |
| `API_HOST` | `127.0.0.1` | Any host string |
| `API_PORT` | `8000` | Must be an integer in `1..65535` |
| `GROUNDING_VERIFIER` | `off` | `off` or `llm` |
| `VERIFIER_LLM_PROVIDER` / `_MODEL` / `_API_KEY` / `_BASE_URL` | _(empty)_ | When `VERIFIER_LLM_PROVIDER` is set, it must resolve to a real model provider (not `extractive`) |

An invalid value for any validated field raises `ValueError` at startup rather than silently falling back,
so misconfiguration is caught immediately instead of surfacing later as a confusing runtime error.

### `LLM_PROVIDER=auto` behavior

`auto` resolves to `gemini` if `LLM_API_KEY` is set, otherwise to `extractive`
(`rag/llm.py::create_llm_provider`). `.env.example` ships `LLM_PROVIDER=extractive` explicitly as the safe
default until a real key is configured and verified.

### Read directly by individual modules (not part of `Settings`)

These variables are read with `os.getenv()` at the point of use rather than through the central `Settings`
object. They are still fully functional and documented in `.env.example`; they are simply not part of the
immutable `Settings` dataclass.

| Variable | Default | Read in | Purpose |
|---|---|---|---|
| `API_TOKEN` | _(empty)_ | `api/app.py`, `api/auth.py`, `ui/app.py`, `ui/auth.py` | Bearer token gating the API; must be ≥16 printable ASCII characters with no spaces if set |
| `API_ALLOWED_HOSTS` | _(empty)_ | `api/app.py`, `api/security.py` | Comma-separated extra `Host:` header names accepted by the API, in addition to loopback names and `API_HOST` |
| `UI_PASSWORD` | _(empty)_ | `ui/auth.py` | Password for the Streamlit login gate; must be ≥8 characters; required if `API_TOKEN` is set |
| `UI_SESSION_MINUTES` | `30` | `ui/auth.py` | Streamlit login session length, in minutes |
| `MAX_PDF_PAGES` | `2000` | `documents/processor.py` | PDFs with more pages are refused during upload |
| `MAX_FORM_TEXT_DRAWS` | `20000` | `documents/processor.py` | Limits per-page text-drawing operators to guard against pathological/malformed PDFs |
| `QUARANTINE_MAX_MB` | `200` | `api/container.py` | Total size cap for quarantined (rejected) uploads |
| `QUARANTINE_MAX_FILES` | `100` | `api/container.py` | Count cap for quarantined uploads |
| `API_BASE_URL` | `http://127.0.0.1:8000` | `ui/app.py` | Backend URL the Streamlit UI calls. **Not present in `.env.example`** — add it there if you run the UI against a non-default backend address. |

### LLM providers and their defaults

Source: `rag/llm.py`.

| `LLM_PROVIDER` | Needs `LLM_API_KEY` | Default `LLM_MODEL` | Default `LLM_BASE_URL` |
|---|---|---|---|
| `extractive` | No | n/a (no external call) | n/a |
| `gemini` | Yes | `gemini-3.6-flash` (branch; `main` used the retired `gemini-2.0-flash`) | n/a (fixed Google endpoint) |
| `groq` | Yes | `llama-3.1-8b-instant` | `https://api.groq.com/openai/v1` |
| `openrouter` | Yes | `meta-llama/llama-3.1-8b-instruct:free` | `https://openrouter.ai/api/v1` |
| `huggingface` | Yes | `mistralai/Mistral-7B-Instruct-v0.3` | n/a (fixed HF endpoint) |

`groq`, `openrouter`, and `huggingface` all use OpenAI-compatible chat-completions payloads
(`OpenAICompatibleLLMProvider` / `HuggingFaceLLMProvider`); `gemini` uses Google's native
`generateContent` REST API.

Free-tier availability and rate limits for all four providers are controlled by the respective companies
and can change at any time; verify current limits on each provider's own site before relying on them.

Note: Google's deprecation page lists `gemini-2.0-flash` as shut down on 1 June 2026, with `gemini-3.6-flash` as its
replacement (page retrieved as a stored copy on 2 November 2026). The default is now `gemini-3.6-flash`. This has not been
called with a live key, so set `LLM_MODEL` to a model you have confirmed with Google before relying on Gemini.

### Embedding providers and their defaults

Source: `search/embeddings.py`.

| `EMBEDDING_PROVIDER` | Needs a key | Notes |
|---|---|---|
| `local` | No | ChromaDB's bundled ONNX MiniLM-L6-v2 default embedding function; downloads the model on first use |
| `gemini` | Yes (`LLM_API_KEY`) | Google's `gemini-embedding-001` by default (branch; `main` used the retired `text-embedding-004`); reuses `LLM_API_KEY` |
| `hash` | No | Deterministic n-gram hash projection; no semantic understanding, used for fully offline/deterministic testing — not recommended for real use |

Note: Google's deprecation page lists `text-embedding-004` as shut down on 14 January 2026. Its replacement is named as
`gemini-embedding-2`, but that model does not accept the `task_type` field this code sends, so the default is
`gemini-embedding-001`, which still accepts it. Neither has been called with a live key.

**Changing the embedding model needs a re-index.** The vector store rejects a different vector dimension with
`IndexCompatibilityError`, but it does not compare model names. Two models with the same dimension would silently share
one index, so re-index after any change of `EMBEDDING_PROVIDER` or `EMBEDDING_MODEL` (`POST /documents/reindex?force=true`).

Note that the Gemini embedding provider reuses `LLM_API_KEY`, the same variable used for the Gemini LLM
provider — there is no separate `EMBEDDING_API_KEY`.

### Changing the chunking configuration after data already exists

`CHUNK_SIZE` and `CHUNK_OVERLAP` only affect documents chunked *after* the change. To re-chunk and
re-embed every existing `READY` document under new settings, call `POST /documents/reindex?force=true`
after changing the environment and restarting the backend.

## Troubleshooting

### "Backend unreachable" in the Streamlit sidebar

The UI calls `API_BASE_URL` (default `http://127.0.0.1:8000`) and shows this message
(`ui/app.py`) when that request fails outright (connection refused, DNS failure, timeout). Check that:

- The FastAPI backend is actually running (`uvicorn research_assistant.api.app:get_default_app --factory`).
- `API_BASE_URL` in the UI's environment matches the host/port the API is actually bound to
  (`API_HOST`/`API_PORT`).
- If you changed `API_PORT`, you must also set `API_BASE_URL` for the UI, since the UI does not read
  `API_PORT` itself.

### "Could not load the library: ... Check that API_TOKEN is the same for the API and the UI."

This specific message (`ui/app.py`) means the API responded, but rejected the request — almost always a
`401` from a mismatched or missing `Authorization: Bearer` token. `API_TOKEN` must be set to the exact
same value in the environment the API reads and the environment the UI reads. If you only export
`API_TOKEN` in one terminal before starting one of the two processes, the other process will not see it.

### "Set API_TOKEN to allow access from another computer." (`403`)

By design (`api/auth.py`): with no `API_TOKEN` configured, the API only accepts requests whose client
address is loopback. If you need to reach the API from another machine on your network, set `API_TOKEN`
(≥16 printable ASCII characters, no spaces) on the backend, and set the same value as `API_TOKEN` wherever
the UI or any other client runs, plus `UI_PASSWORD` if you are also exposing the Streamlit UI.

### "Host not allowed. See API_ALLOWED_HOSTS." (`400`)

The request's `Host:` header did not match loopback names, `API_HOST`, or anything listed in
`API_ALLOWED_HOSTS` (`api/security.py`). Add the hostname you are connecting through (e.g. a LAN machine
name or a Docker service name) to the comma-separated `API_ALLOWED_HOSTS` variable.

### The Streamlit UI refuses to start / reports a configuration problem

`ui/auth.py` enforces that if `API_TOKEN` is set, `UI_PASSWORD` must be set too, and that `UI_PASSWORD`
(when set) is at least 8 characters. If the UI exits with a configuration error, check both variables are
set consistently.

### First run is slow or needs internet access unexpectedly

With the default `EMBEDDING_PROVIDER=local`, the first document indexed triggers a one-time download of
ChromaDB's bundled MiniLM ONNX model (`search/embeddings.py::LocalOnnxEmbeddingProvider`). This requires
internet access once; subsequent runs use the cached model. If you need a fully offline setup with no
network access at all (including on first run), use `EMBEDDING_PROVIDER=hash` instead, understanding that
it sacrifices real semantic search quality for a deterministic, offline-only mode.

### A paper uploads successfully but search/Q&A says it isn't searchable

Check the document's `index_state` via `GET /documents/{id}` or the Library tab. Relevant states:

- `index_failed` / `index_missing` / `not_indexed` / `no_chunks` — the paper is not currently searchable.
  Re-index it explicitly: `POST /documents/{id}/index?force=true`.
- `index_incomplete` — some but not all chunks are indexed; search still runs but you will see a warning.
  Re-index with `force=true` to fully repair it.

`search/service.py::effective_index_state` cross-checks the database's recorded state against what is
actually present in ChromaDB on every read, so a state that looks "indexed" in the database but has no
vectors behind it is reported as `index_missing` rather than silently returning incomplete results.

### Re-indexing after changing `CHUNK_SIZE` or `CHUNK_OVERLAP`

Changing these variables only affects documents chunked from that point forward. To apply new chunking
settings to documents already in the library, restart the backend with the new values and call
`POST /documents/reindex?force=true`.

### "INSUFFICIENT_EVIDENCE" / the assistant says it cannot answer

This is expected, correct behavior per the grounding rules (see
[architecture](ARCHITECTURE.md#grounded-question-answering-rag)), not
an error. It means the retrieved passages did not contain enough information to answer the question
responsibly. Try narrowing the question, checking that the relevant paper is uploaded and indexed, or
removing an overly narrow `document_ids` scope so the whole library is searched.

### LLM provider failures (fallback, not 502)

If the configured provider raises an error during question answering, summarization or comparison, the RAG
service catches `LLMProviderError` and returns the **extractive fallback** instead (`rag/service.py`). The
response has `provider` set to `extractive-fallback` and a warning in `warnings`; the request still succeeds.
This is asserted by `tests/test_health_limits_and_privacy.py::test_failed_model_is_not_named_as_the_answerer`.
The grounding verifier fails closed: if its provider or parsing fails, every claim is treated as unsupported.

The `502` mapping for `LLMProviderError` exists in `api/app.py`, but the RAG paths above catch that exception
before it reaches the handler, so a 502 is not expected in normal operation. The check: `LLM_API_KEY` is valid for
the selected `LLM_PROVIDER`, the free-tier rate limit has not been reached, and `LLM_MODEL` / `LLM_BASE_URL` are
current for that provider. Gemini's model defaults are recorded as retired in the project notes; set `LLM_MODEL`
to a current model (see [provider defaults](#llm-providers-and-their-defaults)).

### The database reports `503 The database is unavailable (locked or damaged)`

SQLite databases can report "locked" if another process has an open write transaction, or "damaged" if the
file was corrupted (e.g. the process was killed mid-write without a clean shutdown). Stop all processes
using the database, confirm nothing else has the file open, and restore from a backup if the file itself
is corrupted — the application does not attempt automatic repair.
