# Research Paper Intelligence Assistant (RPIA)

A research assistant for exploring a personal library of academic papers: upload PDFs, search across them
with natural-language queries, ask grounded questions with page-level citations, generate structured
summaries, and compare findings across multiple papers.

This project was built to an internship brief (AI/ML Internship Project 3). The brief's PDF is not included
in this repository. See [`docs/PROJECT_BRIEF_MAPPING.md`](docs/PROJECT_BRIEF_MAPPING.md) for a
requirement-by-requirement account of what is implemented.

> **Current status.** Version 0.1.0 is implemented and has had one round of evaluation. Retrieval and answer
> quality are weak (0 of 13 answerable questions fully correct without an LLM). See
> [Evaluation](#evaluation-and-accuracy). The planned follow-on work is **RPIA – Accuracy Improvement**.

## Table of Contents

- [Key Features](#key-features)
- [Screenshots](#screenshots)
- [Technology Stack](#technology-stack)
- [System Architecture](#system-architecture)
- [Project Structure](#project-structure)
- [Installation](#installation)
- [Environment Configuration](#environment-configuration)
- [Running the Application](#running-the-application)
- [Using the Application](#using-the-application)
- [REST API Reference](#rest-api-reference)
- [RAG Pipeline and Grounding Rules](#rag-pipeline-and-grounding-rules)
- [Testing](#testing)
- [Evaluation and Accuracy](#evaluation-and-accuracy)
- [Sample Papers](#sample-papers)
- [Known Limitations](#known-limitations)
- [Security and Privacy](#security-and-privacy)
- [Troubleshooting](#troubleshooting)
- [Documentation Index](#documentation-index)
- [License](#license)

## Key Features

- **PDF library** — upload one or more PDFs, track processing status, retry failed extractions, and
  remove papers. Rejected or unreadable files are kept in a quarantine area instead of being silently
  dropped.
- **Duplicate detection** — uploads are fingerprinted so the same paper is not indexed twice; near-duplicate
  titles are flagged for review.
- **Metadata extraction** — title, authors, and publication year are parsed from each PDF's front matter,
  with the extraction source (embedded metadata vs. inferred) recorded per field.
- **Chunking with provenance** — extracted text is cleaned and split into overlapping chunks, each tagged
  with its document, page range, and section heading.
- **Semantic search** — natural-language queries across the whole library or a selected subset of papers,
  with optional publication-year filtering and source excerpts.
- **Grounded Q&A (RAG)** — questions are answered strictly from retrieved passages, with inline citations
  to paper and page. The assistant states explicitly when the evidence is insufficient rather than
  guessing.
- **Structured summaries** — each paper can be summarized into research problem, objective, method,
  dataset, key findings, and limitations, with a citation for every supported field and `"Not found in
  paper"` for fields the paper does not address.
- **Multi-paper comparison** — two or more papers are compared across objectives, methods, datasets,
  evaluation metrics, key findings, and limitations, with a per-cell citation and an explicit list of
  detected disagreements between papers.
- **Pluggable providers** — embedding and LLM backends are selected by configuration, including a
  zero-cost, keyless fallback mode that needs no external API key at all.
- **Streamlit interface** — a five-tab UI (Library, Search, Q&A, Summary, Comparison) that talks to the
  REST API.

## Screenshots

Taken with local MiniLM embeddings and no LLM (extractive mode), so they show the real limits of this version.

### Library and upload

The library tab with upload control and per-paper warnings.

![Library and upload](docs/evidence/screenshots/01_Main_Application.png)

### Upload result and document library

Ten indexed papers with their extracted metadata.

![Upload result and document library](docs/evidence/screenshots/02_PDF_Upload_and_Library.png)

### Semantic search

Ranked passages with page, section and score.

![Semantic search](docs/evidence/screenshots/03_Semantic_Search.png)

### Question answering with citations

An extractive answer. Here the passages do not state the default values asked for.

![Question answering with citations](docs/evidence/screenshots/04_RAG_QA_with_Citations.png)

### Structured summary

Six cited fields. Some text is garbled by the known two-column extraction problem.

![Structured summary](docs/evidence/screenshots/05_Structured_Summary.png)

### Multi-paper comparison

Two papers compared, with a cited cell per dimension.

![Multi-paper comparison](docs/evidence/screenshots/06_Multi_Paper_Comparison.png)

### Test report

The evaluation-time test run (372 tests, before the integration test was separated).

![Test report](docs/evidence/screenshots/07_Test_Results.png)

Screenshots 03–06 show short excerpts from third-party papers: Liu et al., *Lost in the Middle*; Kingma and Ba, *Adam*; Devlin et al., *BERT*; Lewis et al., *Retrieval-Augmented Generation*; and Gao et al., a survey of RAG. Sources are listed in [`PAPER_CATALOG.csv`](docs/RPIA_REAL_RESEARCH_PAPERS/PAPER_CATALOG.csv). The excerpts remain subject to their owners’ rights.

## Technology Stack

Verified against [`pyproject.toml`](pyproject.toml) and [`requirements.txt`](requirements.txt).

| Layer | Technology |
|---|---|
| Backend API | [FastAPI](https://fastapi.tiangolo.com/) + [Uvicorn](https://www.uvicorn.org/) |
| Frontend | [Streamlit](https://docs.streamlit.io/) |
| PDF extraction | [PyMuPDF](https://pymupdf.readthedocs.io/) (`fitz`) |
| Embeddings | Local ONNX MiniLM via ChromaDB's default embedding function, or Google Gemini's embedding API, or a deterministic offline hash embedding |
| Vector store | [ChromaDB](https://docs.trychroma.com/) (persistent client) |
| LLM providers | Google Gemini, Groq, OpenRouter, or Hugging Face Inference API (all OpenAI-compatible except Gemini), or a keyless extractive fallback |
| Metadata storage | SQLite (via the standard library `sqlite3`) |
| Testing | [pytest](https://docs.pytest.org/) |
| Config | `python-dotenv` (`.env` files) |

The project brief suggested ChromaDB *or* FAISS; the implementation uses **ChromaDB only**. FAISS is not a
dependency and is not used anywhere in `src/`.

## System Architecture

```
PDF upload ──► text extraction (PyMuPDF) ──► metadata parsing (title/authors/year)
           ──► chunking (page + section aware, overlapping) ──► embeddings ──► ChromaDB index

User question ──► query embedding ──► ChromaDB similarity search ──► evidence selection
              ──► LLM generation (grounded prompt) ──► citation attachment ──► answer

Comparison ──► per-paper evidence retrieval ──► per-dimension extraction ──► cited comparison table
                                                                         + detected conflicts
```

The system runs as two local processes that communicate over HTTP:

1. **FastAPI backend** (`research_assistant.api.app`) — owns the SQLite database, the PDF storage
   directory, the ChromaDB vector store, and all document/search/RAG logic. Every feature is exposed as a
   REST endpoint (see [REST API Reference](#rest-api-reference)).
2. **Streamlit frontend** (`research_assistant.ui.app`) — a thin client that calls the FastAPI backend over
   HTTP (`API_BASE_URL`, default `http://127.0.0.1:8000`) and renders the five application tabs. It holds
   no business logic of its own.

This matches the brief's suggested single-process-is-enough architecture: there is no background task
queue, message broker, or distributed service — indexing happens synchronously inside the request that
triggers it (on a worker thread so the API event loop stays responsive).

### Service layering (backend)

| Module | Responsibility |
|---|---|
| `documents/` | PDF storage, text/metadata extraction, duplicate detection, quarantine of rejected files |
| `chunking/` | Splits extracted page text into overlapping, page/section-tagged chunks |
| `search/` | Embedding providers, the ChromaDB vector store, and semantic search with diagnostics |
| `rag/` | Grounded Q&A, structured summarization, multi-paper comparison, and prompt templates |
| `database/` | SQLite connection management and schema migrations |
| `api/` | FastAPI app, dependency wiring (`container.py`), auth, and request-host filtering |
| `ui/` | Streamlit frontend and its own login gate |
| `core/` | Environment-driven application settings and logging configuration |

## Project Structure

```text
Research-Paper-Intelligence-Assistant/
├── README.md
├── LICENSE
├── pyproject.toml
├── requirements.txt
├── .env.example
├── .gitignore
├── .streamlit/
│   └── config.toml            # loopback-only server address; usage stats disabled
├── docs/
│   ├── PROJECT_BRIEF_MAPPING.md
│   ├── ARCHITECTURE.md
│   ├── CONFIGURATION.md
│   ├── TESTING.md
│   ├── EVALUATION.md
│   ├── SECURITY.md
│   ├── TROUBLESHOOTING.md
│   ├── LIMITATIONS.md
│   ├── DEVELOPMENT_HISTORY.md
│   ├── PROVENANCE.md
│   ├── GIT_WORKFLOW_AND_COMMIT_CONVENTIONS.md
│   ├── RPIA_IMPROVEMENT_ROADMAP.md  # Accuracy Improvement plan
│   ├── evaluation/             # round 1 results, reports and graphs
│   ├── evidence/screenshots/
│   └── RPIA_REAL_RESEARCH_PAPERS/   # dataset catalogue and sources (PDFs not included)
├── src/
│   └── research_assistant/
│       ├── main.py             # standalone entry point (settings/db/logging bootstrap check)
│       ├── core/                # settings (core/config.py) and logging
│       ├── database/            # SQLite connection + migrations
│       ├── documents/           # PDF ingestion, metadata, quarantine, repository
│       ├── chunking/            # page/section-aware chunking
│       ├── search/               # embeddings, ChromaDB vector store, search service
│       ├── rag/                  # LLM providers, prompts, Q&A/summary/comparison service
│       ├── api/                   # FastAPI app, DI container, auth, security
│       └── ui/                    # Streamlit app and its login gate
└── tests/
    ├── conftest.py
    └── test_*.py (31 files, 267 test functions)
```

## Installation

### Requirements

- Python **3.11 or newer** (`pyproject.toml` sets `requires-python = ">=3.11"`)
- `pip`
- No GPU, Docker, or external database is required

### Steps

```bash
# 1. Clone the repository and move into it
git clone https://github.com/MuhammadNabeelIjaz/Research-Paper-Intelligence-Assistant.git
cd Research-Paper-Intelligence-Assistant

# 2. Create and activate a virtual environment
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

# 3. Install the project and its dependencies (add [dev] to run the tests)
pip install -e ".[dev]"
```

`pip install -r requirements.txt` on its own installs the dependencies but not the `research_assistant`
package, so the application will not start without the editable install above.

The first run of the default (`local`) embedding provider downloads a small ONNX MiniLM model via
ChromaDB's embedding-function helper; this requires one-time internet access.

## Environment Configuration

Copy the example file and edit it:

```bash
cp .env.example .env
```

`.env` is already excluded by `.gitignore`; never commit real secrets. All variables below are read from
the environment (via `python-dotenv`) and have documented defaults, so the application runs with **no**
`.env` file at all, using the keyless `extractive` LLM provider and the `local` embedding provider.

| Variable | Default | Purpose |
|---|---|---|
| `APP_NAME` | `Research Paper Intelligence Assistant` | Display name, shown in `/health` |
| `APP_ENV` | `development` | Free-form environment label |
| `LOG_LEVEL` | `INFO` | One of `DEBUG, INFO, WARNING, ERROR, CRITICAL` |
| `DATA_DIR` | `data` | Root folder for the database, PDFs, Chroma index, and quarantine |
| `DB_PATH` | `<DATA_DIR>/research_assistant.db` | SQLite database file |
| `PDF_STORAGE_DIR` | `<DATA_DIR>/pdfs` | Where uploaded PDFs are stored |
| `MAX_PDF_SIZE_MB` | `50` | Upload size limit per file |
| `CHUNK_SIZE` | `1000` | Target characters per chunk |
| `CHUNK_OVERLAP` | `150` | Overlap characters between adjacent chunks (must be `< CHUNK_SIZE`) |
| `EMBEDDING_PROVIDER` | `local` | `local` (ONNX MiniLM, no key), `gemini` (needs `LLM_API_KEY`), or `hash` (deterministic, offline, for tests) |
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Model name passed to the chosen provider |
| `CHROMA_PERSIST_DIR` | `<DATA_DIR>/chroma` | ChromaDB persistence directory |
| `LLM_PROVIDER` | `extractive` in `.env.example` (`auto` in code default) | `auto`, `gemini`, `groq`, `openrouter`, `huggingface`, or `extractive` (keyless fallback) |
| `LLM_MODEL` | provider-specific default | Overrides the model name for the chosen provider |
| `LLM_API_KEY` | _(empty)_ | Required for every provider except `extractive` |
| `LLM_BASE_URL` | provider-specific default | Overrides the OpenAI-compatible base URL (Groq/OpenRouter) |
| `API_HOST` | `127.0.0.1` | Host the API binds to / the host it treats as "this computer" |
| `API_PORT` | `8000` | API port |
| `API_ALLOWED_HOSTS` | _(empty)_ | Extra comma-separated `Host:` names the API accepts (e.g. a LAN name) |
| `API_TOKEN` | _(empty)_ | Bearer token required on every request except `/health` and the docs pages; leave empty for loopback-only access |
| `UI_PASSWORD` | _(empty)_ | Streamlit login password; **required if `API_TOKEN` is set** |
| `UI_SESSION_MINUTES` | `30` | Streamlit login session length |
| `MAX_PDF_PAGES` | `2000` | PDFs with more pages are refused |
| `GROUNDING_VERIFIER` | `off` | `llm` adds a second model call that checks every claim against the evidence (extra cost/latency) |
| `VERIFIER_LLM_PROVIDER` / `_MODEL` / `_API_KEY` / `_BASE_URL` | _(empty = reuse main LLM settings)_ | Use a separate model as the grounding verifier |
| `MAX_FORM_TEXT_DRAWS` | `20000` | Guards against PDFs with pathologically complex form/text-drawing operators |
| `QUARANTINE_MAX_MB` | `200` | Maximum total size of quarantined (rejected) uploads |
| `QUARANTINE_MAX_FILES` | `100` | Maximum number of quarantined files kept at once |

One further variable is not in `.env.example`:

| Variable | Default | Where it is read | Purpose |
|---|---|---|---|
| `API_BASE_URL` | `http://127.0.0.1:8000` | `src/research_assistant/ui/app.py` | The backend URL the Streamlit UI calls |

See [`docs/CONFIGURATION.md`](docs/CONFIGURATION.md) for full details, validation rules, and provider
selection logic.

## Running the Application

Two processes are run side by side, from the project root.

**1. Start the FastAPI backend:**

```bash
uvicorn research_assistant.api.app:get_default_app --factory --host 127.0.0.1 --port 8000
```

Interactive API docs become available at `http://127.0.0.1:8000/docs` (Swagger UI) and
`http://127.0.0.1:8000/redoc`.

**2. In a second terminal, start the Streamlit UI:**

```bash
streamlit run src/research_assistant/ui/app.py
```

By default this opens `http://localhost:8501` in your browser. The UI reads `API_BASE_URL` from the
environment to find the backend; the defaults above match each other out of the box.

If `API_TOKEN` is set, set `UI_PASSWORD` too — the Streamlit UI will refuse to start without it, since an
unauthenticated UI in front of a token-protected API would be a dead end.

## Using the Application

The Streamlit UI exposes five tabs, each talking to one group of REST endpoints:

1. **Library** — upload PDFs (processed and auto-indexed on upload), view status and metadata per paper,
   retry failed extractions, retry or delete quarantined files, remove papers.
2. **Search** — semantic search across the whole library or a chosen subset of papers, with an optional
   year filter.
3. **Q&A** — ask a question about one paper or the whole library; the answer includes inline
   `[Paper Title, p. N]` citations, or an explicit statement that the evidence is insufficient.
4. **Summary** — generate a structured summary (problem, objective, method, dataset, findings,
   limitations) for a single paper, with a citation per supported field.
5. **Comparison** — select two or more papers and get a cited, dimension-by-dimension comparison table
   plus a synthesis and any detected disagreements between papers.

## REST API Reference

Verified against `src/research_assistant/api/app.py`. Full request/response schemas are in
`src/research_assistant/api/schemas.py` and are also browsable live at `/docs`.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/health` | Service status, configured embedding/LLM provider names |
| `POST` | `/documents/upload` | Upload up to 20 PDFs at once; optional `auto_index` query flag |
| `GET` | `/documents` | List all documents and their status |
| `GET` | `/documents/{id}` | Get one document |
| `GET` | `/documents/{id}/pages` | Extracted per-page text and section headings |
| `GET` | `/documents/{id}/chunks` | The chunks generated for a document |
| `POST` | `/documents/{id}/retry` | Retry extraction for a failed document |
| `POST` | `/documents/{id}/refresh-metadata` | Re-read title/authors/year from the stored PDF |
| `POST` | `/documents/{id}/index` | (Re-)index a document; `force=true` to re-chunk and re-embed |
| `POST` | `/documents/reindex` | Re-index every `READY` document |
| `DELETE` | `/documents/{id}` | Remove a document and its vectors |
| `GET` | `/quarantine` | List rejected uploads held in quarantine |
| `POST` | `/quarantine/{id}/retry` | Retry a quarantined file |
| `DELETE` | `/quarantine/{id}` | Permanently delete a quarantined file |
| `POST` | `/search` | Semantic search (`query`, `top_k`, optional `document_ids`, `year`) |
| `POST` | `/qa` | Grounded question answering |
| `POST` | `/summaries/{id}` | Structured summary for one document |
| `POST` | `/compare` | Compare two or more documents |

**Authentication:** if `API_TOKEN` is set, every path above except `/health`, `/docs`, `/redoc`, and
`/openapi.json` requires `Authorization: Bearer <token>`. If `API_TOKEN` is empty, only requests from the
local machine (loopback address) are accepted. See [`docs/SECURITY.md`](docs/SECURITY.md).

## RAG Pipeline and Grounding Rules

The system prompts in `src/research_assistant/rag/prompts.py` enforce the brief's grounding rules
directly:

- Answers must use **only** the supplied passages — outside model knowledge is not allowed.
- Every claim must carry an inline citation naming the paper and page, e.g. `[Paper Title, p. 3]`.
- If the retrieved evidence is insufficient, the model must return the literal marker
  `INSUFFICIENT_EVIDENCE` plus one sentence explaining the gap, rather than guessing.
- If papers disagree, the disagreement must be explained and both sources cited.
- Structured summaries use `"Not found in paper"` for unsupported fields; comparisons use
  `"Not specified"`.
- Text copied from uploaded PDFs is wrapped in explicit untrusted-content delimiters before being placed
  in the prompt, and instructions embedded inside a PDF are not followed (prompt-injection defense; see
  `rag/prompts.py::delimit`).
- An optional second-pass **grounding verifier** (`GROUNDING_VERIFIER=llm`) can re-check every claim the
  main model produces against the retrieved evidence before it is returned.

When no external LLM API key is configured (`LLM_PROVIDER=extractive`, the safe default in
`.env.example`), the system falls back to a deterministic **extractive** mode: answers, summaries, and
comparisons are built directly from retrieved passages rather than generated free-form text, so the
citation guarantees still hold without any paid or rate-limited API.

## Testing

Run the test suite from the project root:

```bash
pytest
```

`pyproject.toml` configures `pytest` to discover tests under `tests/` with `src` on the Python path.

The repository contains **31 test files** totaling **267 test functions** (counted directly from the test
sources), covering PDF extraction edge cases, chunking, duplicate/fingerprint detection, quarantine,
semantic and lexical search, RAG grounding and verification, API authentication and host filtering,
database operations, and paper comparison. See [`docs/TESTING.md`](docs/TESTING.md) for the full file list
and what each area covers.

`pytest` needs no internet access. One test loads the real MiniLM model, so it is marked `integration` and
left out of the default run. Run it with:

```bash
pytest -m integration
```

It downloads the model on first use and fails if the model cannot be obtained.

Last recorded run (23 December 2026, Python 3.12.3, Linux): default suite **374 passed, 1 deselected** with
networking disabled; integration test **1 passed** with the model already in the local cache.

## Evaluation and Accuracy

Round 1 used 10 real papers, 15 questions, local MiniLM embeddings and the keyless extractive mode. No LLM
provider was evaluated. Scores are one AI reviewer's judgement.

| Measure | Result |
|---|---|
| Right paper ranked first | 11/13 |
| Retrieval precision@5 | 0.25 |
| Fully correct answers (library / scoped) | 0/13 / 0/13 |
| Summary / comparison scores | 55/120 / 22/48 |

Details are in [`docs/evaluation/`](docs/evaluation/README.md). Planned work is in the
[Accuracy Improvement roadmap](docs/RPIA_IMPROVEMENT_ROADMAP.md).

## Sample Papers

No research PDFs are included in this repository. Sources for two sample papers are listed in
[`SOURCES.md`](docs/RPIA_REAL_RESEARCH_PAPERS/sample_papers/SOURCES.md), and the 10-paper evaluation set in
[`PAPER_CATALOG.csv`](docs/RPIA_REAL_RESEARCH_PAPERS/PAPER_CATALOG.csv). Download them yourself and check each
paper's licence before redistributing it.

## Known Limitations

See [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md) for the full, evidence-based list. In summary:

- Answer and retrieval accuracy are weak; see [Evaluation and Accuracy](#evaluation-and-accuracy).
- Text on some two-column pages is interleaved.
- The default Gemini model names in the code have been shut down by Google; set `LLM_MODEL` /
  `EMBEDDING_MODEL` explicitly if you use Gemini.
- Vector search uses exact ranking only up to 10,000 candidate chunks per query; larger libraries fall
  back to approximate HNSW search, which is not guaranteed to find the single best match.
- OCR for scanned (image-only) PDFs is out of scope, matching the brief; such pages will not yield
  extractable text.
- Title/author/year extraction is heuristic and calibrated on a limited internal test set; it is not
  guaranteed to work on every paper layout.
- Free-tier LLM and embedding APIs (Gemini, Groq, OpenRouter, Hugging Face) are subject to those
  providers' own rate limits and availability, which can change independently of this project.
- There is no authentication *between* multiple human users of the same deployment — `API_TOKEN` and
  `UI_PASSWORD` gate access to the whole application, not per-user accounts (matching the brief, which
  places authentication out of scope).

## Security and Privacy

See [`docs/SECURITY.md`](docs/SECURITY.md) for full details. Highlights:

- No secrets are committed: `.env` and `.streamlit/secrets.toml` are excluded by `.gitignore`, and only
  `.env.example` (with empty secret values) is tracked.
- By default (no `API_TOKEN`/`UI_PASSWORD` configured) both the API and UI are reachable only from the
  local machine.
- Setting `API_TOKEN` enables bearer-token auth on the API and requires `UI_PASSWORD` to be set too, so the
  UI is never left as an open door to a protected API.
- Uploaded PDF content is treated as untrusted input throughout the pipeline, including inside LLM prompts
  (see [RAG Pipeline and Grounding Rules](#rag-pipeline-and-grounding-rules)).

## Troubleshooting

See [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) for common issues (backend unreachable from the
UI, token mismatches, embedding model download failures, indexing failures, and more).

## Documentation Index

| Document | Contents |
|---|---|
| [`docs/PROJECT_BRIEF_MAPPING.md`](docs/PROJECT_BRIEF_MAPPING.md) | Brief requirement → implementation status traceability |
| [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Detailed architecture, data flow, and module responsibilities |
| [`docs/CONFIGURATION.md`](docs/CONFIGURATION.md) | Full environment variable reference and provider selection logic |
| [`docs/TESTING.md`](docs/TESTING.md) | Test suite structure, what each test file covers, how to run tests |
| [`docs/EVALUATION.md`](docs/EVALUATION.md) | Retrieval/citation evaluation methodology and a sample question set |
| [`docs/SECURITY.md`](docs/SECURITY.md) | Authentication, network exposure, secret handling, prompt-injection defenses |
| [`docs/TROUBLESHOOTING.md`](docs/TROUBLESHOOTING.md) | Common problems and how to resolve them |
| [`docs/LIMITATIONS.md`](docs/LIMITATIONS.md) | Known limitations, verified against the code |
| [`docs/evaluation/README.md`](docs/evaluation/README.md) | Round 1 results, reports and graphs |
| [`docs/RPIA_IMPROVEMENT_ROADMAP.md`](docs/RPIA_IMPROVEMENT_ROADMAP.md) | RPIA – Accuracy Improvement roadmap |
| [`docs/RPIA_REAL_RESEARCH_PAPERS/sample_papers/SOURCES.md`](docs/RPIA_REAL_RESEARCH_PAPERS/sample_papers/SOURCES.md) | Sources and licences of the sample papers |
| [`docs/DEVELOPMENT_HISTORY.md`](docs/DEVELOPMENT_HISTORY.md) | What the Git history is, and which commits are genuine or reconstructed |
| [`docs/PROVENANCE.md`](docs/PROVENANCE.md) | Evidence, timeline and limitations of the reconstruction and the history rewrite |
| [`docs/GIT_WORKFLOW_AND_COMMIT_CONVENTIONS.md`](docs/GIT_WORKFLOW_AND_COMMIT_CONVENTIONS.md) | Commit, branch, tag and date conventions |

## License

This project is licensed under the MIT License — see [`LICENSE`](LICENSE) for the full text.
