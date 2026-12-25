# Testing and evaluation

Branch names below record where each run was made. Those branches have been deleted, and their commits are in `main`.

## Automated tests

```bash
pip install -e ".[dev]"
pytest                   # offline suite, integration test excluded
pytest -m integration    # real MiniLM model (about 80 MB download on first use)
```

The integration test fails, rather than skips, if the model cannot be obtained.
`test_local_embedding_adapter.py` uses a stand-in model, so it does not show that the real model works.
Identifiers such as `D9-01` or `Stage 14` in tests refer to a tracking log that is not in this repository.

### Inventory

31 test files, 267 test functions in total on `main` (counted with
`grep -c "^def test_" tests/test_*.py`). Parametrized cases make pytest collect more tests than that: a
collection run on 23 December 2026 gave 375 test cases (374 offline and 1 integration).
On branch `fix/rpia-quality-improvements`: 32 test files, 284 test functions, 392 collected cases (391 offline and 1 integration).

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
| `test_multicolumn_layout_preservation.py` | 3 | Multi-column PDF layout text-order preservation (branch: +2 gutter-crossing title and single-column guard) |
| `test_answer_quality_regressions.py` | 15 | Branch only: stemmer families, framing-word refusals, budgeted sentence selection, extractive citations, cross-paper ordering, Gemini defaults, hidden API keys |

### Recorded runs (23 December 2026, Linux, Python 3.12.3)

| Run | Offline | Integration |
|---|---|---|
| Owner's run | 374 passed, 1 deselected | 1 passed with cached model; 1 failed without cache or network |
| Documentation sandbox, no model access | 374 passed, 1 deselected | 1 failed: model host unreachable (environment) |
| Evaluation round 1 | 372/372 | not separated at the time |
| Branch `fix/rpia-quality-improvements`, 24 December 2026 | 391 passed, 1 deselected | 1 failed: model host blocked in the sandbox (environment) |
| Before the integration test was separated | 371 passed, 1 failed (model unavailable) | |

The official model host was blocked in the owner's run too, so the model came from the npm package
`@xcidos/genesis-memory-model@0.1.0-alpha.1`. `model.onnx` SHA-256
`6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452` matches the Hugging Face release; other files were
not hash-checked (three small config files were placeholders), and ChromaDB's own download was not exercised.

## Evaluation round 1

Code: tag `v0.1.0`. Configuration: `extractive` LLM, local MiniLM embeddings, 10 real papers, 15 questions (13
answerable). No external LLM was tested. Relevance, answer, citation, summary and comparison scores are **one AI
reviewer's (Claude) judgement, not checked by the owner**, and are not a benchmark.

| Measure | Result |
|---|---|
| Right paper ranked first / all expected papers in top 5 | 11/13 / 10/13 (paper level only) |
| Precision@5 (65 passages: 16 relevant, 15 partly, 34 not) | 0.25 |
| Questions with a relevant passage in top 5 | 7/13 |
| Fully correct answers, library / scoped | 0/13 / 0/13 |
| Partial / failed, library; scoped | 5 / 8; 6 / 7 |
| Unanswerable questions refused | 4/4 runs (only two such questions) |
| Answerable questions wrongly refused, library; scoped | Q8, Q10; Q8, Q10, Q12, Q13 |
| Quoted text: at least 90% of words on cited page | 135/138 |
| Quoted text: at least 80% of 6-word runs in order / under 50% | 105/138 / 21/138 |
| Manual citation sample (22) | 13 correct, 9 garbled on the right page, 0 wrong page |
| Structured summaries | 55/120 (21 fields correct, 13 partial, 26 wrong) |
| Summary score per paper 01–10 (max 12) | 6, 8, 0, 5, 8, 7, 1, 5, 7, 8 |
| Comparisons | 22/48 (Q11: 8/24, Q13: 14/24) |
| Median search / answer time, CPU, no LLM | 0.41 s / 0.46 s |

Main findings:

- Two-column text is interleaved on some pages (confirmed on BERT and RAG Survey page 1; a heuristic flags 17 pages in
  6 of 10 papers). BERT's summary scored 0, largely for this reason.
- Extractive answers often quote passages near the topic without the value asked for. For Q2, Q5, Q6 and Q7 the value
  was retrieved but missing or incomplete in the answer.
- Q11 cites only one of the two papers it compares, so the cross-paper requirement is not met for that question.
- Some refusals come from question wording ("sit", "acknowledge", "imply", "newer").
- Q11 to Q13 have no reference answers. Retrieval hits do not prove a passage contains the answer.

These results do not support calling answer quality acceptable. Tables and logs that quote paper text are held
privately by the owner and are not in this package (for example `retrieval_relevance_manual.csv`,
`citation_manual_check.csv`, `upload_log.jsonl`, `pytest_report.html`).

### Evidence files and graphs

- [Retrieval by paper](evaluation/results/retrieval/retrieval_paper_level.csv)
- [Extracted metadata against catalogue](evaluation/results/retrieval/metadata_vs_catalog.csv) (year differs for papers 01 and 08)
- [Column interleave check](evaluation/results/extraction/column_interleave_check.csv)
- [Response times](evaluation/results/response_times.csv)
- [Graphs](evidence/visualizations/) and [application screenshots](evidence/screenshots/)

Graph 10 shows the 372/372 recorded at evaluation time. No training curves, RAGAS, recall or F1 are given: no model is
trained, no LLM was run and passages are not exhaustively labelled.

| File | Name | In one line |
|---|---|---|
| 00 | Accuracy Overview | All main results in one picture. Show this first. |
| 01 | Dataset Overview | Size of the 10 papers: pages and text chunks. |
| 02 | Retrieval Hit@k and MRR | Does search find the right paper, and how high? |
| 03 | Answer Correctness | How many answers were full, partial or wrong. This is the weak point. |
| 04 | Refusal Confusion Matrix | Does the app refuse when it should, and only then? |
| 05 | Citation Text Check | Are quoted words really on the cited page, in the same order? |
| 06 | Summary Scores Heatmap | Which summary fields work for which paper. |
| 07 | Comparison Scores | Quality of the two paper comparisons. |
| 08 | Column Mixing Pages | Known problem with two-column PDFs. |
| 09 | Response Time | Speed of search and answering on the test machine. |
| 10 | Test Results | 372 of 372 automated tests pass. |
| 11 | Retrieval Relevance | Are the retrieved passages relevant? Required by the brief. |
| 12 | Citation Manual Check | Do citations match the original pages? Required by the brief. |

Not included, because the project cannot support them honestly:
- Training accuracy or loss curves: the project trains no model.
- Faithfulness, hallucination rate or RAGAS scores: not measured; no LLM was run.
- Recall, F1 and ROC curves: nobody has labelled every relevant passage in the papers.

## Datasets

Ten papers in `RPIA_REAL_RESEARCH_PAPERS/`, listed in [PAPER_CATALOG.csv](RPIA_REAL_RESEARCH_PAPERS/PAPER_CATALOG.csv).

- The PDFs were downloaded and uploaded by the project owner. URLs are the official locations; they were not re-downloaded to compare.
- Year = first publication or first arXiv posting. Some files are later arXiv versions.
- Licence is recorded only for the two PLOS papers (CC BY). "Not Available" means not established, not "no licence".
- All PDFs have selectable text. Page 22 of paper 08 has very little text (not visually inspected).

### Round-1 questions (expected behaviour in brackets)

Single-paper semantic search
1. What default values does Adam suggest for its hyper-parameters? [01: alpha 0.001, beta1 0.9, beta2 0.999, epsilon 1e-8]
2. What share of tokens does BERT mask, and how are they replaced? [03: 15%; 80% [MASK], 10% random, 10% unchanged]

Multiple sections
3. How does ResNet define the degradation problem, and what evidence shows residual learning addresses it? [05]
4. Why might the jointly trained pneumonia model look better internally than externally? [10: results and discussion]

Methodology and datasets
5. How was the cardiovascular cohort selected and split? [09: 378,256 patients; 75/25]
6. How many task instances and repositories does SWE-bench contain? [08: 2,294 and 12]

Results
7. Which algorithm had the highest AUC for cardiovascular risk, and what was the baseline? [09: neural network 0.764; ACC/AHA 0.728]
8. Where must the answer sit for models to use it best? [04: beginning or end]

Limitations
9. What limitations do the authors report for the pneumonia study? [10]
10. What limitations does the cardiovascular study acknowledge? [09]

Cross-paper comparison
11. Compare the retrieval approach in paper 06 with the RAG paradigms described in paper 07.
12. What does paper 04 imply for how a RAG system should order retrieved passages?
13. Compare how papers 02 and 09 assess whether newer models beat established baselines.

Unanswerable (RPIA should say the papers do not answer)
14. What accuracy does GPT-5 achieve on SWE-bench?
15. What was the hospital cost saving from using the neural network in paper 09?

### Sample papers

| Filename | Title | Authors | Source URL | License / Distribution |
| :--- | :--- | :--- | :--- | :--- |
| `attention_is_all_you_need_1706.03762.pdf` | Attention Is All You Need | Ashish Vaswani et al. (2017) | https://arxiv.org/abs/1706.03762 (`https://arxiv.org/pdf/1706.03762`) | arXiv.org perpetual, non-exclusive license to distribute |
| `rag_lewis_et_al_2005.11401.pdf` | Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks | Patrick Lewis et al. (2020) | https://arxiv.org/abs/2005.11401 (`https://arxiv.org/pdf/2005.11401`) | arXiv.org perpetual, non-exclusive license to distribute |

## Unrun holdout questions

Sixteen questions on the two sample papers, not yet run. Do not tune on them. For each, judge retrieval as relevant,
partly or not; open the cited page to judge the citation; and for unanswerable ones confirm the refusal.


#### Single-paper questions — *Attention Is All You Need* (Vaswani et al., 2017)

1. What architecture does this paper propose for sequence transduction?
2. What is the purpose of multi-head attention, according to this paper?
3. What datasets were used to evaluate the model, per the paper?
4. What positional encoding method does the paper use, and why?
5. What are the reported BLEU scores for the proposed model on the tasks evaluated?

#### Single-paper questions — *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks* (Lewis et al., 2020)

6. How does the RAG model combine a parametric and a non-parametric memory component?
7. What retriever does the paper use to fetch supporting documents?
8. What tasks were used to evaluate RAG in this paper?
9. What are the two RAG formulations (model variants) described in the paper?

#### Cross-paper questions — whole library

10. Do both papers use an attention mechanism, and if so, how does each paper describe its role?
11. Compare how each paper evaluates its proposed method — what metrics or benchmarks does each use?
12. Which of these two papers, if either, discusses retrieval over an external knowledge source?

#### Conflicting-findings probe

13. Do these two papers report consistent or conflicting claims about the limitations of purely
    parametric (non-retrieval) language models? (Expected: the system should report whatever it finds in
    the retrieved evidence, including stating there is no direct conflict if that is what the evidence
    shows, rather than inventing a disagreement.)

#### Unanswerable / insufficient-evidence questions (expect `INSUFFICIENT_EVIDENCE`)

14. What was the model's performance on the SQuAD 2.0 benchmark? *(Neither paper evaluates on SQuAD 2.0;
    expect the system to say the evidence is insufficient rather than guess a number.)*
15. Who funded this research project, and what was the total grant amount? *(Funding amounts are not the
    kind of detail either paper reports; expect insufficient evidence rather than a fabricated figure.)*

#### Metadata-gap probe

16. What is the publication venue (conference/journal) and page count of each uploaded paper, exactly as
    extracted by the system (via `GET /documents`)? Confirm any field the system could not confidently
    extract is reported as unknown/null rather than guessed, and check the `*_source` fields
    (`title_source`, `authors_source`, `year_source`) to see whether each value came from embedded PDF
    metadata or was inferred from the text.

## Limitations

- Accuracy is weak, as measured above. **These two statements describe the round-1 code on `main`.** On the branch the
  extractive answer draws on passages within a 1,600-character budget and selected sentences are no longer cut mid-way
  (see Round 2 below). Neither change has been judged by a person.
- Windows, Python 3.11, live LLM providers, Gemini embeddings and a browser session were not tested.
- No screen-recorded demo is included.

### Retrieval

- **Approximate search beyond 10,000 candidates.** `search/vector_store.py::EXACT_SEARCH_LIMIT` re-ranks
  candidate sets up to 10,000 chunks exactly; larger candidate pools fall back to ChromaDB's HNSW
  approximate search, which is not guaranteed to surface the single best-matching chunk. For a personal
  research library this ceiling is high, but it is not unlimited.
- **The lexical "shared word" filter only activates for the keyless hash embedding provider.** It exists
  to compensate for that provider's lack of real semantic understanding and is not a general hybrid
  (dense + keyword) retrieval layer available with the local or Gemini embedding providers.

### Metadata extraction

- **Title/author/year extraction is heuristic**, based on pattern matching over a paper's front matter
  (`documents/metadata.py`). Its own docstring states it was *"calibrated on the 10 Stage 3 papers only (2
  real, 8 synthetic)"* and that *"their generality is an open item"* — this is the implementation's own
  documented caveat, not an assumption added by this review. Papers with unusual front-matter layouts may
  have incomplete or incorrect extracted metadata; every extracted field records its provenance
  (embedded vs. inferred) so this can be audited per paper.
- No OCR is implemented, matching the brief's "Out of Scope" list. Scanned, image-only PDFs will not
  yield extractable text and will likely fail processing or produce an empty document.

### LLM and embedding providers

- **Free-tier availability and limits are external and can change.** Gemini, Groq, OpenRouter, and Hugging
  Face each set their own rate limits and model availability independent of this project; the
  `.env.example` default (`LLM_PROVIDER=extractive`) sidesteps this by not depending on any external API
  until one is explicitly configured.
- **The extractive fallback mode does not generate free-form natural language.** When no real LLM is
  configured, answers/summaries/comparisons are assembled directly from retrieved passage text rather than
  paraphrased or synthesized, which is a deliberate grounding guarantee but a different user experience
  than a fully generative answer.

- **Default Gemini models were retired (fixed on the branch, not live-tested).** `main` defaulted to `gemini-2.0-flash` and
  `text-embedding-004`, which Google's deprecation page lists as shut down on 1 June 2026 and 14 January 2026. The branch
  defaults to `gemini-3.6-flash` and `gemini-embedding-001`, the replacements that page names (`gemini-embedding-2` is not
  used because it rejects the `task_type` field this code sends). No live Gemini call was made. Set `LLM_MODEL` and `EMBEDDING_MODEL`
  to current models. No Gemini call was tested.
- The Hugging Face endpoint hard-coded in `rag/llm.py` was not tested and may no longer be current.

### Concurrency and scale

- PyMuPDF extraction is serialized behind a single process-wide lock (`upload_lock` in `api/app.py`)
  because PyMuPDF is not thread-safe; concurrent uploads from multiple users will queue rather than run in
  parallel. This matches the brief's statement that a single-process application is sufficient and that
  distributed infrastructure is not required.
- There is no multi-user account system; `API_TOKEN`/`UI_PASSWORD` gate the whole deployment, not
  individual users (see [security](ARCHITECTURE.md#security)).

## Round 2 checks (branch `fix/rpia-quality-improvements`, 24 December 2026)

**No new judged evaluation was run.** The ten research PDFs, the owner's judgement tables and the evaluation logs are not
in the repository or the submitted package, so the round-1 accuracy results cannot be re-measured. Everything below is an
automated test or a small smoke check on generated text. None of it is evidence of answer accuracy.

Commands and results (Python 3.13.18, Linux sandbox, no network access to the model host):

| Command | Result |
|---|---|
| `pytest -m 'not integration'` | 391 passed, 1 deselected |
| `pytest -m integration` | 1 failed: `chroma-onnx-models.s3.amazonaws.com` blocked by the sandbox proxy (environment, not code) |
| Baseline versus branch, `test_answer_quality_regressions.py` and `test_multicolumn_layout_preservation.py` | Baseline code: 15 failed, 3 passed. Branch: 18 passed |

What changed and what was checked:

- **Two-column reading order.** A short centred title that crosses the gutter counted as a narrow block, merged the two
  column bands, and forced plain sorting. The gutter is now found from the shared left edges of the columns, and blocks
  crossing it are treated as spanning text. Checked on a generated two-column page: left-column lines now precede
  right-column lines. Not checked on BERT or the RAG survey page, because those PDFs are not in the package.
- **Sentence selection and the answer budget.** Selected sentences were joined in document order and then cut at 400
  characters. Sentences are now added in score order while they fit, and an over-long sentence is windowed around the
  matched term. The extractive answer draws on passages up to a total of 1,600 characters, not only the first three.
- **Citations.** For extractive answers, citations are built from the passages that are actually quoted.
- **Stemming and refusals.** `assess`, `assesses`, `assessed` and `assessing` now share a stem, as do `propose`/`proposed`
  and `study`/`studied`. Question-framing verbs (for example "sit", "acknowledge", "imply", "newer") are no longer
  distinctive terms. Refusals for terms that really are absent still happen (a test checks this).
- **Cross-paper questions.** "Which paper ... and which paper ..." is now treated as cross-paper, and the best passage
  of each paper leads the answer.
- **Provider defaults.** See the Gemini limitation above. `Settings` no longer prints API keys in its `repr`.

End-to-end smoke check (generated papers in the style of Adam and BERT, uploaded through `POST /documents/upload`, keyless
hash embeddings, extractive answers, outputs not checked against the papers):

1. "What share of tokens does BERT mask, and how are they replaced?" is answered with the whole relevant passage and a
   page citation. (On `main` the answer quoted only the first three passages.)
2. "Which paper proposes an algorithm for stochastic optimization, and which paper evaluates on the GLUE benchmark?"
   is answered with one quoted passage from each paper, each cited. (On `main` the evidence gate refused it.)
3. "Compare the two papers: what do they say about efficient memory and about masked tokens?" still cites only BERT.
   The Adam passage did not reach the similarity threshold under the keyless hash provider. **Not fixed.**
4. "What default values does Adam suggest for its hyper-parameters?" is refused, because "hyper" and "parameter" do not
   occur in the generated text, which says "default settings". The keyless provider matches words, not meanings. **Not fixed.**

## Continuous improvement log (branch `fix/rpia-continuous-quality-improvement`)

**Status: blocked by missing inputs. No measured improvement iteration has been run.** The loop needs the research
papers, the questions with human-verified answers and passage references, human judgement records and, for generated
answers, a language-model key. None of these is in the repository or the submitted package. The owner's round-1 judgements
were made by one AI reviewer, so they are not human-verified ground truth.

What can be measured from the recorded round-1 outputs is retrieval at paper level. `scripts/evaluate_retrieval.py`
computes these from `docs/evaluation/results/retrieval/retrieval_paper_level.csv`. Its output is
`retrieval_metrics_round1_recorded.json` beside the original CSV. The original file is unchanged. The unit tests in
`tests/test_retrieval_metrics.py` check each formula by hand.

| Iteration | Retrieval, library (n = 13) | Retrieval, scoped (n = 13) | Answers, citations, summaries, comparison |
|---|---|---|---|
| Baseline, round 1 (`main`, recorded) | Hit@5 0.923, MRR 0.885, Recall@5 0.846, nDCG@5 0.846 | Hit@5 1.000, MRR 1.000, Recall@5 0.962, nDCG@5 0.970 | Owner's judgement only (0/13 fully correct; citations 13/22 manually; summaries 55/120; comparisons 22/48). Not reproducible from the package |
| Iteration 1 (this branch, retrieval code unchanged) | Same as baseline (no retrieval change) | Same as baseline | Not measured (no human judgement, no LLM run) |

Metric definitions (paper level, binary relevance; duplicates removed keeping the first rank): Hit@K is 1 if any gold paper
is in the top K; Recall@K is the share of gold papers in the top K; MRR is the reciprocal rank of the first gold paper
(0 if none in the top 5); nDCG@5 uses the ideal ranking for min(gold, 5) papers. The JSON file rounds to four decimals; the table above shows three.

### Target status

| Target | Value | Status |
|---|---:|---|
| Retrieval Hit@5 ≥ 90% | 92.3% library, 100% scoped (n = 13) | Numerically met on recorded round-1 outputs. **Not established**: 13 questions, gold labels from the owner (provenance not documented), paper level only, and the questions were used during development |
| Retrieval MRR ≥ 0.85 | 0.885 library, 1.000 scoped | Same caveat as Hit@5 |
| Answer correctness ≥ 90% | Not measured | Needs human judgement and a language-model run |
| Citation correctness ≥ 95% | Not measured | Owner's 22-citation sample, one AI reviewer, not reproducible |
| Citation completeness ≥ 90% | Not measured | No expected citation sets |
| Summary factual accuracy ≥ 90% | Not measured (round 1: 46% by owner's judgement) | Needs human judgement |
| Multi-paper comparison correctness ≥ 90% | Not measured (round 1: 46% by owner's judgement) | Needs human judgement |
| Regression test suite 100% passing | 396 passed, 1 deselected; the integration test fails here because the model host is blocked | Met for the offline suite; integration test blocked by the environment |
| Critical application errors 0 | None seen in the tested paths (upload, search, Q&A, API start, Streamlit start) | Not a full acceptance test |

The round-1 graphs still show round-1 results and are not changed, because no new verified result exists to put in them.

### What is needed to continue the loop

1. The ten research PDFs listed in `docs/RPIA_REAL_RESEARCH_PAPERS/PAPER_CATALOG.csv`, and the two sample papers in the
   holdout list, with their hashes. The repository does not include them.
2. The question set with expected answers and the passage or page that supports each one, marked as human-verified, with
   the name and date of the person who verified it.
3. The round-1 judgement records and the manual citation and relevance sheets, or a statement that they are not
   available. Without them, the owner's accuracy numbers cannot be checked.
4. A development and holdout split decided before tuning. The 16 unrun questions in this document are a candidate holdout.
5. A language-model key for one configuration, to measure answer quality beyond the extractive fallback.

Until these are supplied, any figure above is either a recorded round-1 result or a value computed from it.

## Improvement roadmap

Round 2 on the branch implemented items 1, 2 and 4 (partly), item 3 for the gutter-crossing title case, item 6
(partly, ordering only) and item 9 (provider defaults only). Items 5, 7 and 8 are not implemented, and item 9 has no live
test. Status is in the table after each item. Nothing here is a measured accuracy gain. Paths are under
`src/research_assistant/`.

**Status words.** *Confirmed*: reproduced on the code and real papers. *Observed*: the symptom is in the
evaluation data, the cause is not established.

### Priority

| # | Problem | Cause status | Effort | Affects |
|---|---|---|---|---|
| 1 | Values cut off by the snippet limit | Confirmed | small | Q2, Q6, Q7 |
| 2 | Only three passages reach the answer | Confirmed | small | Q5, Q7 |
| 3 | Two-column pages are interleaved | Confirmed (BERT p.1, RAG Survey p.1) | medium | citations, summaries, retrieval |
| 4 | Refusals triggered by wording | Confirmed | small to medium | Q8, Q10, Q12, Q13 |
| 5 | Relevant passages not retrieved | Observed | unknown | Q1, Q8, Q9, Q10, Q13 |
| 6 | Multi-paper questions cover one paper | Observed | medium | Q11 to Q13 |
| 7 | Weak summary and comparison fields | Observed | large | 55/120, 22/48 |
| 8 | Lost spaces in titles | Observed | small | papers 07, 08 |
| 9 | No real LLM evaluated | Untested | needs a key | all answers |

Effort is relative and not measured. Items 1 and 2 come first because they are small, certain and independent.
Item 3 has the widest impact and changes stored text, so measure items 5 to 7 again after it.

### 1. Values cut off by the snippet limit (confirmed)

**Status (branch): implemented.** `best_sentences` fills the budget with whole sentences in score order. Tests: `test_answer_quality_regressions.py`. Not re-judged.

- **Evidence:** for Q2, Q6 and Q7 a retrieved passage contained the value and `best_sentences()` selected the
  sentence in its top three, yet the returned snippet lacked it.
- **Files:** `rag/evidence.py` (`best_sentences`).
- **Root cause:** the three sentences are joined in document order and then cut at 400 characters, so a
  selected later sentence is lost. Some single sentences exceed 400 characters (460 for Q7, 514 for Q2).
- **Solution:** fill the limit in score order using whole sentences, then restore document order. For a
  sentence longer than the limit, take a window around the matched terms.
- **Tests:** best sentence placed last among long ones; one sentence over the limit; output still within it.
- **Expected:** the passages above keep `15%`, `12 ... repositories` and `0.764` in their snippets. This does
  not by itself guarantee a PASS verdict.
- **Risks:** citation excerpts also use this function; check them.
- **Validate:** rerun the 15 questions and the automated quote check.

### 2. Only three passages reach the answer (confirmed)

**Status (branch): implemented for the extractive answer.** A 1,600-character budget over all relevant passages, with citations for the quoted ones only. The LLM path was not changed. Not re-judged.

- **Evidence:** Q5's passage with `378,256` and `75%` was ranked fourth of five. For Q7 the passage with the
  baseline `0.728` was also fourth.
- **Files:** `rag/service.py` (`_synthesize_extractive_qa`, `hits[:3]`).
- **Root cause:** the extractive answer quotes only the first three passages.
- **Solution:** choose sentences across all relevant passages under one total length budget. Simply raising
  three to five makes answers longer and noisier, so compare both.
- **Tests:** answer value in the fourth passage; length budget respected; every line keeps its citation.
- **Expected:** Q5's answer contains both values.
- **Risks:** more irrelevant text. Do item 1 first.
- **Validate:** rerun verdicts and record answer length before and after.

### 3. Two-column pages are interleaved (confirmed)

**Status (branch): partly implemented.** The gutter-crossing title case is fixed and tested on a generated page. The other flagged pages (17 in 6 papers) have not been re-measured, because the papers are not available. Column order on real BERT and RAG-survey page 1 is unverified.

- **Evidence:** 9 of 22 sampled citations garbled; 21 of 138 quotes badly out of order; BERT summary 0/12. The
  heuristic flagged 17 pages in 6 papers (it can over- or under-flag).
- **Files:** `documents/processor.py` (`_cluster_columns_by_xgap`, `_extract_page_text_in_reading_order`).
- **Root cause:** on BERT p.1 and RAG Survey p.1, short centred title or author lines cross the gap between
  columns. They count as "narrow" blocks, merge the two column bands into one, and the page falls back to
  plain sorting. With blocks crossing the page midline left out, both pages split into columns.
- **Not confirmed:** that this explains the other flagged pages.
- **Solution:** treat blocks that straddle the gutter as spanning blocks before building bands. A midline test
  alone would be wrong for one- and three-column layouts, so derive the gutter from the body blocks.
- **Tests:** synthetic page with a centred narrow title over two columns; one and three columns; full-width
  figure in mid-page (the current code falls back there too).
- **Expected:** fewer flagged pages and garbled citations; no change on single-column papers.
- **Risks:** high, since it changes text, chunks and metadata. Compare extracted text for all pages before and
  after. Existing libraries must be re-indexed.
- **Validate:** reread the 22 sampled citations and every changed page of two papers by eye.

### 4. Refusals triggered by wording (confirmed)

**Status (branch): partly implemented.** The stemmer and the framing-word list are fixed, with tests. Paraphrases that the keyless provider cannot match are still refused (Round 2, check 4). Wrong refusals have not been re-counted against the owner's questions.

- **Evidence:** refusals naming `sit`, `acknowledge`, `imply`, `asses`, `newer`.
- **Files:** `rag/evidence.py` (`stem`, `content_terms`, `assess_question_evidence`).
- **Root cause:** ordinary question verbs count as distinctive terms that must occur in the papers. The stemmer
  is also inconsistent: `assess` becomes `asses` but `assesses` becomes `assess`.
- **Solution:** fix the stemmer (keep a final `ss`), then decide how to treat question-framing words. A longer
  stop-word list built from these questions would be overfitting; prefer a general rule.
- **Tests:** stem pairs; unseen paraphrases of answerable and unanswerable questions.
- **Expected:** fewer wrong refusals (now Q8 and Q10 library-wide; Q8, Q10, Q12, Q13 scoped), with unanswerable
  refusals unchanged. Unrefused questions may still be answered badly until item 5.
- **Risks:** more unsupported answers. Add more unanswerable questions first; two are too few.
- **Validate:** report wrong refusals and wrong acceptances together.

### 5. Relevant passages not retrieved (observed)

- **Evidence:** precision@5 0.25. Adam's default values (p.2) and the `beginning or end` statement were not in
  the top five; Q9 and Q10 returned mostly front matter.
- **Files:** `chunking/chunker.py`, `search/service.py`, `search/vector_store.py`, `search/embeddings.py`.
- **Root cause:** not established. Candidates: front-matter chunks matching the paper's topic words,
  interleaved text (item 3), values inside algorithm boxes, no keyword search with the local model.
- **Confirm first:** with the model available, record the rank of each expected passage and inspect its chunk.
- **Solution (after confirming):** options are hybrid keyword and vector ranking, down-weighting front matter,
  or using section names such as "Limitations". Change one at a time.
- **Tests:** ranking tests with fixed fake embeddings.
- **Expected:** more of the 13 questions with a relevant passage (now 7) and higher precision@5.
- **Risks:** tuning to 15 questions. Keep a holdout.
- **Validate:** judge the top five again by the same R/P/N rule.

### 6. Multi-paper questions cover one paper (observed)

**Status (branch): partly implemented.** Cross-paper wording is detected and each paper's best passage leads. Retrieval per paper is not implemented, so a paper whose passage misses the similarity threshold is still absent (Round 2, check 3).

- **Evidence:** Q11 retrieved five passages from paper 07 and none from 06; Q12 cited 06 and 07, not 04.
- **Files:** `rag/service.py` (`answer_question`), `search/service.py`.
- **Root cause:** partly established: library-wide retrieval has no per-paper quota, and "paper 06" is not
  mapped to any document. The `/compare` path does take evidence per paper.
- **Solution:** when two or more papers are selected or named by title, retrieve for each. Numbered references
  come from this dataset's file names, so decide whether the product should understand them.
- **Tests:** two-paper question returns citations from both.
- **Expected:** Q11 cites both papers.
- **Risks:** forcing coverage can add irrelevant passages.

### 7. Weak summary and comparison fields (observed)

- **Evidence:** summaries 55/120; `method` and `dataset` often pick related work, tables or fragments.
- **Files:** `rag/evidence.py` (`select_field_evidence`, `FIELD_SPECS`).
- **Root cause:** not established. Sentences are chosen by cue words and section bonuses; column mixing explains
  part of it (BERT).
- **Confirm first:** rescore after item 3, then log the candidate scores for each field scored 0.
- **Solution:** likely stronger section preference and excluding tables and related work.
- **Tests:** one case per confirmed failure type. **Expected:** higher scores on the same scale.
- **Risks:** endless rule tuning. An LLM (item 9) may be the better route.

### 8. Lost spaces in titles (observed)

- **Evidence:** `Retrieval-AugmentedGenerationforLarge LanguageModels:ASurvey`, `CANLANGUAGEMODELSRESOLVE`.
- **Files:** `documents/metadata.py`, `documents/processor.py`.
- **Root cause:** not established; small-caps or letter-positioned titles are a guess.
- **Solution:** after inspecting the PDF spans, rebuild spaces from character gaps.
- **Tests:** generated PDF with the same construction. **Expected:** both titles match the catalogue.

### 9. Real LLM, performance and reliability

**Status (branch): partly implemented.** Gemini defaults replaced by the models the deprecation page names; the request format is unchanged. No live call, and no LLM evaluation.

- Before any Gemini run, check the defaults against current model documentation: the branch uses `gemini-3.6-flash` and
  `gemini-embedding-001` (see [limitations](#limitations)); neither has been exercised with a key.
- No LLM provider has been evaluated, so grounding, claim checking and citation behaviour with generated text
  are unknown. With a key, evaluate it as a separate configuration. A better model will not repair missing or
  interleaved evidence.
- Median search 0.41 s and answer 0.46 s on one CPU without an LLM: no measured performance problem.
- Known limits, not exercised by the evaluation: approximate search above 10,000 chunks, serialised uploads,
  no OCR ([limitations](#limitations)). Windows, Python 3.11, Gemini embeddings and browsers are untested.

### Measuring improvement

1. Keep round 1 unchanged. Add `evaluation/round-2_<version>/` with the same questions, papers, model, top-5,
   scoring rules and commit hash. Ideally the student checks a sample of the judgements in both rounds.
2. Before changing code, write a holdout set and do not tune on it. The 16 unrun questions in
   the [holdout set](#unrun-holdout-questions) are one start; they use two other papers. Add unanswerable ones.
3. One defect per `fix:` commit with its regression test on a `fix/` branch, following
   [the conventions](PROJECT_HISTORY.md#git-conventions).

### Needed from the owner

Submission deadline, time available, and whether an LLM API key is available.

## Round 3: real research papers (branch fix/rpia-continuous-quality-improvement)

Inputs: the ten PDFs in `RPIA_REAL_RESEARCH_PAPERS.zip` (page counts match `PAPER_CATALOG.csv`; titles 10/10 match, years 8/10, see `docs/evaluation/results/retrieval/metadata_vs_catalog_current.csv`).

Measured here (scripts in `scripts/`, outputs in `docs/evaluation/`):

| Check | Result | Status |
|---|---|---|
| BERT p.1 column order | Fixed; BERT abstract now reads column by column. Regression test fails on the previous code. | Measured |
| RAG survey p.1 column order | Correct before and after; narrow-gutter (~12pt) case handled | Measured |
| Column-path report, all 10 papers | 27 pages still flagged by a geometry heuristic. Spot checks: figure-box pages read figure by figure; Adam p.3 (equations) garbles overlapping glyphs | Measured; flags are not proof of order |
| Title inference | RAG survey and Lost in the Middle titles now keep word spaces | Measured (regression tests) |
| Retrieval, local ONNX provider, 13 round-1 questions | Library Hit@5 0.923, MRR 0.885, Recall@5 0.846, nDCG@5 0.846. Scoped Hit@5 1.000, MRR 1.000, nDCG@5 0.970. These equal the round-1 recorded figures | Measured; gold labels are round-1 owner labels, not human-verified |
| Retrieval, hash provider (keyless) | Library Hit@5 0.923, MRR 0.744; scoped Hit@5 1.000 | Measured |
| Answers (`/qa`, extractive), 13 questions | Keyword presence on 5 questions with concrete values: 2 of 5 contain every value; gold papers cited for 10 of 13 | Measured; presence checks only, no human judgement |
| Answer correctness, completeness, faithfulness, citation correctness | Not established | Unverified: no human-verified judgements |
| Summary accuracy/coverage, comparison accuracy | Not established | Unverified: no human-verified judgements |
| Holdout (16 questions) | Not run: the questions concern the "Attention Is All You Need" paper, which is not in the supplied corpus | Not run |

Local embedding model: the Hugging Face and Chroma S3 hosts are blocked in this sandbox. The all-MiniLM-L6-v2 ONNX model and tokenizer were taken from the npm package `@maycombhq/embed-model` (a Xenova fp32 export whose pinned hashes name the upstream commit) and placed in Chroma's cache path. The four files Chroma only checks for existence (`config.json`, `special_tokens_map.json`, `tokenizer_config.json`, `vocab.txt`) are empty placeholders; the inference code reads only `model.onnx` and `tokenizer.json`. The upstream archive hash could not be checked here, so the weights are third-party-sourced and this is recorded as a limit.

Known limits found this round, not fixed:
- Retrieval misses for Q1, Q5 and Q7 in the QA check: the expected values exist in the extracted text (Adam's epsilon is written with a Unicode minus, so the keyword check also needs normalising), so the cause is passage selection, not extraction. Tuning on this development set would need a separate holdout first.
- Extractive answers are passage dumps, not synthesised answers; this is by design when no language model is configured.
- Years differ from the catalogue for Adam (ICLR 2015 against arXiv 2014) and SWE-bench (ICLR 2024 against arXiv 2023): a convention difference.

### Round 3 addendum: citations, summaries, unanswerable questions (same branch, 24 December 2026)

The brief's checks were run on the ten papers. Its requirement list is in [PROJECT_HISTORY.md](PROJECT_HISTORY.md#coverage-of-the-project-brief); the brief PDF itself is not in the package.

| Check | Result | Status |
|---|---|---|
| Citation verbatim check, /qa, 13 dev + 4 unanswerable questions (57 citations) | 35 exact on cited page, 13 partly verbatim, 9 not verbatim | Automatic; not a judgement of support |
| Summary and comparison citations (91) | 64 exact, 6 partly verbatim, 21 not verbatim | Automatic |
| Summary and comparison fields (96) | 91 filled, 5 "Not found in paper", 0 empty | Structure only |
| Unanswerable questions (4, author-written) | 2 refused, 2 answered with sufficient-evidence flag | Measured; defect |
| Summary/comparison factual accuracy, comparison accuracy, citation support | Not measured: human-verified ground truth required | Unverified |

Defects confirmed on the real papers (not fixed):
- **Unanswerable questions U1 and U2 answered.** "Transformer translation" batch size was answered from BERT's fine-tuning batch size (32), and a dollar-cost question was answered with unrelated passages; both returned `has_sufficient_evidence=True`. The vocabulary gate passes because each term occurs somewhere in the library. This is the limitation the gate's own docstring records. An earlier attempt at a stricter gate over-refused answerable questions, and there is no holdout to test a new one, so it is left open.
- **Missing spaces in body text.** The cardiovascular paper's page 1 reads "contains24,970": the PDF has the word break only as a positional gap between spans. A gap-aware block builder was tried; it changed no output on the corpus and broke table tests, so it was reverted (diff kept under scratchpad). The defect stays open and is the main cause of the "not verbatim" citations on that paper.
- **Title and abstract interleaved on paper 9 page 1.** Its title line and an abstract line are emitted together.
- **Figure- and equation-heavy pages** (27 flagged pages; Adam p.3) may still read out of order or with garbled glyphs.

Corrected earlier claims: the round-1 "unanswerable refused 4 of 4" does not hold for this corpus and these questions (2 of 4). The first citation check (25 exact, 32 not verbatim) used a stricter rule that failed on fragment joins and mid-word cut-offs; the historical file is kept.

Charts: `docs/evidence/visualizations/00_Consolidated_Evaluation_Dashboard.png` (all measured results and the unmeasured list) and `14`–`18`. Round-1 charts are in `graphs/round1_superseded/` with a README.

## Round 4: defect work and a frozen holdout (same branch, 24 December 2026)

Commits: `3ae24c9` (holdout frozen before tuning), `acb0c37` (citation checker, diagnosis tools), `5152318`
(leading-cut rule, comparison audit, negative control, round-4 records). Round-3 files are unchanged; round-4
files carry `round4` in their names. Offline suite: 413 passed, 1 deselected (`archive/test_results/test_results_round4.txt`).

### A. Unanswerable questions: investigated, not fixed

- Root cause (measured): when every distinctive question term occurs somewhere in the library, `answer_question`
  halves the hash threshold (`FULL_COVERAGE_SCORE_FACTOR`). Any loosely related passage then passes. U1 and U2 take that path.
- Probe (`docs/evaluation/results/answers/gate_probe_round4_term_coverage.csv`): the share of question terms in the
  top-1 passage does not separate the unanswerable questions from answerable development questions (U1 0.67, U2 0.40;
  D5 0.25, D9 0.50, D13 0.00). A coverage threshold strict enough for U1 would refuse about half of the answerable
  development questions. No change was kept.
- Holdout, one run, current gate: see below. Holdout is now **spent** and cannot be used to show a gate improvement.
- Open: a gate that refuses U1, U2 and the holdout misses needs a fresh holdout written before the change.
  The misses include answers from the wrong paper: H12 names "Lost in the Middle" but is answered from the ResNet paper.

### Frozen holdout (`docs/evaluation/results/holdout/`)

16 questions (8 answerable, 8 unanswerable) written against the ten papers and frozen in commit `3ae24c9`. Labels come from
case-sensitive text search, not human judgement. Run once, local ONNX, gate unchanged:

| Measure (keyword presence and paper-level only) | Result |
|---|---|
| Answerable sufficient | 7 / 8 |
| Gold paper cited (answerable) | 6 / 8 |
| Keyword present (answerable) | 4 / 8 |
| Unanswerable refused | 4 / 8 |

Wrongly answered unanswerable questions: H09 (latency in milliseconds), H11 (TPU, from BERT's text), H12 (weight decay,
from ResNet), H14 (dropout, from other papers). Per-question rows: `holdout_results_baseline_round4.csv`.

### B. Citation quality: checker limits fixed, real defects isolated

- The checker rejected a cut-off final word shorter than three letters ("b" for "by") and a word cut at the start of an
  excerpt ("cation" for "classification"). Two rules were added; each has tests, and the one-letter test fails on the previous checker.
- Negative control (`scripts/checker_negative_control.py`): one interior word corrupted, or the excerpt checked against a
  different paper. Accepted as exact: 0 of 57 (QA) and 0 of 91 (summary and comparison).
- Re-check of the round-3 QA citations on full excerpts (round-3 stored only 400 characters) reproduces 35 / 13 / 9 exactly.

| Citations | Round 3 (old checker) exact / partly / not | Round 4 (current) exact / partly / not |
|---|---|---|
| Question answers (57) | 35 / 13 / 9 | 55 / 0 / 2 |
| Summaries and comparisons (91) | 64 / 6 / 21 | 91 / 0 / 0 |

- The two remaining QA failures are on paper 09 page 1: `contains24,970`, a missing space from the extractor.
  Cause (measured): PyMuPDF's `text` mode, used by the fallback path, sometimes writes no separator between two lines
  when the first has no trailing space. A line-preserving variant changes word content on 67 of 217 pages, so it was not adopted.
- Paper 09 page 1 also interleaves title and abstract blocks, which affects the reading order of that page.
- Human judgement of whether each cited text supports its claim is **not measured**.

### D. Summaries and comparisons

- Comparison selection: each of the three comparisons returns rows covering exactly the two requested papers (6 of 6 rows each).
- Fields: 91 filled, 5 "Not found in paper", 0 empty. These are structure counts; they are not evidence of factual accuracy.
- Factual accuracy and coverage remain **not measured — human-verified ground truth required**.

### Not done in round 4

- C: the 27 flagged pages were not inspected individually; the missing-space and paper 9 interleaving defects were
  diagnosed but not fixed.
- A: no gate change; a new holdout is needed before one can be judged.

## Round 5: fresh evaluation, visualisation groups and submission decision (same branch, 24 December 2026)

Round 5 ran a new, frozen question set once, verified the corpus, recaptured the application screenshots, rebuilt the
charts from files, and wrote the submission decision in [`SUBMISSION_READINESS.md`](SUBMISSION_READINESS.md).
**Recommendation: NOT READY TO SUBMIT.**

### Corpus and inputs

- The ten original PDFs are in the supplied archive. The copies used here match it byte-for-byte (SHA-256, 10 of 10).
  Inventory with hashes, page counts and text yield: `docs/evaluation/datasets/corpus_inventory.csv` (217 pages, all
  with text). The PDFs are not committed (`*.pdf` is git-ignored).
- The assignment PDF is not available in this environment. Scope comes from the "Coverage of the project brief"
  section of [`PROJECT_HISTORY.md`](PROJECT_HISTORY.md).

### Automated tests

| Run | Result |
|---|---|
| Offline (`-m "not integration"`) | 414 passed, 1 deselected, 1 xfailed (`tests/test_side_by_side_table_order.py`, strict) |
| Integration (`-m integration`, real local ONNX model) | 1 passed |

Recorded in `docs/evaluation/results/test_results_round5.txt` and rendered as
`docs/evidence/screenshots/07_Test_Results.png` by `scripts/render_test_results.py`.

### Fresh evaluation (20 cases, frozen before the single run)

Cases are in `docs/evaluation/datasets/cases_frozen_round5.csv`; protocol in `docs/evaluation/reports/fresh_round5_protocol.md`;
per-case results and failure categories in `docs/evaluation/results/fresh_round5/`.

| Category | Automated outcome | Notes |
|---|---|---|
| Single-paper answerable (11) | 7 pass, 4 fail | Pass means the keyword was present, not that the answer is correct. Failures: passage selection (F02, F04, F07, F09). |
| Multi-paper (2) | 0 pass, 2 fail | Gold paper missing from the top 5 (F12 paper 09, F13 paper 06). |
| Unanswerable (7) | 4 refused, 3 answered | Answered: F15 (one absent term passes the 25% vocabulary rule), F16 (CIFAR-100 answered from CIFAR-10 text), F19 (dropout answered from unrelated text). |

Citation verbatim check on this run: 58 exact on the cited page, 1 not verbatim. Human verdict: **not measured**.

### Visualisation groups

`scripts/make_visualization_groups.py` writes six group figures from the result files (nothing typed in except the
status labels in group F): `docs/evidence/visualizations/A_pdf_processing.png`, `B_semantic_search.png`,
`C_rag_qa.png`, `D_structured_summaries.png`, `E_multi_paper_comparison.png` and `F_tests_and_evaluation_status.png`.
`scripts/make_evaluation_charts.py` regenerates the consolidated dashboard `00_Consolidated_Evaluation_Dashboard.png`
and charts 15–18. Chart 14 comes from `scripts/make_retrieval_graph.py`.

### Recorded discrepancy

The round-4 summary JSON (`results/summaries/summary_and_comparison_round4.json`) records summary and comparison
citation checks as 89 exact and 2 not verbatim (91 total). Its per-row CSV in the same folder records 91 exact,
0 not verbatim (57 summary citations, 34 comparison citations). The JSON was not regenerated from the CSV in this round,
and the CSV is treated as the row-level record. Regenerating the JSON from the CSV is a listed follow-up.

### Changes to the evaluation layout

Files were moved, not copied or deleted, and every move is listed in `docs/evaluation/MOVE_LOG.csv`:

- Frozen inputs: `docs/evaluation/datasets/`. Measured outputs: `docs/evaluation/results/{retrieval,answers,citations,extraction,summaries,holdout,fresh_round5}/`.
- Protocol notes: `docs/evaluation/reports/`. Superseded rounds 1–4 material: `archive/`, with an inventory.
- Dashboards and charts: `docs/evidence/visualizations/`. Current screenshots: `docs/evidence/screenshots/`.

### What round 5 does not establish

- Answer correctness, completeness, faithfulness, citation support, summary accuracy and comparison accuracy: not measured.
- Any improvement in the answer gate: none was made. The holdout remains spent.
- Assignment brief compliance: not verified (brief not available).

## Round 6: cross-paper retrieval, identifiers, and a new frozen set (24–25 December 2026)

Changes: cross-paper questions retrieve paper by paper; identifiers such as `CIFAR-100` must occur in the searched
papers; British/American `-is-` spellings match; some run-on words are split.

Overall pass count on the new frozen set, same questions on both code versions: local embeddings 20/32 (Round 5,
`4e3653e`) to **26/32**; hash embeddings 22/32 to 24/32.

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

Retrieval, 22 queries with gold papers (local / hash): Hit@5 1.00 / 1.00, Recall@5 0.909 / 0.932, Precision@5
0.882 / 0.709, MRR 0.966 / 0.888, nDCG@5 0.907 / 0.883. Definitions are in `scripts/measure_round6.py`.
Development set (13 earlier questions): gold paper cited 11/13 (Round 4: 10/13).

Tests: 426 passed, 2 expected xfails (offline); 1 passed (integration). See
[`test_results_round6.txt`](evaluation/results/round6/test_results_round6.txt).

### Round 6 limits

- The Round 6 set (`evaluation/datasets/cases_frozen_round6.csv`) was written from the papers' text by the same
  developer that wrote the fixes, after the fix commit (`4af0bfe`) and before its first run (`c35409c`). It is frozen
  and was not tuned against, but it is **not blind and not human-verified**, and it is small (32 cases). Its cross-paper
  questions mostly name papers by title words, which suits the title-match ranking.
- Still failing (local model): N02, N06, N07, N12 (the answer lacks the expected value, although the gold paper is
  cited); N24, N26 (unanswerable but answered); N08 has one excerpt that is not verbatim.
- Hash embeddings: overall 22/32 to 24/32, but N13 (answerable) and N29 (cross-paper) pass on Round 5 code and fail on Round 6.
- A single absent ordinary word still does not cause refusal (strict xfail in `tests/test_absent_term_gate.py`).
- Extraction: side-by-side tables can merge (RAG p.8, SWE-bench p.5; strict xfail) and a figure caption can
  interleave (SWE-bench p.7). 27 pages remain flagged by the reading-order heuristic.

Evidence: `evaluation/results/round6/`. Charts: `evidence/visualizations/` (`00` dashboard and `R6_1`–`R6_8`).
Earlier charts named in previous rounds are now in `archive/graphs/round5/` (in the final ZIP, not in Git).
The statements above that describe `00`, `14`–`18` and A–F refer to those archived files.

`scripts/make_evaluation_charts.py` and `make_visualization_groups.py` rebuild the archived round-5 charts; do not run them for current figures (use `make_round6_charts.py`).
