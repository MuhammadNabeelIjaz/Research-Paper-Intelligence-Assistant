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
pytest                   # offline suite: 414 passed, 1 expected xfail (round 5)
pytest -m integration    # real local embedding model; downloads it on first use: 1 passed
```

## Evaluation (round 5)

Everything measured is on the ten original research papers (217 pages). Figures are in
`docs/evidence/visualizations/`, one group per feature (A–F) and a consolidated dashboard (`00`).

| Feature | Measured result | Not measured |
|---|---|---|
| PDF processing | Text from all 217 pages; 27 pages flagged for reading-order review, 2 of them real side-by-side table merges | Extraction correctness across all pages |
| Semantic search | Library Hit@5 0.92, MRR 0.88 (13 dev questions); scoped to gold papers 1.00 | Human relevance judgements; cross-paper retrieval (0 of 2 fresh multi-paper cases) |
| RAG Q&A | Gold paper cited on 10 of 13 dev questions and 6 of 8 holdout answerable questions; unanswerable refused on 4 of 8 holdout and 4 of 7 fresh | Answer correctness and faithfulness |
| Structured summaries | 91 of 96 fields filled; 57 of 57 summary citations exact on the cited page (round 4) | Factual accuracy and coverage |
| Multi-paper comparison | 18 of 18 rows cover exactly the requested papers; 34 of 34 comparison citations exact | Comparison accuracy |

Keyword presence and verbatim citation checks are automatic proxies, not correctness measures. The 16-question
holdout has been used once and is spent. Full method, numbers and limitations are in
[`docs/TESTING_AND_EVALUATION.md`](docs/TESTING_AND_EVALUATION.md).

## Project structure

```text
src/research_assistant/   core, database, documents, chunking, search, rag, api, ui
tests/                    test modules and fixtures
scripts/                  evaluation runners, chart and verification scripts
docs/                     documentation, evaluation datasets and results, evidence
docs/evaluation/          datasets/ (frozen inputs), results/ (measured outputs), reports/ (protocols)
docs/evidence/            screenshots/ and visualizations/ (current)
archive/                  superseded rounds 1–4 material, with inventory (ARCHIVE_INVENTORY.csv)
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
