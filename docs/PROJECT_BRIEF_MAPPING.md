# Project Brief Requirement Mapping

This document maps every functional requirement in
[`AI_ML_Intern_Project_3_Research_Paper_Assistant.pdf`](AI_ML_Intern_Project_3_Research_Paper_Assistant.pdf)
to its implementation in the codebase. Status is based on reading the source directly; nothing here is
assumed.

Status legend: **Implemented** (verified in code), **Partially implemented** (present but with a caveat),
**Unverified** (present in code but behavior not executed/confirmed during this review), **Not
implemented**.

## A. PDF upload and library

| Requirement | Status | Evidence |
|---|---|---|
| Upload multiple PDFs and display them in a library | Implemented | `POST /documents/upload` (up to 20 files/request), `GET /documents`; Streamlit "Library" tab (`ui/app.py`) |
| Preserve filename and page number; capture title/authors/year/section headings | Implemented | `documents/processor.py` (extraction), `documents/metadata.py` (title/author/year with provenance), `chunking/chunker.py` (page + section tagging) |
| Remove a paper or retry failed extraction | Implemented | `DELETE /documents/{id}`, `POST /documents/{id}/retry` |

## B. Processing and indexing

| Requirement | Status | Evidence |
|---|---|---|
| Clean extracted text, retain page/section metadata | Implemented | `documents/processor.py`, `chunking/chunker.py` |
| Overlapping chunks tagged with paper ID, page, section | Implemented | `chunking/models.py` (`DocumentChunk` has `page_start`, `page_end`, `section`), `chunking/chunker.py` |
| Embeddings stored in ChromaDB or FAISS | Implemented (ChromaDB only) | `search/vector_store.py` uses `chromadb.PersistentClient`. **FAISS is not used** — this is a deliberate single-backend choice, not a gap, since the brief allows either. |
| Detect duplicate uploads | Implemented | `documents/fingerprint.py`, duplicate handling in `documents/service.py::upload_pdf` (content-hash and near-duplicate-title checks) |

## C. Semantic search

| Requirement | Status | Evidence |
|---|---|---|
| Natural-language search across all papers | Implemented | `POST /search`, `search/service.py::search_with_diagnostics` |
| Show excerpts with paper title and page number | Implemented | `search/models.py::SearchResult`, Streamlit "Search" tab |
| Filter by selected papers | Implemented | `document_ids` parameter on `/search`, `/qa`, `/compare` |
| Year filtering (optional) | Implemented | `year` parameter on `/search`; documents without a known year are excluded with an explicit warning rather than silently dropped |

## D. RAG question answering

| Requirement | Status | Evidence |
|---|---|---|
| Ask about one paper or the whole library | Implemented | `POST /qa` with optional `document_ids` |
| Retrieve passages and supply them as LLM context | Implemented | `rag/service.py::answer_question`, `rag/prompts.py::QA_SYSTEM_PROMPT` |
| Answer using supplied evidence only; say when evidence is insufficient | Implemented | `QA_SYSTEM_PROMPT` rule 4 (`INSUFFICIENT_EVIDENCE` marker), `has_sufficient_evidence` field on the response |
| Citations identify paper and page; never fabricated | Implemented | `rag/evidence.py`, citation construction in `rag/service.py`; extractive fallback mode builds citations directly from retrieved chunks rather than free-form generation |

## E. Structured summaries

| Requirement | Status | Evidence |
|---|---|---|
| Summarize problem, objective, method, dataset, findings, limitations | Implemented | `POST /summaries/{id}`, `rag/prompts.py::SUMMARY_SYSTEM_PROMPT`, `rag/service.py::summarize_paper` |
| Mark unavailable information as "Not found in paper" | Implemented | `SUMMARY_SYSTEM_PROMPT` rule; same literal string used in the extractive fallback (`rag/service.py::_extractive_summary`) |
| Show supporting excerpts/citations per field | Implemented | `StructuredSummaryResponse.citations` is a per-field citation list (`api/schemas.py`) |

## F. Multi-paper comparison

| Requirement | Status | Evidence |
|---|---|---|
| Select at least two papers for comparison | Implemented | `POST /compare` validates `document_ids` has at least two entries (`rag/exceptions.py::InsufficientPapersError`) |
| Compare objectives, methods, datasets, metrics, findings, limitations | Implemented | `rag/prompts.py::COMPARISON_SYSTEM_PROMPT` fixes these six dimensions |
| Comparison table with a citation per paper-specific point | Implemented | `ComparisonRowResponse.citations_by_paper` (`api/schemas.py`) |
| Use "Not specified" for unreported details | Implemented | `COMPARISON_SYSTEM_PROMPT` rule |

## 4. Grounding and Citation Rules

| Rule | Status | Evidence |
|---|---|---|
| Every factual claim supported by retrieved passages | Implemented | Enforced via system prompts; optional second-pass verifier (`rag/verifier.py::LLMClaimVerifier`, `GROUNDING_VERIFIER=llm`) re-checks claims against evidence |
| Citations identify source paper and page; excerpts where possible | Implemented | Citation objects always carry paper + page; excerpt extraction in `rag/service.py` |
| No invented authors, dates, datasets, metrics, quotations, page references | Implemented | Prompt rules + extractive fallback mode, which cannot invent text because it only reassembles retrieved passages |
| Disagreements explained with both sources cited | Implemented | `COMPARISON_SYSTEM_PROMPT` "conflicts"/"disagreements" fields; `rag/service.py::_disagreement_warnings` for Q&A |
| Distinguish explicit author statements from the assistant's interpretation | Partially implemented | Enforced at the prompt level for the real-LLM providers; not independently machine-verified |
| Missing/weak evidence stated clearly | Implemented | `INSUFFICIENT_EVIDENCE` marker, `has_sufficient_evidence` flag, `warnings` lists on search/QA responses |

## 5. Suggested Technology Stack

| Suggestion | What was actually used |
|---|---|
| FastAPI or Flask | **FastAPI** (`api/app.py`) |
| PyMuPDF or pdfplumber | **PyMuPDF** (`pymupdf` in `requirements.txt`; `documents/processor.py` imports `fitz`) |
| Sentence Transformers or an embedding API | **ChromaDB's default ONNX MiniLM function** (local, no key) by default, with **Gemini** embeddings and a **deterministic hash** embedding as configurable alternatives (`search/embeddings.py`) |
| ChromaDB or FAISS | **ChromaDB** (`search/vector_store.py`); FAISS is not used |
| A free-tier LLM API | **Gemini, Groq, OpenRouter, or Hugging Face**, selectable via `LLM_PROVIDER`, plus a keyless **extractive** fallback that needs no API at all (`rag/llm.py`) |
| Streamlit or Gradio | **Streamlit** (`ui/app.py`) |
| SQLite or local JSON/CSV | **SQLite** (`database/connection.py`) |
| Keep API keys in environment variables, out of Git | Implemented — `.env` is git-ignored, only `.env.example` (no real secrets) is tracked; `LLM_API_KEY` is never logged |
| Helper functions so providers can be switched easily | Implemented — `create_embedding_provider()` and `create_llm_provider()` factory functions |

## 7. Implementation Phases

| Phase | Status |
|---|---|
| 1 — Document library | Implemented |
| 2 — Searchable knowledge base | Implemented |
| 3 — Grounded Q&A | Implemented |
| 4 — Structured summaries | Implemented |
| 5 — Paper comparison | Implemented |
| 6 — Quality and usability | Partially verifiable — extensive error handling exists in code (see `docs/TROUBLESHOOTING.md`, `docs/LIMITATIONS.md`); edge-case *test coverage* exists (see `docs/TESTING.md`) but this review did not execute the suite |
| 7 — Final demo and report | **Not present in the uploaded archive** — no final report, architecture write-up, or demo recording was found alongside the source code reviewed here |

## 8. Testing and Evaluation

| Requirement | Status | Evidence |
|---|---|---|
| Single-paper question check | Covered by test design | `tests/test_rag_service.py`, `tests/test_evidence_grounding.py` — not executed in this review |
| Cross-paper question check | Covered by test design | `tests/test_paper_comparison_and_synthesis.py` |
| Unanswerable question check | Covered by test design | `tests/test_evidence_grounding.py`, `tests/test_llm_grounding_and_verification.py` |
| Conflicting findings check | Covered by test design | `tests/test_paper_comparison_and_synthesis.py` |
| Metadata gaps check | Covered by test design | `tests/test_document_evidence_and_metadata.py` |
| Retrieval check (10–20 questions, manually judged) | **Not found** | No such question set or notes exist in the uploaded archive |
| Citation check (manual sample verification) | **Not found** | No such notes exist in the uploaded archive |

A starter 10–20 question evaluation set has been added at [`docs/EVALUATION.md`](EVALUATION.md) to close
this gap going forward; it has not yet been run against a live deployment as part of this documentation
pass.

## 9. Deliverables

| Deliverable | Status |
|---|---|
| Source code in a Git repository | Unverified from this archive — the uploaded project is a file tree, not a live Git repository (no `.git/` directory present); whether it is committed to Git elsewhere is outside this review's visibility |
| README with installation, environment variables, run instructions | Implemented by this documentation pass (this file and the root `README.md`) |
| Dependency file and sample environment file without real secrets | Implemented — `requirements.txt`, `.env.example` |
| Sample public research PDFs with source/license info | Implemented — `docs/sample_papers/` |
| Working PDF ingestion, semantic search, cited RAG Q&A, structured summaries | Implemented |
| Cross-paper comparison for at least two papers | Implemented |
| 10–20 question test set with retrieval/citation notes | **Not found** in the archive; starter set added in `docs/EVALUATION.md` (not yet executed) |
| Final report (architecture, providers, chunking, limitations, future work) | **Not found** in the archive. `docs/ARCHITECTURE.md`, `docs/LIMITATIONS.md`, and this mapping document now cover most of that ground, but a dedicated final report was not present to preserve or update |
| Screen-recorded demo or live walkthrough | **Not found** in the archive |

## 11. Out of Scope (per brief) — confirmed absent, as expected

LLM fine-tuning, autonomous research agents, web-wide crawling, reference-manager integrations, OCR for
scanned papers, multi-user authentication, cloud deployment, and production-scale infrastructure are all
correctly absent from the codebase, consistent with the brief.

## 12. Optional Stretch Goals

| Stretch goal | Status | Evidence |
|---|---|---|
| Export summaries/comparison to PDF or CSV | Not implemented | No export endpoint or UI control found |
| Hybrid keyword + semantic retrieval | Partially implemented | A lexical "shared content word" filter (`search/service.py::sharing_words`) is applied only when using the keyless `hash` embedding provider, to compensate for its weaker semantics; it is not a general-purpose hybrid ranker layered on top of real embeddings |
| Reranking step | Not implemented as a separate stage, but partially addressed | `rag/service.py` includes a candidate-ordering helper (similarity plus rare-term overlap) used when selecting evidence for an answer — a lightweight in-process reranking signal, not a standalone configurable reranker |
| Source-coverage indicator for answer claims | Partially implemented | `has_sufficient_evidence` and `warnings` fields approximate this at the whole-answer level; there is no per-claim coverage score |
| Evaluation page to compare retrieval settings | Not implemented | No such UI or endpoint found |

This document should be updated whenever a feature's implementation status changes.
