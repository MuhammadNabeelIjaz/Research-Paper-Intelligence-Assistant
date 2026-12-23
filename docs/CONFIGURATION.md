# Configuration Reference

All configuration is environment-variable based, loaded via `python-dotenv` from a `.env` file in the
project root (if present) and from the real process environment. Defaults are safe for local,
single-user use with no external API key. Source of truth: `src/research_assistant/core/config.py` and
each module listed under "Read directly" below.

## Core application settings (`core/config.py::Settings`)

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

## Read directly by individual modules (not part of `Settings`)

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

## LLM providers and their defaults

Source: `rag/llm.py`.

| `LLM_PROVIDER` | Needs `LLM_API_KEY` | Default `LLM_MODEL` | Default `LLM_BASE_URL` |
|---|---|---|---|
| `extractive` | No | n/a (no external call) | n/a |
| `gemini` | Yes | `gemini-2.0-flash` | n/a (fixed Google endpoint) |
| `groq` | Yes | `llama-3.1-8b-instant` | `https://api.groq.com/openai/v1` |
| `openrouter` | Yes | `meta-llama/llama-3.1-8b-instruct:free` | `https://openrouter.ai/api/v1` |
| `huggingface` | Yes | `mistralai/Mistral-7B-Instruct-v0.3` | n/a (fixed HF endpoint) |

`groq`, `openrouter`, and `huggingface` all use OpenAI-compatible chat-completions payloads
(`OpenAICompatibleLLMProvider` / `HuggingFaceLLMProvider`); `gemini` uses Google's native
`generateContent` REST API.

Free-tier availability and rate limits for all four providers are controlled by the respective companies
and can change at any time; verify current limits on each provider's own site before relying on them.

Note (December 2026): Google shut down `gemini-2.0-flash` on 1 June 2026, so set `LLM_MODEL` to a current
model when using Gemini.

## Embedding providers and their defaults

Source: `search/embeddings.py`.

| `EMBEDDING_PROVIDER` | Needs a key | Notes |
|---|---|---|
| `local` | No | ChromaDB's bundled ONNX MiniLM-L6-v2 default embedding function; downloads the model on first use |
| `gemini` | Yes (`LLM_API_KEY`) | Google's `text-embedding-004` by default; reuses `LLM_API_KEY`, not a separate key variable |
| `hash` | No | Deterministic n-gram hash projection; no semantic understanding, used for fully offline/deterministic testing — not recommended for real use |

Note (December 2026): Google shut down `text-embedding-004` on 14 January 2026. Set `EMBEDDING_MODEL` to a
current model; this has not been tested with the project.

Note that the Gemini embedding provider reuses `LLM_API_KEY`, the same variable used for the Gemini LLM
provider — there is no separate `EMBEDDING_API_KEY`.

## Changing the chunking configuration after data already exists

`CHUNK_SIZE` and `CHUNK_OVERLAP` only affect documents chunked *after* the change. To re-chunk and
re-embed every existing `READY` document under new settings, call `POST /documents/reindex?force=true`
after changing the environment and restarting the backend.
