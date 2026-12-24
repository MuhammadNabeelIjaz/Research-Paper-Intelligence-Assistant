# Research Paper Intelligence Assistant (RPIA)

> **Round 4 evaluation:** see the [consolidated dashboard](docs/evaluation/graphs/00_Consolidated_Evaluation_Dashboard.png) and the round-4 section of [testing and evaluation](docs/TESTING_AND_EVALUATION.md). Measured results are on development questions plus one run of a frozen 16-question holdout, which is now spent. Answer correctness and citation support are not measured (no human judgements).

RPIA is a local research assistant for a personal library of academic papers. Upload PDFs, search them in natural
language, ask questions answered from retrieved passages with page citations, generate structured summaries and
compare papers. It was built to the brief of *AI/ML Internship Project 3* (the brief is not included here).

> **Status: version 0.1.0.** The application works end to end and its offline tests pass. **Answer quality is weak**
> in the only evaluated configuration (keyless extractive mode): 0 of 13 answerable questions were fully correct.
> See [evaluation results](docs/TESTING_AND_EVALUATION.md#evaluation-round-1). The round-2 fixes on branch
> `fix/rpia-quality-improvements` (column order, answer budget, citations, stemming, cross-paper ordering, Gemini defaults)
> are automated-tested and smoke-checked only; they have **not** been re-judged. See
> [round 2](docs/TESTING_AND_EVALUATION.md#round-2-checks-branch-fixrpia-quality-improvements-24-december-2026).

## Problem and objectives

Finding a method, dataset or number across many papers means opening each PDF, and a general chat assistant does not
show what a paper actually says. RPIA ties answers to the uploaded papers. Its objectives are to ingest a PDF library,
search it, answer only from retrieved passages with citations, summarise and compare papers, run locally without a
mandatory paid service, and report its weaknesses.

## Features

- Upload up to 20 PDFs per request, with duplicate detection, retry, removal and quarantine of rejected files.
- Title, author and year extraction, each recording where the value came from.
- Semantic search over the whole library or selected papers, with an optional year filter.
- Question answering with `[Paper Title, p. N]` citations and an explicit insufficient-evidence result.
- Six-field structured summaries and six-dimension multi-paper comparisons.
- Configurable embeddings (`local`, `gemini`, `hash`) and language models (`gemini`, `groq`, `openrouter`,
  `huggingface`, `extractive`). The default in `.env.example` needs no API key.
- Optional API token, UI password, host allow-list and second-model claim check.

## Architecture

```mermaid
flowchart LR
    U[Browser] --> UI[Streamlit UI]
    UI -- HTTP --> API[FastAPI backend]
    API --> DOC[PDF extraction<br/>PyMuPDF]
    DOC --> SQL[(SQLite)]
    DOC --> FS[(PDF files and quarantine)]
    DOC --> CHK[Chunking] --> SRCH[Search]
    API --> SRCH
    API --> RAG[Q&A, summaries,<br/>comparison]
    SRCH --> CDB[(ChromaDB)]
    RAG --> SRCH
    RAG --> LLM[LLM provider or<br/>extractive fallback]
```

**Stack:** Python 3.11+, FastAPI, Uvicorn, Streamlit, PyMuPDF, ChromaDB, SQLite, python-dotenv, pytest.

## Installation

```bash
git clone https://github.com/MuhammadNabeelIjaz/Research-Paper-Intelligence-Assistant.git
cd Research-Paper-Intelligence-Assistant
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env               # optional
```

The editable install is required: `requirements.txt` alone does not install the `research_assistant` package. The
local embedding model is downloaded once on first use, which needs internet access.

## Running

Use two terminals in the project root.

```bash
uvicorn research_assistant.api.app:get_default_app --factory --host 127.0.0.1 --port 8000
```

```bash
streamlit run src/research_assistant/ui/app.py
```

The interface is at `http://localhost:8501` and the API reference at `http://127.0.0.1:8000/docs`.

## Testing

```bash
pytest                   # offline suite
pytest -m integration    # real embedding model; downloads it on first use
```

## Project structure

```text
src/research_assistant/   core, database, documents, chunking, search, rag, api, ui
tests/                    test modules and fixtures
docs/                     four documents, evaluation graphs and CSVs, screenshots, paper catalogue
.env.example  pyproject.toml  requirements.txt
```

## Documentation

| Document | Contents |
|---|---|
| [Architecture](docs/ARCHITECTURE.md) | Design, data flow, storage, API reference, security |
| [User guide](docs/USER_GUIDE.md) | Interface, configuration, troubleshooting |
| [Testing and evaluation](docs/TESTING_AND_EVALUATION.md) | Tests, metrics, dataset, limitations, roadmap |
| [Project history](docs/PROJECT_HISTORY.md) | Git history and its caveats, brief coverage, conventions |

## License

[MIT](LICENSE). Research PDFs belong to their authors and publishers and are not covered by this licence; Git
ignores them.
