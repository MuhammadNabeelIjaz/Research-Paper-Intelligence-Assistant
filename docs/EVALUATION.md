# Evaluation Methodology and Question Set

The project brief (Section 8) asks for 10–20 questions, manually judged for retrieval relevance and
citation correctness, plus notes on the results. **No such question set or notes were found in the
uploaded project archive.** This document provides a starter set built against the two sample papers that
ship with the project (`docs/sample_papers/`), so the retrieval and citation checks the brief asks for can
actually be run.

This file defines the methodology and the questions. **It does not contain results** — the questions have
not been run against a live deployment as part of this documentation pass, consistent with not claiming
tests were executed when they were not. Run the questions below against your own running instance and
record the outcomes in the result table at the end.

## Methodology

For each question:

1. Submit it via `POST /qa` (or the Streamlit **Q&A** tab), scoped as noted.
2. **Retrieval relevance** — judge whether the passages the system retrieved (visible via
   `POST /search` with the same query, or the citations returned by `/qa`) are actually relevant to the
   question. Record `Relevant` / `Partially relevant` / `Not relevant`.
3. **Citation correctness** — open the cited page of the cited PDF and confirm the cited claim is actually
   supported there. Record `Correct` / `Incorrect` / `Unverifiable`.
4. For questions marked "expect insufficient evidence," confirm the system returned the
   `INSUFFICIENT_EVIDENCE` marker (or `has_sufficient_evidence: false`) rather than a fabricated answer.

## Question set (16 questions)

### Single-paper questions — *Attention Is All You Need* (Vaswani et al., 2017)

1. What architecture does this paper propose for sequence transduction?
2. What is the purpose of multi-head attention, according to this paper?
3. What datasets were used to evaluate the model, per the paper?
4. What positional encoding method does the paper use, and why?
5. What are the reported BLEU scores for the proposed model on the tasks evaluated?

### Single-paper questions — *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks* (Lewis et al., 2020)

6. How does the RAG model combine a parametric and a non-parametric memory component?
7. What retriever does the paper use to fetch supporting documents?
8. What tasks were used to evaluate RAG in this paper?
9. What are the two RAG formulations (model variants) described in the paper?

### Cross-paper questions — whole library

10. Do both papers use an attention mechanism, and if so, how does each paper describe its role?
11. Compare how each paper evaluates its proposed method — what metrics or benchmarks does each use?
12. Which of these two papers, if either, discusses retrieval over an external knowledge source?

### Conflicting-findings probe

13. Do these two papers report consistent or conflicting claims about the limitations of purely
    parametric (non-retrieval) language models? (Expected: the system should report whatever it finds in
    the retrieved evidence, including stating there is no direct conflict if that is what the evidence
    shows, rather than inventing a disagreement.)

### Unanswerable / insufficient-evidence questions (expect `INSUFFICIENT_EVIDENCE`)

14. What was the model's performance on the SQuAD 2.0 benchmark? *(Neither paper evaluates on SQuAD 2.0;
    expect the system to say the evidence is insufficient rather than guess a number.)*
15. Who funded this research project, and what was the total grant amount? *(Funding amounts are not the
    kind of detail either paper reports; expect insufficient evidence rather than a fabricated figure.)*

### Metadata-gap probe

16. What is the publication venue (conference/journal) and page count of each uploaded paper, exactly as
    extracted by the system (via `GET /documents`)? Confirm any field the system could not confidently
    extract is reported as unknown/null rather than guessed, and check the `*_source` fields
    (`title_source`, `authors_source`, `year_source`) to see whether each value came from embedded PDF
    metadata or was inferred from the text.

## Result log (fill in after running the questions above)

| # | Question (short) | Scope | Retrieval relevance | Citation correctness | Notes |
|---|---|---|---|---|---|
| 1 | Proposed architecture | Attention paper | _(fill in)_ | _(fill in)_ | |
| 2 | Multi-head attention purpose | Attention paper | | | |
| 3 | Evaluation datasets | Attention paper | | | |
| 4 | Positional encoding | Attention paper | | | |
| 5 | BLEU scores | Attention paper | | | |
| 6 | Parametric + non-parametric memory | RAG paper | | | |
| 7 | Retriever used | RAG paper | | | |
| 8 | Evaluation tasks | RAG paper | | | |
| 9 | RAG model variants | RAG paper | | | |
| 10 | Attention in both papers | Whole library | | | |
| 11 | Evaluation metric comparison | Whole library | | | |
| 12 | Retrieval over external knowledge | Whole library | | | |
| 13 | Conflicting-findings probe | Whole library | | | |
| 14 | SQuAD 2.0 (unanswerable) | Whole library | | | Expect `INSUFFICIENT_EVIDENCE` |
| 15 | Funding amount (unanswerable) | Whole library | | | Expect `INSUFFICIENT_EVIDENCE` |
| 16 | Metadata gap probe | Both papers | | | Check `*_source` fields, not just values |

## Adding more papers

To extend this evaluation beyond the two bundled sample papers, upload additional public papers (with
their own source/license recorded in `docs/sample_papers/SOURCES.md` if you keep them in this repository),
then add rows here following the same pattern: a few single-paper questions per new paper, at least one
cross-paper question connecting it to existing papers, and one deliberately unanswerable question.
