# Testing Guide

## Running the suite

```bash
pytest
```

`pyproject.toml` configures `testpaths = ["tests"]` and `pythonpath = ["src"]`, so `pytest` can be run from
the project root with no extra flags. Install the `dev` extra first if you have not already:

```bash
pip install -e ".[dev]"
```

This document describes the test suite **as found in the source**; it was compiled by reading the test
files, not by executing them. Run `pytest` yourself for current pass/fail results.

## Inventory

30 test files, 264 test functions in total (counted with
`grep -c "^def test_" tests/test_*.py`). Parametrized cases make pytest collect more tests than that: a
collection run on 23 December 2026 gave 372 test cases.

| File | Tests | Covers |
|---|---:|---|
| `test_document_evidence_and_metadata.py` | 33 | Evidence/citation construction and document metadata handling |
| `test_pdf_processing.py` | 25 | PDF validation, sanitization, hashing, and PyMuPDF text extraction |
| `test_document_management.py` | 17 | `DocumentService`: upload, deduplication, delete, retry, consistency |
| `test_text_chunking.py` | 16 | The section-aware recursive chunking engine |
| `test_chunking_service.py` | 14 | `ChunkRepository` and `ChunkingService` (unit + integration) |
| `test_pdf_quarantine_and_cleanup.py` | 11 | Quarantine of rejected uploads and its cleanup limits |
| `test_llm_grounding_and_verification.py` | 11 | The optional second-model grounding verifier and related claim checks |
| `test_pdf_security_and_refusals.py` | 10 | Malformed/unsafe PDF refusal behavior |
| `test_error_handling_and_input_limits.py` | 10 | Input limits and error-path behavior across the API |
| `test_vector_reindexing_and_recovery.py` | 9 | Re-indexing failure recovery (previous vectors/chunks are restored) |
| `test_authentication.py` | 9 | API token, UI password, and session rules |
| `test_database_operations.py` | 8 | SQLite initialization, CRUD, cascade deletion |
| `test_rag_service.py` | 7 | RAG Q&A, structured summaries, and paper comparison (unit + integration) |
| `test_pdf_extraction_edge_cases.py` | 7 | PDF extraction edge cases |
| `test_paper_comparison_and_synthesis.py` | 7 | Multi-paper comparison and conflict/disagreement detection |
| `test_core_config_and_startup.py` | 7 | Configuration loading, logging, and the application entry point |
| `test_api_security_and_sanitization.py` | 7 | API-level security and input sanitization |
| `test_semantic_search.py` | 6 | Embeddings, the ChromaDB vector store, and semantic search |
| `test_query_coverage_and_filtering.py` | 6 | Query term coverage and result filtering |
| `test_evidence_selection_and_references.py` | 6 | Evidence selection and reference-list handling |
| `test_evidence_grounding.py` | 6 | Model text must be supported by the passages it cites |
| `test_quality_and_regression_fixes.py` | 5 | Assorted regression fixes |
| `test_health_limits_and_privacy.py` | 5 | `/health` behavior, resource limits, privacy-sensitive logging |
| `test_unreadable_pdf_detection.py` | 4 | Unreadable/garbled font extraction is reported, not silently indexed |
| `test_lexical_search_filtering.py` | 4 | The hash-embedding-only lexical shared-word filter |
| `test_document_deletion_consistency.py` | 4 | Deletion must not leave orphaned vectors behind |
| `test_vector_recall.py` | 3 | Exact nearest-neighbor recall vs. approximate search |
| `test_portable_file_paths.py` | 3 | Stored PDF paths remain valid after the data folder is moved/copied |
| `test_api_endpoints.py` | 3 | End-to-end integration tests for the FastAPI backend and UI module |
| `test_multicolumn_layout_preservation.py` | 1 | Multi-column PDF layout text-order preservation |

## A note on the "D#-##" and "Stage N" references

Many test modules and source comments reference identifiers like `D9-01`, `D12-05`, or `Stage 14 Batch 2`
(for example, in `test_authentication.py`'s module docstring: *"Stage 14 D10-03 regression tests"*). These
read as references to an internal defect/decision tracking log and development-stage plan. **That log was
not found in the uploaded project archive.** If it exists elsewhere (e.g. in the separate complete
archive mentioned in the brief's project context), cross-referencing it would make these test names and
code comments considerably easier to interpret; absent that, this guide describes what each file verifies
by reading its contents directly.

## What the brief's testing requirements map to

| Brief requirement (Section 8) | Nearest test coverage |
|---|---|
| Single-paper question, verify answer + citation | `test_rag_service.py`, `test_evidence_grounding.py` |
| Cross-paper question, citations for each contributing paper | `test_paper_comparison_and_synthesis.py`, `test_evidence_selection_and_references.py` |
| Unanswerable question, no guessing | `test_evidence_grounding.py`, `test_llm_grounding_and_verification.py` |
| Conflicting findings, cited disagreement | `test_paper_comparison_and_synthesis.py` |
| Metadata gaps stay unknown, not invented | `test_document_evidence_and_metadata.py` |
| Retrieval check (10–20 manually judged questions) | **Not covered by the automated suite** — this is a manual evaluation exercise; see `docs/EVALUATION.md` |
| Citation check (manual sample verification) | **Not covered by the automated suite** — manual exercise; see `docs/EVALUATION.md` |

The last two rows are inherently manual exercises (the brief asks for human judgment on retrieved-passage
relevance and citation accuracy), so an automated test cannot fully stand in for them. `docs/EVALUATION.md`
provides a starter question set and a place to record those manual judgments.

## Last recorded run

Recorded during the history correction on 23 December 2026, from the repository state at commit
`b99bbf4` (the code is unchanged by the correction commits). Command:
`python -m pytest -p no:cacheprovider -o addopts=""` in a virtual environment created from
`requirements.txt`, Python 3.12.3.

- Result: **371 passed, 1 failed** (372 collected), in about 18 seconds.
- Failing test: `tests/test_semantic_search.py::test_local_onnx_embedding_provider_dimensions_and_semantic_ranking`.
  It needs the ONNX embedding model, which is downloaded on first use. The sandbox used for this run blocks
  outbound name resolution, so the download failed with `Name or service not known`. This is an environment
  restriction; the test was not changed.

Run the suite again on a machine with network access to confirm the model test passes.
