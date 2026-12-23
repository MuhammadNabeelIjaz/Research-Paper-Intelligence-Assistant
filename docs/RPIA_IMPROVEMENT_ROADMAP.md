# RPIA – Accuracy Improvement: roadmap

Status: the v0.1.0 implementation and first evaluation are complete. This work has not started.

Baseline: `v0.1.0`, [evaluation round 1](evaluation/README.md). Nothing below is implemented; each item needs
owner approval. Paths are under `src/research_assistant/`.

**Status words.** *Confirmed*: reproduced on the code and real papers. *Observed*: the symptom is in the
evaluation data, the cause is not established.

## Priority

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

## 1. Values cut off by the snippet limit (confirmed)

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

## 2. Only three passages reach the answer (confirmed)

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

## 3. Two-column pages are interleaved (confirmed)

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

## 4. Refusals triggered by wording (confirmed)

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

## 5. Relevant passages not retrieved (observed)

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

## 6. Multi-paper questions cover one paper (observed)

- **Evidence:** Q11 retrieved five passages from paper 07 and none from 06; Q12 cited 06 and 07, not 04.
- **Files:** `rag/service.py` (`answer_question`), `search/service.py`.
- **Root cause:** partly established: library-wide retrieval has no per-paper quota, and "paper 06" is not
  mapped to any document. The `/compare` path does take evidence per paper.
- **Solution:** when two or more papers are selected or named by title, retrieve for each. Numbered references
  come from this dataset's file names, so decide whether the product should understand them.
- **Tests:** two-paper question returns citations from both.
- **Expected:** Q11 cites both papers.
- **Risks:** forcing coverage can add irrelevant passages.

## 7. Weak summary and comparison fields (observed)

- **Evidence:** summaries 55/120; `method` and `dataset` often pick related work, tables or fragments.
- **Files:** `rag/evidence.py` (`select_field_evidence`, `FIELD_SPECS`).
- **Root cause:** not established. Sentences are chosen by cue words and section bonuses; column mixing explains
  part of it (BERT).
- **Confirm first:** rescore after item 3, then log the candidate scores for each field scored 0.
- **Solution:** likely stronger section preference and excluding tables and related work.
- **Tests:** one case per confirmed failure type. **Expected:** higher scores on the same scale.
- **Risks:** endless rule tuning. An LLM (item 9) may be the better route.

## 8. Lost spaces in titles (observed)

- **Evidence:** `Retrieval-AugmentedGenerationforLarge LanguageModels:ASurvey`, `CANLANGUAGEMODELSRESOLVE`.
- **Files:** `documents/metadata.py`, `documents/processor.py`.
- **Root cause:** not established; small-caps or letter-positioned titles are a guess.
- **Solution:** after inspecting the PDF spans, rebuild spaces from character gaps.
- **Tests:** generated PDF with the same construction. **Expected:** both titles match the catalogue.

## 9. Real LLM, performance and reliability

- Before any Gemini run, replace the retired default models (`gemini-2.0-flash`, `text-embedding-004`; see
  [LIMITATIONS.md](LIMITATIONS.md)).
- No LLM provider has been evaluated, so grounding, claim checking and citation behaviour with generated text
  are unknown. With a key, evaluate it as a separate configuration. A better model will not repair missing or
  interleaved evidence.
- Median search 0.41 s and answer 0.46 s on one CPU without an LLM: no measured performance problem.
- Known limits, not exercised by the evaluation: approximate search above 10,000 chunks, serialised uploads,
  no OCR ([LIMITATIONS.md](LIMITATIONS.md)). Windows, Python 3.11, Gemini embeddings and browsers are untested.

## Measuring improvement

1. Keep round 1 unchanged. Add `evaluation/round-2_<version>/` with the same questions, papers, model, top-5,
   scoring rules and commit hash. Ideally the student checks a sample of the judgements in both rounds.
2. Before changing code, write a holdout set and do not tune on it. The 16 unrun questions in
   [EVALUATION.md](EVALUATION.md) are one start; they use two other papers. Add unanswerable ones.
3. One defect per `fix:` commit with its regression test on a `fix/` branch, following
   [the conventions](GIT_WORKFLOW_AND_COMMIT_CONVENTIONS.md).

## Needed from the owner

Submission deadline, time available, and whether an LLM API key is available.
