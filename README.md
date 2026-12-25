# Research Paper Intelligence Assistant (RPIA)

![Research Paper Intelligence Assistant: local question answering over your PDF library with page citations](docs/evidence/hero_banner.svg)

RPIA is a local assistant for a personal library of academic papers. Upload PDFs, search them in natural language,
ask questions answered from retrieved passages with page citations, generate structured summaries, and compare
papers. It was built to the brief of *AI/ML Internship Project 3*. The brief itself is not in this repository.

> **Submission status: NOT READY TO SUBMIT** (round 5). The application runs end to end and its 414 offline tests
> pass. Two core behaviours fail on the evidence: the answer gate does not refuse several unanswerable questions, and
> cross-paper retrieval missed the gold paper in both fresh multi-paper cases. Answer correctness, summary accuracy and
> comparison accuracy have not been measured against human-verified ground truth. See
> [`docs/SUBMISSION_READINESS.md`](docs/SUBMISSION_READINESS.md) for every item and its evidence.

## Features

- Upload up to 20 PDFs per request, with duplicate detection, retry, removal and a quarantine for rejected files.
- Title, author and year extraction, recording where each value came from.
- Semantic search over the whole library or chosen papers, with an optional year filter.
- Question answering with `[Paper Title, p. N]` citations and an explicit insufficient-evidence result.
- Six-field structured summaries and six-dimension comparisons of two or more papers.
- Configurable embeddings (`local`, `gemini`, `hash`) and language models (`gemini`, `groq`, `openrouter`,
  `huggingface`, `extractive`). The default in `.env.example` (`extractive`) needs no API key.
- Optional API token, UI password, host allow-list and a second-model claim check.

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
pytest                   # offline suite: 426 passed, 2 expected xfails (round 6)
pytest -m integration    # real local embedding model; downloads it on first use: 1 passed
```

## Evaluation (round 6)

Measured on the ten original research papers (217 pages). Charts are in `docs/evidence/visualizations/`.

![Evaluation dashboard](docs/evidence/visualizations/00_Consolidated_Evaluation_Dashboard.png)

| Feature | Tests | Correct | Incorrect | % | Method | Data / type |
|---|---|---|---|---|---|---|
| PDF text extraction | 217 pages | 217 yield text | 0 | 100 | non-empty text per page (not reading-order correctness) | ten papers |
| Retrieval Hit@5 (local) | 22 queries | 22 | 0 | 100 | gold paper in top 5 | Round 6 frozen set |
| Cross-paper | 6 | 6 (Round 5 code: 2) | 0 | 100 | all gold papers cited | Round 6 frozen set |
| RAG answers, single-paper | 16 | 12 (Round 5 code: 12) | 4 | 75 | keyword present and gold paper cited; **answer correctness NOT MEASURED** | Round 6 frozen set |
| Unanswerable refusal | 10 | 8 (Round 5 code: 6) | 2 | 80 | refusal flag | Round 6 frozen set |
| Citation excerpts, QA | 91 | 90 | 1 | 98.9 | verbatim on cited page; **factual support NOT MEASURED** | Round 6 frozen set |
| Citation excerpts, summary and comparison | 91 | 91 | 0 | 100 | verbatim on cited page | ten papers |
| Summary fields filled | 60 | 57 | 3 | 95 | structure only; **factual accuracy NOT MEASURED** | ten papers |
| Comparison cells filled | 36 | 34 | 2 | 94.4 | structure only; **comparison accuracy NOT MEASURED** | 3 comparisons |
| API | 10 uploads plus live /health, /search, /qa, summary and compare calls | all succeeded | 0 | n/a | smoke run and offline suite | development |
| Streamlit | 8 screenshot workflows | 8 rendered | 0 logged errors | n/a | Playwright capture | development |

The 32-case set is author-written, not blind and not human-verified. Automatic checks are not correctness measures.
Details and failures: [`docs/TESTING_AND_EVALUATION.md`](docs/TESTING_AND_EVALUATION.md) and
[`docs/SUBMISSION_READINESS.md`](docs/SUBMISSION_READINESS.md).

## Project structure

```text
src/research_assistant/   core, database, documents, chunking, search, rag, api, ui
tests/                    test modules and fixtures
scripts/                  evaluation runners, chart and verification scripts
docs/                     documentation, evaluation datasets and results, evidence
docs/evaluation/          datasets/ (frozen inputs), results/ (measured outputs), reports/ (protocols)
docs/evidence/            screenshots/ and visualizations/ (current)
archive/                  superseded material, not tracked in Git (kept on disk and in the release ZIP)
.env.example  pyproject.toml  requirements.txt
```

## Documentation

| Document | Contents |
|---|---|
| [Submission readiness](docs/SUBMISSION_READINESS.md) | Status of each item, recommendation, what would change it |
| [Architecture](docs/ARCHITECTURE.md) | Design, data flow, storage, API reference, security |
| [User guide](docs/USER_GUIDE.md) | Interface, configuration, troubleshooting |
| [Testing and evaluation](docs/TESTING_AND_EVALUATION.md) | Tests, evaluation rounds, datasets, limitations |
| [Project history](docs/PROJECT_HISTORY.md) | Git history and its caveats, brief coverage |

## Limitations

- Extractive answers are passages copied from the papers, not synthesised answers.
- The answer gate refuses too few unanswerable questions (see round 5 in the evaluation document).
- Two side-by-side tables are merged in reading order, and one title is missing a space.
- Results come from one machine and one local embedding model. No human-verified judgements exist.

## License

[MIT](LICENSE). Research PDFs belong to their authors and publishers and are not covered by this licence; Git
ignores them (`*.pdf` in `.gitignore`).
