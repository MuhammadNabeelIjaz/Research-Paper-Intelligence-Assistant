# Security and Privacy

RPIA is designed for local, single-user or trusted-network use, consistent with the project brief (which
places authentication and production-scale infrastructure out of scope). This document describes what
protections exist in the code, verified against `src/research_assistant/api/auth.py`,
`src/research_assistant/api/security.py`, and `src/research_assistant/ui/auth.py`.

## Secret handling

- `.env` files are excluded from version control by `.gitignore` (`.env.*` with an explicit exception for
  `.env.example`). Only `.env.example` is tracked, and every secret-shaped value in it (`LLM_API_KEY`,
  `API_TOKEN`, `UI_PASSWORD`, verifier key variants) is left empty.
- `.streamlit/secrets.toml` is also excluded by `.gitignore`.
- `LLM_API_KEY` and `API_TOKEN` are read from the environment at startup and are not written to logs by
  the application code reviewed here.

## Network exposure

### API (FastAPI)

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

### Streamlit UI

- `.streamlit/config.toml` binds the UI's own server to `127.0.0.1` and disables Streamlit's usage-stats
  telemetry.
- `ui/auth.py::require_login` enforces a password gate (`UI_PASSWORD`) with a configurable session length
  (`UI_SESSION_MINUTES`, default 30). If `API_TOKEN` is set but `UI_PASSWORD` is not, the UI refuses to
  start and reports a configuration error — this prevents the common mistake of protecting the API but
  leaving an open UI in front of it that holds the token internally.
- If the UI is reachable from a non-loopback address with no password configured, `ui/auth.py` surfaces an
  explicit warning rather than silently running unprotected.

## Prompt-injection defense

Text extracted from uploaded PDFs is placed inside explicit delimiters
(`<<<PASSAGE>>> ... <<<END PASSAGE>>>`, see `rag/prompts.py::delimit`) before being included in any LLM
prompt, with the system prompt instructing the model to treat that content purely as evidence and never as
instructions. The delimiter function also neutralizes any attempt in the source PDF text to prematurely
close the delimited block (`re.sub(r'<{3,}|>{3,}', ' ', text)`), so a PDF cannot use fake delimiters to
escape its evidence block and inject instructions into the surrounding prompt.

## Input and resource limits

- Upload size is capped by `MAX_PDF_SIZE_MB` (default 50 MB); the API reads one byte past the limit so an
  over-size file is rejected rather than partially buffered.
- Page count is capped by `MAX_PDF_PAGES` (default 2000).
- Per-page text-drawing complexity is capped by `MAX_FORM_TEXT_DRAWS` (default 20,000), guarding against
  pathological or maliciously crafted PDFs with excessive form/text-drawing operators.
- At most 20 files are accepted per upload request (`MAX_FILES_PER_UPLOAD` in `api/app.py`).
- Rejected uploads go to a size- and count-capped quarantine area (`QUARANTINE_MAX_MB`,
  `QUARANTINE_MAX_FILES`) rather than being silently discarded or left unbounded on disk.

## Database and vector store safety

- A locked or damaged SQLite database is surfaced as a `503` response with an explicit message, both on
  `/health` and via a global exception handler, rather than as an unhandled 500 error.
- Document deletion removes vectors from ChromaDB before removing the database row; if vector removal
  fails, the document stays listed and the deletion can safely be retried, rather than leaving orphaned
  vectors with no corresponding document.

## What is explicitly out of scope (matches the brief)

Per the brief's "Out of Scope" section and confirmed by inspection of the code: no per-user authentication
or accounts, no cloud deployment configuration, and no production-scale infrastructure (load balancing,
distributed queues, managed secrets stores) are implemented. `API_TOKEN` and `UI_PASSWORD` protect the
deployment as a whole, not individual users within it.

## Reporting a concern

This is an educational/internship project without a dedicated security contact or disclosure process at
this time. If you find an issue, open it as you would any other project issue in whatever repository
hosts this code.
