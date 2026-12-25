# Project history

Facts below were checked with Git in this package. The live GitHub remote was not contacted.

## Current repository state (25 December 2026)

- `main` is the only local branch. It contains the 53 earlier `main` commits, the 33 revision commits, the merge
  `aa93ea7`, and later documentation commits. Tag `v0.1.0` is kept.
- `pre-reconstruction-main` and `refs/archive/dangling-v0.1.0` were permanently removed from this copy at the owner's
  request. Their commits (including `80482da`, `b99bbf4` and `b718900`) are no longer in this repository.
- The branches `completed/baseline`, `fix/rpia-quality-improvements`, `fix/rpia-continuous-quality-improvement` and
  `integrate/rpia-completed` were deleted as names only. Their commits are all in `main`. Later sections and other
  documents mention these names as dated records.

## Read this first

- The commit history was **reconstructed from the finished project** with AI assistance on 23 December 2026 (UTC). It
  is not a record of the original development, and the original local commits are not available.
- **`main` carries planned dates** (14 to 22 December 2026, round times) on its first 43 commits. These were set by an
  unapproved `filter-branch` rewrite and must not be presented as development dates.
- A side branch, `pre-reconstruction-main`, **held the creation times** of the reconstruction. Despite its name it was
  not pre-reconstruction work. Its 52 commits had the same file trees, in the same order, as the first 52 commits of
  `main`. It has been removed, so those creation times can no longer be checked in this repository.
- The one commit treated as genuine is the GitHub-created initial commit (14 December, 15:42 +05:00). It is `6b7abab`
  on `main`; its signed copy `80482da` was removed with the side branch.

## Key references

| Item | Value |
|---|---|
| `main` before the documentation commits | 52 commits ending at `c1b1925` 14 merges |
| `pre-reconstruction-main` (removed) | was 52 commits ending at `b718900` |
| Tag `v0.1.0` | object `bc58556`, commit `2a28f5a` |
| `refs/archive/dangling-v0.1.0` (removed) | was object `6043340`, commit `b99bbf4` (same tree `8fee218` as `2a28f5a`) |
| Remote | `https://github.com/MuhammadNabeelIjaz/Research-Paper-Intelligence-Assistant.git` |

On 25 December 2026 a read-only check showed the public `main` at `b62fc5c`, the same as `origin/main` here. An
earlier packaging note had recorded `80482da`.

## Revision on branch `fix/rpia-quality-improvements` (24 December 2026)

- The owner's GitHub repository could not be attached to the working session, so the Git history above was not available
  to the revision. The revision was made on a local copy of the submitted ZIP. Its first commit, `chore: import project ZIP
  as baseline (no original Git history available)`, is an import of the package, not a record of development.
- That local repository has a `main` branch with the baseline commit and a branch `fix/rpia-quality-improvements` with the
  revision commit. The local repository's signing setting was turned off for that repository only, so the commits are
  not signed.
- Nothing was pushed or merged, and no history was rewritten. The owner's `main` and the reconstructed history described
  above were not changed, because they are not in this package.
- The commit timestamps are the real times of the work, not planned or reconstructed dates.
- A later continuation request asked for a measured improvement loop on branch
  `fix/rpia-continuous-quality-improvement`, created from the revision branch. That loop is blocked by missing research
  papers, human-verified ground truth and a language-model key; see the continuous improvement log in
  [testing and evaluation](TESTING_AND_EVALUATION.md#continuous-improvement-log-branch-fixrpia-continuous-quality-improvement).

## How the history was produced

1. 42 commits (`c598147` to `b99bbf4`) were created from 00:51 to 02:28 UTC on 23 December, and `v0.1.0` was tagged.
2. Two rewrites at about 03:44 and 03:54 UTC replaced hashes and set planned dates, and the tag was moved twice. This
   broke the project's own rules.
3. A cleanup rebuilt the history with creation times, and documentation, evaluation and test commits followed.
4. The repository as supplied had the planned-date line as `main` and the creation-time line as a side branch. How it
   came to be arranged this way is not recorded. The side branch has since been removed.

The tag annotation says original and reconstructed code gave identical results on the sample papers. The original code
is not here, so this **cannot be verified**. It also reports 371 passing tests and one blocked model test.

Earlier records cite rewrite logs, reflogs, `rpia_*` files and an `ARCHIVE_pre_cleanup/` folder as evidence. These were
not supplied and have not been reconstructed. A bundle named `rpia-session-7.bundle` is also absent. If original
commits are ever found, verify them with `git bundle verify`, restore into a new directory, keep the reconstruction as a
labelled branch and do not move published tags.

`Reconstructed: yes` marks 40 of the 52 commits on `main`. It is absent from the initial commit, two merges and the nine
documentation and test commits after the tag.

## Commit map

Dates are month-day in 2026. `main` times are +05:00.

| `main` | Stored date | Side branch | Stored date and zone | Subject |
|---|---|---|---|---|
| `6b7abab` | 12-14 15:42 | `80482da` | 12-14 15:42 +0500 | Initial commit |
| `49c3776` | 12-15 12:00 | `c598147` | 12-23 00:51 +0000 | chore: establish project foundation |
| `fed9c7d` | 12-15 12:15 | `c947309` | 12-23 00:52 +0000 | feat: add PDF upload and document management |
| `7ba5a03` | 12-15 12:30 | `47a0503` | 12-23 00:52 +0000 | feat: improve PDF text extraction and cleanup |
| `8fdb30f` | 12-15 12:45 | `89e8efc` | 12-23 00:52 +0000 | merge: document management and PDF extraction |
| `934e609` | 12-15 13:00 | `721ece1` | 12-23 00:59 +0000 | feat: add section-aware chunking and storage |
| `2f0eea3` | 12-15 14:00 | `d5466d0` | 12-23 00:59 +0000 | merge: section-aware chunking |
| `0e44254` | 12-15 15:00 | `3f1a62d` | 12-23 01:00 +0000 | feat: add embedding providers and vector store |
| `e5931f7` | 12-15 16:00 | `e3ae219` | 12-23 01:01 +0000 | feat: add semantic search across papers |
| `7f2cbd0` | 12-15 17:00 | `2fe95b9` | 12-23 01:01 +0000 | merge: embeddings, vector store and semantic search |
| `ae8319b` | 12-16 12:00 | `ed66a20` | 12-23 01:15 +0000 | feat: add LLM providers with extractive fallback |
| `a4b2044` | 12-16 12:15 | `88346dc` | 12-23 01:17 +0000 | feat: answer questions with page citations |
| `157cde4` | 12-16 12:30 | `6f14bbb` | 12-23 01:19 +0000 | merge: LLM providers and cited question answering |
| `9b45f5d` | 12-16 12:45 | `c33a39e` | 12-23 01:20 +0000 | feat: add structured paper summaries |
| `d47b38a` | 12-16 13:00 | `2f7397a` | 12-23 01:22 +0000 | feat: add multi-paper comparison |
| `af3863e` | 12-16 14:00 | `600d0b3` | 12-23 01:22 +0000 | merge: structured summaries and multi-paper comparison |
| `e109675` | 12-16 15:00 | `2e129ae` | 12-23 01:34 +0000 | feat: expose services through FastAPI |
| `c9e1275` | 12-16 16:00 | `65dc1dd` | 12-23 01:35 +0000 | feat: add Streamlit interface |
| `b45f3ff` | 12-16 17:00 | `cc92cdf` | 12-23 01:36 +0000 | merge: FastAPI backend and Streamlit interface |
| `ca111a0` | 12-17 12:00 | `02e9aa4` | 12-23 01:46 +0000 | fix: track schema version, ingestion warnings and index state |
| `dcc1575` | 12-17 12:08 | `5594c51` | 12-23 01:48 +0000 | fix: improve title, author and year extraction |
| `d44ecea` | 12-17 12:16 | `d26a9c5` | 12-23 01:50 +0000 | fix: detect duplicate and near-duplicate papers |
| `3f0fcf7` | 12-17 12:24 | `7377187` | 12-23 01:52 +0000 | fix: tighten evidence selection and disagreement reporting |
| `c1e3cb8` | 12-17 12:33 | `f13b180` | 12-23 01:52 +0000 | merge: ingestion quality, metadata, duplicates and evidence selection |
| `8d4f2a5` | 12-17 13:27 | `6cff5f3` | 12-23 01:54 +0000 | fix: preserve vectors on failed reindex and recover lost ones |
| `86a806b` | 12-17 14:20 | `d3c1000` | 12-23 01:54 +0000 | merge: index consistency and vector recovery |
| `f47bac7` | 12-17 15:13 | `58aa3f3` | 12-23 01:57 +0000 | fix: sanitize displayed text and protect requests |
| `ff4183c` | 12-17 16:07 | `cb466ec` | 12-23 02:02 +0000 | feat: add optional API and UI authentication |
| `2d44824` | 12-17 17:00 | `8ae2bdc` | 12-23 02:02 +0000 | merge: request protection, text sanitizing and authentication |
| `25fbb85` | 12-18 12:00 | `39bce18` | 12-23 02:13 +0000 | fix: handle columns, unreadable text and exact re-ranking |
| `424d797` | 12-18 12:08 | `922d153` | 12-23 02:13 +0000 | merge: extraction recall and exact re-ranking |
| `a9d3a76` | 12-18 12:16 | `a359cce` | 12-23 02:14 +0000 | fix: harden upload, health and error handling |
| `ddb4802` | 12-18 12:24 | `f37953e` | 12-23 02:14 +0000 | merge: upload, health and error hardening |
| `19f8bcd` | 12-18 12:33 | `f4f8369` | 12-23 02:16 +0000 | feat: add optional LLM claim verification |
| `291a8f1` | 12-18 13:27 | `7835d2b` | 12-23 02:16 +0000 | merge: optional LLM claim verification |
| `3a966f0` | 12-18 14:20 | `02e5df4` | 12-23 02:17 +0000 | fix: quarantine rejected files and limit hostile PDFs |
| `754ae6c` | 12-18 15:13 | `8a2f83e` | 12-23 02:17 +0000 | merge: quarantine and hostile-PDF limits |
| `ee2f658` | 12-18 16:07 | `ec031ba` | 12-23 02:19 +0000 | fix: improve refusals, summaries and comparisons |
| `338059e` | 12-18 17:00 | `68aa3ee` | 12-23 02:19 +0000 | merge: refusals, summaries and comparisons |
| `0d7f001` | 12-22 12:00 | `705e554` | 12-23 02:20 +0000 | fix: keep deletion and stored paths consistent and portable |
| `705697d` | 12-22 13:00 | `9352534` | 12-23 02:28 +0000 | docs: add user, architecture and testing documentation |
| `048319a` | 12-22 14:20 | `dc0f058` | 12-23 02:28 +0000 | docs: record dataset sources and reconstruction history |
| `2a28f5a` | 12-22 17:00 | `b99bbf4` | 12-23 02:28 +0000 | docs: add Git workflow and commit conventions |
| `ba7be58` | 12-23 09:43 | `253787f` | 12-23 04:43 +0000 | docs: add provenance record of the reconstructed history |
| `b5633ec` | 12-23 09:43 | `e4552f2` | 12-23 04:43 +0000 | docs: correct development history and workflow notes |
| `da492bd` | 12-23 09:48 | `4c290cf` | 12-23 04:48 +0000 | docs: update commit references after repository cleanup |
| `f124962` | 12-23 09:53 | `0f01c7f` | 12-23 04:53 +0000 | docs: correct statements about reconstructed commit dates |
| `5120db1` | 12-23 09:57 | `8b05fdb` | 12-23 04:57 +0000 | docs: state the commit count of the rebuilt history |
| `bdcd6ad` | 12-23 10:51 | `7fd57f5` | 12-23 05:51 +0000 | docs: add evaluation results and align documentation with the code |
| `bfa0333` | 12-23 10:51 | `d984eba` | 12-23 05:51 +0000 | chore: ignore research PDFs and update the package description |
| `ae30a51` | 12-23 11:03 | `29b3ab8` | 12-23 06:03 +0000 | test: run the real-model embedding test as an explicit integration test |
| `c1b1925` | 12-23 11:03 | `b718900` | 12-23 06:03 +0000 | docs: add application screenshots and record the latest test results |

Later commits on `main` are documentation changes; see `git log c1b1925..main`.

## Coverage of the project brief

Status legend: **Implemented** (verified in code), **Partially implemented** (present but with a caveat),
**Unverified** (present in code but behavior not executed/confirmed during this review), **Not
implemented**.

### A. PDF upload and library

| Requirement | Status | Evidence |
|---|---|---|
| Upload multiple PDFs and display them in a library | Implemented | `POST /documents/upload` (up to 20 files/request), `GET /documents`; Streamlit "Library" tab (`ui/app.py`) |
| Preserve filename and page number; capture title/authors/year/section headings | Implemented | `documents/processor.py` (extraction), `documents/metadata.py` (title/author/year with provenance), `chunking/chunker.py` (page + section tagging) |
| Remove a paper or retry failed extraction | Implemented | `DELETE /documents/{id}`, `POST /documents/{id}/retry` |

### B. Processing and indexing

| Requirement | Status | Evidence |
|---|---|---|
| Clean extracted text, retain page/section metadata | Implemented | `documents/processor.py`, `chunking/chunker.py` |
| Overlapping chunks tagged with paper ID, page, section | Implemented | `chunking/models.py` (`DocumentChunk` has `page_start`, `page_end`, `section`), `chunking/chunker.py` |
| Embeddings stored in ChromaDB or FAISS | Implemented (ChromaDB only) | `search/vector_store.py` uses `chromadb.PersistentClient`. **FAISS is not used** — this is a deliberate single-backend choice, not a gap, since the brief allows either. |
| Detect duplicate uploads | Implemented | `documents/fingerprint.py`, duplicate handling in `documents/service.py::upload_pdf` (content-hash and near-duplicate-title checks) |

### C. Semantic search

| Requirement | Status | Evidence |
|---|---|---|
| Natural-language search across all papers | Implemented | `POST /search`, `search/service.py::search_with_diagnostics` |
| Show excerpts with paper title and page number | Implemented | `search/models.py::SearchResult`, Streamlit "Search" tab |
| Filter by selected papers | Implemented | `document_ids` parameter on `/search`, `/qa`, `/compare` |
| Year filtering (optional) | Implemented | `year` parameter on `/search`; documents without a known year are excluded with an explicit warning rather than silently dropped |

### D. RAG question answering

| Requirement | Status | Evidence |
|---|---|---|
| Ask about one paper or the whole library | Implemented | `POST /qa` with optional `document_ids` |
| Retrieve passages and supply them as LLM context | Implemented | `rag/service.py::answer_question`, `rag/prompts.py::QA_SYSTEM_PROMPT` |
| Answer using supplied evidence only; say when evidence is insufficient | Implemented | `QA_SYSTEM_PROMPT` rule 4 (`INSUFFICIENT_EVIDENCE` marker), `has_sufficient_evidence` field on the response |
| Citations identify paper and page; never fabricated | Implemented | `rag/evidence.py`, citation construction in `rag/service.py`; extractive fallback mode builds citations directly from retrieved chunks rather than free-form generation |

### E. Structured summaries

| Requirement | Status | Evidence |
|---|---|---|
| Summarize problem, objective, method, dataset, findings, limitations | Implemented | `POST /summaries/{id}`, `rag/prompts.py::SUMMARY_SYSTEM_PROMPT`, `rag/service.py::summarize_paper` |
| Mark unavailable information as "Not found in paper" | Implemented | `SUMMARY_SYSTEM_PROMPT` rule; same literal string used in the extractive fallback (`rag/service.py::_extractive_summary`) |
| Show supporting excerpts/citations per field | Implemented | `StructuredSummaryResponse.citations` is a per-field citation list (`api/schemas.py`) |

### F. Multi-paper comparison

| Requirement | Status | Evidence |
|---|---|---|
| Select at least two papers for comparison | Implemented | `POST /compare` validates `document_ids` has at least two entries (`rag/exceptions.py::InsufficientPapersError`) |
| Compare objectives, methods, datasets, metrics, findings, limitations | Implemented | `rag/prompts.py::COMPARISON_SYSTEM_PROMPT` fixes these six dimensions |
| Comparison table with a citation per paper-specific point | Implemented | `ComparisonRowResponse.citations_by_paper` (`api/schemas.py`) |
| Use "Not specified" for unreported details | Implemented | `COMPARISON_SYSTEM_PROMPT` rule |

### 4. Grounding and Citation Rules

| Rule | Status | Evidence |
|---|---|---|
| Every factual claim supported by retrieved passages | Implemented | Enforced via system prompts; optional second-pass verifier (`rag/verifier.py::LLMClaimVerifier`, `GROUNDING_VERIFIER=llm`) re-checks claims against evidence |
| Citations identify source paper and page; excerpts where possible | Implemented | Citation objects always carry paper + page; excerpt extraction in `rag/service.py` |
| No invented authors, dates, datasets, metrics, quotations, page references | Implemented | Prompt rules + extractive fallback mode, which cannot invent text because it only reassembles retrieved passages |
| Disagreements explained with both sources cited | Implemented | `COMPARISON_SYSTEM_PROMPT` "conflicts"/"disagreements" fields; `rag/service.py::_disagreement_warnings` for Q&A |
| Distinguish explicit author statements from the assistant's interpretation | Partially implemented | Enforced at the prompt level for the real-LLM providers; not independently machine-verified |
| Missing/weak evidence stated clearly | Implemented | `INSUFFICIENT_EVIDENCE` marker, `has_sufficient_evidence` flag, `warnings` lists on search/QA responses |

### 5. Suggested Technology Stack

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

### 7. Implementation Phases

| Phase | Status |
|---|---|
| 1 — Document library | Implemented |
| 2 — Searchable knowledge base | Implemented |
| 3 — Grounded Q&A | Implemented |
| 4 — Structured summaries | Implemented |
| 5 — Paper comparison | Implemented |
| 6 — Quality and usability | Implemented; 374 offline tests and 1 real-model integration test passed on 23 December 2026 (branch: 391 offline tests). Accuracy is weak, and round-2 fixes are not re-judged |
| 7 — Final demo and report | Report: [evaluation](TESTING_AND_EVALUATION.md#evaluation-round-1) and [architecture](ARCHITECTURE.md). No demo recording |

### 8. Testing and Evaluation

| Requirement | Status | Evidence |
|---|---|---|
| Single-paper question check | Automated tests and round 1 | `tests/test_rag_service.py`, [evaluation](TESTING_AND_EVALUATION.md#evaluation-round-1) |
| Cross-paper question check | Run; **not met** for Q11, which cites only one of the two papers | `tests/test_paper_comparison_and_synthesis.py`, round 1 |
| Unanswerable question check | Refused 4 of 4 runs (two questions) | `tests/test_evidence_grounding.py`, round 1 |
| Conflicting findings check | Covered by automated tests; not assessed without an LLM in round 1 | `tests/test_paper_comparison_and_synthesis.py` |
| Metadata gaps check | Covered by automated tests | `tests/test_document_evidence_and_metadata.py` |
| Retrieval check (10–20 questions, manually judged) | Done: 15 questions, one AI reviewer | [evaluation](TESTING_AND_EVALUATION.md#evaluation-round-1) |
| Citation check (manual sample verification) | Done: 22 quotes, 13 correct, 9 garbled | [evaluation](TESTING_AND_EVALUATION.md#evaluation-round-1) |

### 9. Deliverables

| Deliverable | Status |
|---|---|
| Source code in a Git repository | Implemented (see above) |
| README with installation, environment variables, run instructions | Implemented |
| Dependency file and sample environment file without real secrets | Implemented — `requirements.txt`, `.env.example` |
| Sample public research PDFs with source/license info | Sources listed in [testing](TESTING_AND_EVALUATION.md#sample-papers) and `PAPER_CATALOG.csv`; two sample PDFs and ten evaluation PDFs are in the supplied package but git-ignored in the repository |
| Working PDF ingestion, semantic search, cited RAG Q&A, structured summaries | Implemented; accuracy limits in [limitations](TESTING_AND_EVALUATION.md#limitations) |
| Cross-paper comparison for at least two papers | Implemented |
| 10–20 question test set with retrieval/citation notes | Done — [evaluation](TESTING_AND_EVALUATION.md#evaluation-round-1) |
| Final report (architecture, providers, chunking, limitations, future work) | [evaluation](TESTING_AND_EVALUATION.md#evaluation-round-1) and [architecture](ARCHITECTURE.md); round-1 model provenance is stated in [testing](TESTING_AND_EVALUATION.md#recorded-runs-23-december-2026-linux-python-3123) and [limitations](TESTING_AND_EVALUATION.md#limitations) |
| Screen-recorded demo or live walkthrough | Not included |

### 11. Out of Scope (per brief) — confirmed absent, as expected

LLM fine-tuning, autonomous research agents, web-wide crawling, reference-manager integrations, OCR for
scanned papers, multi-user authentication, cloud deployment, and production-scale infrastructure are all
correctly absent from the codebase, consistent with the brief.

### 12. Optional Stretch Goals

| Stretch goal | Status | Evidence |
|---|---|---|
| Export summaries/comparison to PDF or CSV | Not implemented | No export endpoint or UI control found |
| Hybrid keyword + semantic retrieval | Partially implemented | A lexical "shared content word" filter (`search/service.py::sharing_words`) is applied only when using the keyless `hash` embedding provider, to compensate for its weaker semantics; it is not a general-purpose hybrid ranker layered on top of real embeddings |
| Reranking step | Not implemented as a separate stage, but partially addressed | `rag/service.py` includes a candidate-ordering helper (similarity plus rare-term overlap) used when selecting evidence for an answer — a lightweight in-process reranking signal, not a standalone configurable reranker |
| Source-coverage indicator for answer claims | Partially implemented | `has_sufficient_evidence` and `warnings` fields approximate this at the whole-answer level; there is no per-claim coverage score |
| Evaluation page to compare retrieval settings | Not implemented | No such UI or endpoint found |

## Git conventions

Later work follows these rules; propose deviations to the owner first. Never set commit dates to anything but the real
time, state AI assistance honestly, do not add `Reconstructed: yes` to new work, use annotated `vMAJOR.MINOR.PATCH`
tags that are never moved, and push nothing without the owner's approval.

### Commit messages

    <type>: <what changes, imperative, lower case, no final full stop>

    <body: what the change does and why, wrapped at about 75 characters>

    <trailers, only when true>

- One type, no scope. Keep the subject under about 70 characters.
- Every non-merge commit has a body.

| Type | Use | In history |
|---|---|---|
| `feat` | a new capability | yes |
| `fix` | a correction or hardening of existing behaviour, with evidence of the defect | yes |
| `docs` | documentation only | yes, from C26 |
| `chore` | foundation and maintenance that changes no behaviour | yes |
| `merge` | subject of a `--no-ff` merge commit, naming the branch's outcome | yes |

No other type (`test`, `refactor`, `perf`, `ci` and so on) has been used. Adding one needs approval.
Tests are committed **with** the change they test, not separately.

### What makes a commit

A commit is one meaningful change that can be understood on its own and leaves the project working.

- Group related edits, their tests, settings and dependency declarations.
- Do not commit progress notes, temporary files, generated output, or trivial formatting on its own.
- Do not split work to raise the commit count, and do not mix unrelated changes.
- Stage named paths. Never use `git add -A` without reviewing every path.

### Branches and merging

- `main` is always testable.
- Code work goes on a short branch: `feature/<topic>` for new capabilities, `fix/<topic>` for corrections.
- Merge with `git merge --no-ff` and a `merge: <outcome>` subject, then delete the branch.
- The branch names used for the reconstructed history are not preserved in this repository; see
  this document.
- Commit directly on `main` only for the foundation, documentation, and a single self-contained final change.
- Do not rewrite, rebase or force-push commits that are merged or shared.

### Verification before committing

1. Run the tests for the changed area; run the full suite before merging into `main`.
2. Record real results. Name every failure; never report a test that was not run.
3. Check imports, declared dependencies and that the application starts.
4. Review the diff and scan it for secrets and private data.
5. After merging, check that `git status` is clean.

Line endings are stored as in the source files; clone with `-c core.autocrlf=false` when comparing bytes.

### Evaluation work and later improvements

Integrating evaluation results is a separate stage that needs explicit authorisation.

- Keep the original results unchanged so that before and after can be compared. Add new runs beside them.
- Say which commit was evaluated, with which configuration and who judged the answers.
- Do not change expected answers, and do not tune to the evaluation questions alone.
- Evidence and reports: a `docs:` commit, grouped by evaluation round, without secrets, logs holding
  personal data, or third-party material that may not be redistributed.
- Evaluation scripts that are part of the project: a `feature/` branch.
- Each defect found: confirm it first, then one `fix:` commit with a regression test on a `fix/` branch.

## Round 5 and round 6 (24–25 December 2026)

| Commit | Change |
|---|---|
| `0804b9f`, `4e3653e` | Round 5: evidence reorganisation and archive, visual groups, screenshots, readiness report |
| `2bfba32` | Split run-on words in extracted text |
| `3136815` | Match British/American spellings; record the single-absent-term limit |
| `4af0bfe` | Per-paper cross-paper retrieval; refuse absent identifiers |
| `c35409c` | Freeze the round-6 evaluation set before its first run |

The commit closing round 6 adds results, charts, screenshots and documents, and stops tracking `archive/`.

## Documentation changes

An audit on 23 December 2026 corrected errors (including a wrong claim that provider failures return HTTP 502) and a
later commit merged the documentation into the README and four files in `docs/`. The removed files remain in Git history
(`git show 4eb8d76:docs/<name>`). The audit's statement that `80482da` and `b99bbf4` did not exist was wrong: they were
on the side branch, which has since been removed. The ignored duplicate graph guide under `evidence/screenshots/Graphs/` is not in
Git; its content matches the graph table in [testing](TESTING_AND_EVALUATION.md#evidence-files-and-graphs).
