# Troubleshooting

Common problems and their causes, verified against the error-handling code in `src/research_assistant/`.

## "Backend unreachable" in the Streamlit sidebar

The UI calls `API_BASE_URL` (default `http://127.0.0.1:8000`) and shows this message
(`ui/app.py`) when that request fails outright (connection refused, DNS failure, timeout). Check that:

- The FastAPI backend is actually running (`uvicorn research_assistant.api.app:get_default_app --factory`).
- `API_BASE_URL` in the UI's environment matches the host/port the API is actually bound to
  (`API_HOST`/`API_PORT`).
- If you changed `API_PORT`, you must also set `API_BASE_URL` for the UI, since the UI does not read
  `API_PORT` itself.

## "Could not load the library: ... Check that API_TOKEN is the same for the API and the UI."

This specific message (`ui/app.py`) means the API responded, but rejected the request — almost always a
`401` from a mismatched or missing `Authorization: Bearer` token. `API_TOKEN` must be set to the exact
same value in the environment the API reads and the environment the UI reads. If you only export
`API_TOKEN` in one terminal before starting one of the two processes, the other process will not see it.

## "Set API_TOKEN to allow access from another computer." (`403`)

By design (`api/auth.py`): with no `API_TOKEN` configured, the API only accepts requests whose client
address is loopback. If you need to reach the API from another machine on your network, set `API_TOKEN`
(≥16 printable ASCII characters, no spaces) on the backend, and set the same value as `API_TOKEN` wherever
the UI or any other client runs, plus `UI_PASSWORD` if you are also exposing the Streamlit UI.

## "Host not allowed. See API_ALLOWED_HOSTS." (`400`)

The request's `Host:` header did not match loopback names, `API_HOST`, or anything listed in
`API_ALLOWED_HOSTS` (`api/security.py`). Add the hostname you are connecting through (e.g. a LAN machine
name or a Docker service name) to the comma-separated `API_ALLOWED_HOSTS` variable.

## The Streamlit UI refuses to start / reports a configuration problem

`ui/auth.py` enforces that if `API_TOKEN` is set, `UI_PASSWORD` must be set too, and that `UI_PASSWORD`
(when set) is at least 8 characters. If the UI exits with a configuration error, check both variables are
set consistently.

## First run is slow or needs internet access unexpectedly

With the default `EMBEDDING_PROVIDER=local`, the first document indexed triggers a one-time download of
ChromaDB's bundled MiniLM ONNX model (`search/embeddings.py::LocalOnnxEmbeddingProvider`). This requires
internet access once; subsequent runs use the cached model. If you need a fully offline setup with no
network access at all (including on first run), use `EMBEDDING_PROVIDER=hash` instead, understanding that
it sacrifices real semantic search quality for a deterministic, offline-only mode.

## A paper uploads successfully but search/Q&A says it isn't searchable

Check the document's `index_state` via `GET /documents/{id}` or the Library tab. Relevant states:

- `index_failed` / `index_missing` / `not_indexed` / `no_chunks` — the paper is not currently searchable.
  Re-index it explicitly: `POST /documents/{id}/index?force=true`.
- `index_incomplete` — some but not all chunks are indexed; search still runs but you will see a warning.
  Re-index with `force=true` to fully repair it.

`search/service.py::effective_index_state` cross-checks the database's recorded state against what is
actually present in ChromaDB on every read, so a state that looks "indexed" in the database but has no
vectors behind it is reported as `index_missing` rather than silently returning incomplete results.

## Re-indexing after changing `CHUNK_SIZE` or `CHUNK_OVERLAP`

Changing these variables only affects documents chunked from that point forward. To apply new chunking
settings to documents already in the library, restart the backend with the new values and call
`POST /documents/reindex?force=true`.

## "INSUFFICIENT_EVIDENCE" / the assistant says it cannot answer

This is expected, correct behavior per the grounding rules (see
[`docs/ARCHITECTURE.md`](ARCHITECTURE.md#grounded-question-answering-rag) and the root `README.md`), not
an error. It means the retrieved passages did not contain enough information to answer the question
responsibly. Try narrowing the question, checking that the relevant paper is uploaded and indexed, or
removing an overly narrow `document_ids` scope so the whole library is searched.

## LLM request fails with a `502` error

`LLMProviderError` maps to HTTP `502` (`api/app.py`). This means the configured external provider (Gemini,
Groq, OpenRouter, or Hugging Face) returned an error or could not be reached — check `LLM_API_KEY` is
valid for the selected `LLM_PROVIDER`, that you have not exceeded that provider's free-tier rate limit
(see [`docs/LIMITATIONS.md`](LIMITATIONS.md)), and that `LLM_BASE_URL`/`LLM_MODEL` (if overridden) are
correct for that provider.

With Gemini, also check that the model still exists: the code's default, `gemini-2.0-flash`, was shut down on
1 June 2026. Set `LLM_MODEL` to a current model.

## The database reports `503 The database is unavailable (locked or damaged)`

SQLite databases can report "locked" if another process has an open write transaction, or "damaged" if the
file was corrupted (e.g. the process was killed mid-write without a clean shutdown). Stop all processes
using the database, confirm nothing else has the file open, and restore from a backup if the file itself
is corrupted — the application does not attempt automatic repair.
