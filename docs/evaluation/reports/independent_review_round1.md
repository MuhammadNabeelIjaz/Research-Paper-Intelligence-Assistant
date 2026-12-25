# RPIA — Final Independent Review

**Project:** Research Paper Intelligence Assistant (RPIA), version 0.1.0
**Package reviewed:** `ebc06415-Research-Paper-Intelligence-Assistant-main.zip`, SHA-256 `f0a23e37daa6ba9087ccf2c68f9760aef27880e9025161bb1ebe5fa21c545d8b`
**Remote named by the owner:** https://github.com/MuhammadNabeelIjaz/Research-Paper-Intelligence-Assistant (not contacted; the review is of the ZIP only)
**Method:** read-only. The original ZIP was not modified. The archive was extracted to a scratch folder, and all runs were made on copies.

---

## 0. Scope and limits of this review (read first)

- **Integrity:** the ZIP passes `unzip -t` with no errors.
- **Not in the package:** the original brief (the README says it is "not included"), a `.git` directory, any research PDFs (except one test fixture), the `RPIA_REAL_RESEARCH_PAPERS` PDFs, and the private evaluation logs. Requirements were therefore checked against the owner's own brief-coverage table in `docs/PROJECT_HISTORY.md`, not against the brief itself.
- **What I ran:** `pip install -e ".[dev]"` (succeeded, with setuptools deprecation warnings); the offline pytest suite (374 passed, 1 deselected); the integration test (failed, because the model host is blocked in this sandbox); the evaluation CSVs re-derived numerically; a smoke test of the FastAPI app with the fixture PDF.
- **What I did not do:** run the Streamlit UI; run any real LLM or the local MiniLM model; re-judge any answer, citation or summary; read every line of the largest modules. I read `rag/service.py`, `rag/evidence.py`, `documents/processor.py` and `api/app.py` only through targeted searches, not end to end. I did not read `ui/app.py` or `docs/USER_GUIDE.md` in full. Two parallel sub-agent code audits were started but stopped on an API rate limit before they finished, so I have not used their output.
- Environment: Python 3.13.18 in my venv (the owner's recorded run used 3.12.3).

---

## 1. Verified results

| Check | Result | How verified |
|---|---|---|
| ZIP integrity | Pass | `unzip -t`, SHA-256 recorded |
| Offline test suite | **374 passed, 1 deselected** (28 s) | Ran `pytest -m 'not integration'` on a copy |
| Test-file / function counts | 31 files, 267 `def test_`, 375 cases collected | Counted with grep and `--collect-only` |
| Integration test (real MiniLM model) | **Fails here** with `EmbeddingError`; proxy blocked `chroma-onnx-models.s3.amazonaws.com` | Ran `pytest -m integration`. Docs call this an environment limit; I agree it is not reproducible here |
| Install | Succeeds; setuptools warns that `project.license` as a TOML table is deprecated and will stop building after 2027-Feb-18 | `pip install -e ".[dev]"` |
| App starts; health, upload, list, QA | Pass (with hash embeddings and extractive LLM, since the local model is blocked) | FastAPI TestClient on loopback, fixture PDF |
| Retrieval, paper level (library) | First correct paper ranked 1st: **11/13**; all gold papers in top 5: **10/13** | Re-derived from `retrieval_paper_level.csv` |
| Retrieval, paper level (scoped) | **13/13** ranked 1st; **12/13** all gold in top 5. **These scoped figures are not stated in the docs** | Re-derived from the same CSV |
| Derived metrics not in docs | MRR (library) = 11.5/13 ≈ **0.885**; Hit@5 "any gold paper" (library) = 12/13 ≈ 0.923; scoped MRR = 1.0. nDCG not computed. These are paper-level, using the owner's gold labels | Computed by me from the CSV |
| Response times (n = 15, one run) | Search median **0.409 s**, QA median **0.457 s** | Re-derived from `response_times.csv` |
| Column-interleave flags | **17 pages flagged in 6 of 10 papers** (BERT 5, Lost-in-the-Middle 5, RAG Survey 3, ResNet 2, cardiovascular 1, pneumonia 1) | Re-derived from `column_interleave_check.csv` |
| Metadata vs catalogue | Titles match except spacing defects in papers 04 ("Middle:How"), 07 and 08; years differ for 01 and 08 (explained by arXiv version) | `metadata_vs_catalog.csv` |
| Accuracy headline (0/13 fully correct; 55/120 summary; 22/48 comparison; 135/138 quotes at 90% words; 13/22 manual citations) | **Not reproducible from the package.** The underlying judgement files are held privately by the owner | Checked the file list; only the CSVs above exist. The graph PNG shows the same numbers, but a graph is not evidence |

**The docs' own headline is honest and matches what can be checked:** answers are weak in the only evaluated configuration.

---

## 2. Requirements coverage

The owner's coverage table (`PROJECT_HISTORY.md` §§1–12) marks most core requirements as implemented. From the code and tests I can confirm that the features exist. I could not confirm they meet the brief's quality bar, because the brief is absent and no LLM was run.

- **Implemented and exercised:** upload (up to 20 PDFs per request), library, duplicate detection, retry, delete, semantic search with paper and year filters, Q&A endpoint with citations and an insufficient-evidence flag, six-field summaries, six-dimension comparison, FastAPI endpoints, Streamlit UI (not run by me), SQLite, ChromaDB, optional auth.
- **Present but not meeting the owner's own bar:** cross-paper question Q11 cites only one of its two papers (the owner's own finding); summaries 55/120; comparisons 22/48.
- **Present but never tested as designed:** the generative RAG path. The default `LLM_PROVIDER=extractive` returns text assembled from passages, not a model answer. No Gemini, Groq, OpenRouter or Hugging Face call was made.
- **Missing or not done:** screen-recorded demo (owner says so); export of summaries or comparisons (stretch goal, not built); per-claim coverage score (not built).

**Verdict on coverage: most features exist; the quality requirements are not demonstrated.**

---

## 3. Technical review

### 3.1 Architecture
Two processes (FastAPI backend and a stateless Streamlit client), SQLite for metadata, ChromaDB for vectors, PDFs on disk, one composition root (`api/container.py`). Layering is clear and the docs describe it accurately. Verified: providers are chosen by factory functions with no silent substitution (`search/embeddings.py:160-181` raises on an unknown provider and does not fall back). Good.

### 3.2 Code quality
About 7,600 lines of source and 5,100 lines of tests. Some modules are very large: `documents/processor.py` (927 lines), `rag/service.py` (819), `rag/evidence.py` (588), `api/app.py` (464). Naming and structure are clear. Heavy use of rule-number comments (`D9-01`, `D10-06`, `D13-04`) refers to a tracking log that is not in the repo, so those comments are opaque to a reader. Rule-based heuristics (column clustering, title inference, sentence selection, conflict keywords) dominate the logic.

### 3.3 PDF processing
- Uses PyMuPDF with validation, a form-expansion limit, unreadable-text detection, and a quarantine for rejected files.
- **Confirmed defect:** two-column layouts are interleaved. The owner's CSV flags 17 pages in 6 papers. The owner's own note says short centred title lines cross the column gutter and force a fallback to plain sorting on BERT p.1 and RAG Survey p.1 (`documents/processor.py`, `_cluster_columns_by_xgap`, `_extract_page_text_in_reading_order`). I did not re-trace the cause.
- **Confirmed defect:** title spacing loss on papers 04, 07 and 08. The owner's roadmap lists only 07 and 08, so paper 04 is a small omission in the owner's list.
- No OCR (out of scope per brief). Scanned PDFs will fail or produce empty text.

### 3.4 Chunking
Section- and page-aware, with overlap and page/section metadata (`chunking/chunker.py`). I did not re-run chunk-boundary tests beyond the suite, which passes.

### 3.5 Embeddings and retrieval
- Default local embedding is `all-MiniLM-L6-v2` via ChromaDB's ONNX function. **Not exercised in my run** (blocked model host). The owner's integration test fails without the cache, and the owner used an npm-packaged model file whose other files were not hash-checked (disclosed in the docs).
- Exact re-ranking up to 10,000 candidates, then HNSW (`search/vector_store.py:22, 259-262`). The 10,000 ceiling is disclosed.
- Hybrid lexical filter only for the hash provider (disclosed).
- Retrieval quality on 13 answerable questions: good at paper level (see §1). Passage-level precision@5 = 0.25 (owner's judgement; not reproducible). This is the main retrieval weakness, and the owner's roadmap item 5 says so.

### 3.6 RAG implementation
- Prompt delimiting is real: `rag/prompts.py:15` replaces runs of three or more `<` or `>` with spaces, so PDF text cannot close the `<<<END PASSAGE>>>` block. Verified.
- **Verified:** the extractive answer uses only the first three passages (`rag/service.py:443`; summaries use `body_chunks[:3]` at line 464). The owner documents this as a known limit (roadmap item 2).
- **Verified:** when the LLM is unavailable, responses are marked `used_fallback_mode=True` (`rag/service.py` at several points). Good.
- **Verified:** the grounding verifier fails closed (`rag/verifier.py:51-52`) and is off by default (`GROUNDING_VERIFIER=off`).
- A keyword "possible conflicts" heuristic (`rag/service.py:569-662`) can label papers as conflicting on keyword overlap alone. It is marked as a heuristic in the warning text, but it is still a weak signal.

### 3.7 Answer and citation quality
- Owner's manual check (not reproducible): 9 of 22 sampled citations were garbled on the correct page, 13 correct, none on a wrong page. Quoted words: 135/138 at 90%, but only 105/138 in 6-word-run order.
- Fully correct answers: **0/13** library, **0/13** scoped. Partial or failed: 5/8 library, 6/7 scoped. These come from one AI reviewer (Claude) and the owner did not check them. The docs say so explicitly.
- Wrong refusals on answerable questions Q8 and Q10 (library), plus Q12 and Q13 (scoped). Refusals keyed to question wording (`sit`, `acknowledge`, `imply`) are a confirmed stemmer and stop-word defect (`rag/evidence.py`; owner roadmap item 4).

### 3.8 Structured summaries
55/120 field scores (46%); BERT scored 0 mainly because of column interleaving. `method` and `dataset` often pick related-work or table text. Owner-judged, not reproducible.

### 3.9 Multi-paper comparison
- Good engineering point (verified): model-reported conflicts are kept only if both evidence quotes (at least 12 characters, normalised) appear literally in the retrieved passages (`rag/evidence.py:565-587`).
- Limitation: a verified quote proves the words exist, not that the two papers actually conflict. That check needs the optional verifier, which is off by default (`rag/service.py:770`, `_verifier is not None`).
- Q11 in the owner's round 1 cites one of two papers (retrieval CSV confirms the gold set is {6, 7} and the top 5 contains only 7).

### 3.10 FastAPI endpoints and Streamlit UI
- Routes match the documented table (`/health`, `/documents*`, `/search`, `/qa`, `/summaries/{id}`, `/compare`, `/quarantine*`). Error mapping is in place.
- Upload limits verified: read `max_pdf_size_bytes + 1` (`api/app.py:186`), cap of 20 files (`api/app.py:88, 181`), a process-wide `upload_lock` (`api/app.py:108, 192`).
- Smoke test: `/health` 200; upload of the fixture 200 (1 succeeded); `/documents` 200; `/qa` 200 with `has_sufficient_evidence=False`. The fixture is near-empty, so this shows the path works, not answer quality.
- The UI (`ui/app.py`) was not run by me.

### 3.11 Database and data management
SQLite with a schema version (`PRAGMA user_version`), migrations, cascade delete, and stored PDF paths made portable (tested in `test_portable_file_paths.py`, which passes). Re-index failure restores previous chunks (`search/service.py:83` calls `restore_chunks`). I checked the call site, not the full rollback path.

### 3.12 Error handling and security
Verified in code:
- **API auth:** `hmac.compare_digest` for the bearer token (`api/auth.py:37`). With no token set, only loopback clients are accepted (`api/auth.py:26-32, 54`). Verified that the check uses the socket peer address, not a forwarded header.
- **UI auth:** password compared with `hmac.compare_digest`; a process-wide failure counter with a lockout (`ui/auth.py:20-39`). Session expiry is enforced (`ui/auth.py:86-96`). Startup refuses an API token without a UI password (documented; config checks in `ui/auth.py:60`).
- **Host header allow-list** is implemented (`api/security.py`; smoke test returned 400 for an unlisted host).
- **Secrets:** `.env` ignored; only `.env.example` tracked with empty secret values.

**Concerns:**
- The lockout is shared across all UI sessions, so one attacker can lock out a legitimate user for the lockout period. Low severity for a single-user tool.
- Gemini defaults are **retired** (verified): `gemini-2.0-flash` (`rag/llm.py:32, 176`) and `text-embedding-004` (`search/embeddings.py:123`). Google's deprecations page lists `gemini-2.0-flash` shutdown as June 1, 2026 and `text-embedding-004` as January 14, 2026. The project's own docs say this. The default LLM setting avoids the problem, but any user who switches to Gemini will get errors until they set new model names.
- The Hugging Face endpoint `https://api-inference.huggingface.co/...` (`rag/llm.py:129`) is untested and I did not verify that it is current.

### 3.13 Testing and evaluation methodology
- **Strength:** 374 offline tests pass on a reproduction, and they cover security, limits, recovery and deletion consistency. Test file names are descriptive.
- **Weakness:** most tests use fakes or a stand-in embedding model; only one test touches the real model, and it cannot run here.
- **Weakness:** evaluation round 1 is 15 questions (13 answerable), one AI judge, no independent human check, no holdout run, single-run timings. The docs say all of this openly, which is to the owner's credit. It does mean the answer-quality numbers are not evidence of correctness.
- **Weakness:** the evaluation PDFs and judgement logs are not in the package, so the headline numbers cannot be reproduced from what was submitted.
- **Minor drift:** the graph and docs say "372/372 tests"; the current suite is 374 and the docs also say 374 elsewhere. The graph is labelled as a round-1 snapshot, but the bar still reads as current.

---

## 4. Ratings (out of 10)

| Category | Score | Reason |
|---|---|---|
| Project requirements coverage | **6** | Most features exist and run. Quality requirements (answer, citation, comparison, summaries) are not met by the owner's own measures, and the brief is not in the package to confirm the rest. |
| Architecture | **7** | Clean two-process design, composition root, swappable providers with no silent substitution. Some very large modules. |
| Code quality | **7** | Readable and well tested, with clear error types. Heavy heuristics and opaque rule-ID comments referring to a missing log. |
| PDF processing | **5** | Works for single-column papers; confirmed column interleaving on 6 of 10 papers and title-spacing loss. Good validation and quarantine. |
| Embeddings and retrieval | **5** | Paper-level ranking is good on 13 questions (11/13 and 13/13 scoped); passage-level precision@5 is 0.25; local model unverified here. |
| RAG implementation | **5** | Real grounding guards (delimiting, quote validation, fail-closed verifier), but the default extractive mode uses three passages, and no LLM path was ever run. |
| Answer and citation quality | **3** | 0/13 fully correct (owner's judgement, not reproducible); wrong refusals; garbled citations. Owner states this plainly. |
| Summarization | **3** | 55/120 (46%); BERT scored 0. Owner's judgement. |
| Paper comparison | **3** | 22/48; the cross-paper question cites one paper; conflict check verifies quotes but not the conflict itself (verifier off by default). |
| API and UI | **7** | Endpoints match the docs and behave as described in the smoke test. Auth and host checks are sound. UI not run by me. |
| Testing and evaluation | **5** | Strong, reproducible offline suite (374 passing). Evaluation is small, single-judge, and its data is not in the package. |
| Documentation | **7** | Unusually candid and detailed, and largely accurate. Drift: test counts, a PDF claim the ZIP does not support, and a missing-log dependency. |
| Security and reliability | **7** | Verified constant-time comparisons, loopback default, host guard, upload caps and quarantine. Deprecated default Gemini models; shared UI lockout; setuptools deprecation. |
| **Overall project quality** | **5** | Solid engineering and honest documentation, held back by weak answer quality, a non-generative default path, and evidence that cannot be reproduced from the submission. |

---

## 5. Remaining problems

Severity: **Critical** = blocks the stated purpose or misstates the work; **High** = a headline requirement is not met or a claim is unsupported; **Medium** = a real defect with limited scope; **Low** = minor.

### Critical
1. **Project history was reconstructed, and dates were rewritten.** `PROJECT_HISTORY.md` says commit dates on `main` are "planned dates set by an unapproved `filter-branch` rewrite and must not be presented as development dates", and that original commits are not available. The ZIP has no `.git`, so none of the history can be checked. *Why it matters:* the academic record of the work is not what the commit log appears to show. *Verify:* `ls -la` shows no `.git`; the docs say so. *Recommendation:* tell the supervisor and institution exactly what happened before submission, and do not present the commit timeline as the development timeline. *Expected effect:* removes an integrity risk, not a code defect.

### High
2. **Evaluation results cannot be reproduced from the package.** The docs say ten evaluation PDFs and two sample PDFs are "in the supplied package but git-ignored". The ZIP contains only one test fixture. The judgement CSVs and logs are "held privately". *Verify:* `unzip -l` shows no `*.pdf` outside `tests/fixtures`. *Recommendation:* submit the papers (or their catalogue links and hashes) and the judgement tables, or state clearly in the report that the accuracy results are the owner's unverified judgement. *Expected effect:* makes the headline numbers checkable.
3. **Answer quality is weak, and the generative RAG path was never run.** 0/13 fully correct; the default extractive mode quotes only the first three passages (`rag/service.py:443`). *Recommendation:* run at least one real LLM configuration on the same 15 questions (the owner has the questions and corpus) and report it as a separate configuration, as the docs suggest. *Expected effect:* shows whether the RAG requirement works as designed.
4. **One AI judge for all quality scores.** *Recommendation:* have a human re-judge a sample of 20 answers and report agreement. *Expected effect:* turns the judgement into evidence.
5. **Two-column interleaving (confirmed).** 17 pages in 6 papers; BERT summary 0. *Verify:* `column_interleave_check.csv`. *Recommendation:* treat gutter-crossing title blocks as spanning blocks (owner's own proposal). *Expected effect:* better citations and summaries; re-index needed.
6. **Only the first three passages reach the extractive answer** (`rag/service.py:443`). *Recommendation:* choose sentences across all top passages within a length budget (owner's roadmap item 2). *Expected effect:* fixes Q5 and Q7-type misses.

### Medium
7. **Cross-paper question cites one paper (Q11).** The gold set is {6, 7}; the top five are all from 7 (`retrieval_paper_level.csv`). *Recommendation:* per-paper retrieval when two or more papers are named (roadmap item 6).
8. **Passage-level retrieval weak** (precision@5 0.25 by owner's judgement). Not reproducible here; roadmap item 5.
9. **Refusals triggered by question wording** (`sit`, `acknowledge`, `imply`), from a stemmer inconsistency. Owner's roadmap item 4.
10. **Conflict check verifies quotes, not conflicts.** `rag/service.py:770` runs the verifier only if configured; otherwise a verified quote pair is reported as a conflict. The warning text says "whether they really conflict was not verified", which is honest, but the output still looks like a finding. *Recommendation:* label such conflicts as "quotes found, conflict not assessed" unless the verifier ran.
11. **Keyword "possible conflicts" heuristic** (`rag/service.py:569-662`) can flag conflicts from keyword overlap alone. *Recommendation:* drop it from the headline or show it only with a caveat.
12. **Retired default Gemini models** (`rag/llm.py:32, 176`; `search/embeddings.py:123`), verified against Google's deprecation page. *Recommendation:* replace defaults with current models, or require `LLM_MODEL` and `EMBEDDING_MODEL` to be set.
13. **Title spacing loss** on papers 04, 07 and 08 (`metadata_vs_catalog.csv`). Paper 04 is missing from the owner's roadmap item 8.
14. **Unverified: the Hugging Face endpoint** (`rag/llm.py:129`) has not been tested and may be out of date (owner says so).
15. **Integration test cannot run without internet and cached model** (environment; reproduced here). *Recommendation:* ship the model hash and a documented offline install, or mark it as a manual check.

### Low
16. **Packaging deprecation:** `pyproject.toml` uses `license = { file = ... }`; setuptools warns it will stop building after 2027-Feb-18. Use an SPDX string plus `license-files`.
17. **Test runner in runtime requirements:** `requirements.txt` includes `pytest`, which is a dev dependency.
18. **Shared UI lockout** (`ui/auth.py:20-39`): one attacker can lock out all UI sessions for the lockout period. Acceptable for a single-user tool.
19. **Documentation drift:** graph 00 and graph 10 show "372/372" tests; the current suite is 374. The docs' statement that PDFs are in the package is not true of the ZIP.
20. **Scoped retrieval numbers (13/13 and 12/13) are in the CSV but not in the docs.** The docs report library-only numbers without saying so.
21. **Uniform timings from one run** (search ≈ 0.41 s on all 15 questions). No repeat runs, so no variance is reported.
22. **Opaque rule IDs** (`D9-01`, `D13-04`, `Stage 14`) refer to a tracking log that is not in the repo.

---

## 6. Final verdict

**1. Is this a complete and professional RAG project?**
It is a complete *pipeline* with professional-quality engineering in the parts I could check: validation, quarantine, auth, limits, tests that pass, and clean structure. It is not yet a *working* RAG answer system by its own measures: answer quality is weak, and the generative path was never run. Partly.

**2. Does it satisfy the original project requirements?**
Most features are present and run. The quality requirements (correct answers, citation accuracy, summaries, comparisons) are not demonstrated, and the brief itself was not supplied, so a full check is not possible. Partly.

**3. Is it ready for university submission?**
Not as currently packaged, for two reasons. First, the git history has been reconstructed and its dates rewritten, and the owner should disclose this to the supervisor. Second, the evidence the report cites (papers and judgement tables) is not in the package. With the history disclosure made, and with the evaluation limits stated plainly as the docs already do, it could be submitted as an honest prototype with weak accuracy. That is a judgement for the owner and supervisor, not for me.

**4. Strongest technical achievements**
- A coherent, documented two-process architecture with a single composition root and no silent provider substitution.
- Grounding guards that are actually implemented: delimited untrusted text, literal quote validation for conflicts, a fail-closed verifier, and explicit fallback flags.
- Security basics done properly: constant-time comparisons, a loopback default, a host allow-list, upload caps, quarantine.
- A reproducible offline suite of 374 tests that passes.
- Unusually candid documentation that states its own weaknesses.

**5. Biggest weaknesses**
- Answer quality: 0/13 fully correct, and the default extractive path uses three passages.
- Two-column PDFs are interleaved, which damages citations and summaries.
- Evaluation is small, judged by one AI reviewer, and its data is not in the package.
- The generative RAG path, the core of the brief, has never been run.
- Provenance: reconstructed git history.

**6. What would raise the score**
1. Disclose the history reconstruction and submit the evaluation inputs (papers, judgements) or label the results as unverified. (Biggest single gain.)
2. Run one real LLM configuration on the existing 15 questions and report it separately.
3. Fix the three-passage limit and the snippet cut-off (roadmap items 1–2).
4. Fix column interleaving (roadmap item 3), then re-measure summaries and citations.
5. Get a human to re-judge a sample of answers and report agreement.
6. Replace the retired Gemini defaults and the packaging deprecation.

**7. Overall score: 5/10.**
Good engineering and honest documentation, held back by weak answers, an untested generative path, and evidence that cannot be checked from what was submitted.

---

## Appendix: commands and files used

- Extraction and integrity: `unzip -t`, `sha256sum`; extraction to the scratch folder.
- Tests: `pytest -p no:cacheprovider -o addopts="-m 'not integration'"` on a copy; `pytest -m integration` on a copy (failed, blocked model host).
- Derived metrics: `/…/scratchpad/check_eval.py` (run with `python -I`) on `docs/evaluation/*.csv`.
- Smoke test: `/…/scratchpad/smoke.py` (FastAPI TestClient, loopback client, scratch data directory).
- Deprecation check: Google Gemini API deprecations page (WebFetch).
- Source files verified by targeted search: `rag/prompts.py:15`, `api/auth.py:26-54`, `ui/auth.py:20-96`, `api/app.py:88, 108, 181-192`, `search/embeddings.py:123, 160-181`, `search/vector_store.py:22, 259-262`, `rag/evidence.py:565-587`, `rag/verifier.py:51-52`, `rag/service.py:443, 464, 569-662, 770`, `rag/llm.py:32, 129, 176`, `core/config.py`.
