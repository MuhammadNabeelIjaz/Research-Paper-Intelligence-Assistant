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

The inventory below was compiled by reading the test files. The latest run is recorded at the end.

## Inventory

31 test files, 267 test functions in total (counted with
`grep -c "^def test_" tests/test_*.py`). Parametrized cases make pytest collect more tests than that: a
collection run on 23 December 2026 gave 375 test cases (374 offline and 1 integration).

| File | Tests | Covers |
|---|---:|---|
| `test_document_evidence_and_metadata.py` | 33 | Evidence/citation construction and document metadata handling |
| `test_local_embedding_adapter.py` | 3 | The local embedding provider’s own logic, offline, with a stand-in model |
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
read as references to an internal defect/decision tracking log and development-stage plan. **That log is
not included in this repository**, so this guide describes what each file verifies from its contents.

## What the brief's testing requirements map to

| Brief requirement (Section 8) | Nearest test coverage |
|---|---|
| Single-paper question, verify answer + citation | `test_rag_service.py`, `test_evidence_grounding.py` |
| Cross-paper question, citations for each contributing paper | `test_paper_comparison_and_synthesis.py`, `test_evidence_selection_and_references.py` |
| Unanswerable question, no guessing | `test_evidence_grounding.py`, `test_llm_grounding_and_verification.py` |
| Conflicting findings, cited disagreement | `test_paper_comparison_and_synthesis.py` |
| Metadata gaps stay unknown, not invented | `test_document_evidence_and_metadata.py` |
| Retrieval check (10–20 manually judged questions) | **Not covered by the automated suite** — this is a manual evaluation exercise; see `docs/evaluation/README.md` |
| Citation check (manual sample verification) | **Not covered by the automated suite** — manual exercise; see `docs/evaluation/README.md` |

The last two rows are inherently manual exercises (the brief asks for human judgment on retrieved-passage
relevance and citation accuracy), so an automated test cannot fully stand in for them. Round 1 is recorded
in `docs/evaluation/`; `docs/EVALUATION.md` holds a further unrun question set.

## Offline tests and the integration test

`pytest` runs every test except those marked `integration`, and needs no network.

| Command | What it checks |
|---|---|
| `pytest` | The offline suite |
| `pytest -m integration` | The real MiniLM model: 384-dimension normalised vectors and semantic ranking |

ChromaDB downloads the model (about 80 MB compressed) on first use into `~/.cache/chroma/onnx_models/`.
The integration test fails, and is not skipped, if the model cannot be obtained. Run it before a release.
`test_local_embedding_adapter.py` uses a stand-in model, so it does not show that the real model works.

## Last recorded run

23 December 2026, Python 3.12.3, Linux.

- `pytest`, networking disabled and no model cache: **374 passed, 1 deselected**.
- `pytest -m integration`, model in the local cache: **1 passed**.
- The same integration test with no cache and no network: **1 failed**, as expected.

The model download host was not reachable, so `model.onnx` and `tokenizer.json` came from the npm package
`@xcidos/genesis-memory-model@0.1.0-alpha.1`. The SHA-256 of `model.onnx`
(`6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452`) matches the file published by
`sentence-transformers/all-MiniLM-L6-v2` on Hugging Face. The other files were not hash-checked, and
ChromaDB's own download was not exercised.

Earlier runs, before the integration test was separated, gave 371 passed, 1 failed (model unavailable).
