# Final accuracy report (25 December 2026)

**The project is not 100% accurate, and these figures are not real-paper accuracy.**

## Read this first
- The ten research papers are not in the delivered ZIP and could not be downloaded in the audit environment. Real-paper accuracy was **not re-measured**, and no output was checked against an original research paper.
- The figures below come from a **synthetic corpus**: ten invented papers, 30 short pages, clean text layer, ground truth fixed by construction. It is easier than real PDFs (no tables, figures, equations or long sections).
- The same AI wrote the corpus, the questions and the scorer. Nothing is blind or human-verified.
- "MiniLM stand-in" is a **quantized** third-party build of all-MiniLM-L6-v2 (npm `@ryanstark24/sfgraph-models` 1.10.0, model SHA-256 `afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1`). It was not checked against the official weights, and your PC will use Chroma's full-precision model, so results will differ.
- Only the extractive (no-LLM) mode was measured. Gemini, Groq, OpenRouter and Hugging Face were not called.

## Dataset and method
10 papers, 30 pages, 82 chunks. 60 answerable questions, 10 cross-paper questions, 30 unanswerable questions (20 about absent details or entities, 10 out of scope), 60 summary cells and 60 comparison cells (5 paper pairs). The corpus was committed before its first run. The runner starts the real API server and works over HTTP.

- A relevant chunk is a chunk of the gold paper containing the expected value.
- Citation precision: share of a reply's cited (paper, page) pairs that are the gold pair. Extractive replies quote several passages, which lowers precision.
- Token F1 compares the whole reply with one gold sentence. Replies are several passages long, so precision is low and Exact Match is 0.
- A summary or comparison cell is correct when it covers at least 60% of the gold sentence's words, or says "not found" for a fact the paper omits.
- Semantic correctness has no automatic measure here; see the manual review.
- Classification metrics do not apply: the application has no classifier.

**Baseline vs after fix:** two question-phrasing bugs ("how long", "what percentage") were found through this set and fixed. The "after" columns are therefore tuned on the test set. Use the baseline as the unbiased figure.

## PDF extraction
| Metric | Result |
|---|---|
| Documents / pages | 10 / 30 |
| Page count accuracy | 100.0% |
| Word precision (text accuracy) | 100.0% |
| Word recall (completeness) | 100.0% |
| Title / authors / year | 100.0% / 100.0% / 100.0% |

## Semantic search and scoped search (after fix; the fix does not touch search)
| Scope | Embeddings | K | Precision@K | Recall@K | Hit@K | NDCG@K | MRR (top 10) |
|---|---|---|---|---|---|---|---|
| Whole library | MiniLM stand-in | 1 | 0.633 | 0.617 | 0.633 | 0.633 | 0.771 |
| Whole library | MiniLM stand-in | 3 | 0.306 | 0.883 | 0.900 | 0.777 | 0.771 |
| Whole library | MiniLM stand-in | 5 | 0.203 | 0.975 | 0.983 | 0.816 | 0.771 |
| Whole library | MiniLM stand-in | 10 | 0.103 | 0.992 | 1.000 | 0.821 | 0.771 |
| Whole library | hash | 1 | 0.833 | 0.817 | 0.833 | 0.833 | 0.891 |
| Whole library | hash | 3 | 0.311 | 0.908 | 0.933 | 0.877 | 0.891 |
| Whole library | hash | 5 | 0.190 | 0.925 | 0.950 | 0.884 | 0.891 |
| Whole library | hash | 10 | 0.102 | 0.983 | 1.000 | 0.904 | 0.891 |
| Scoped to the paper | MiniLM stand-in | 1 | 0.667 | 0.650 | 0.667 | 0.667 | 0.801 |
| Scoped to the paper | MiniLM stand-in | 3 | 0.322 | 0.925 | 0.933 | 0.817 | 0.801 |
| Scoped to the paper | MiniLM stand-in | 5 | 0.207 | 0.992 | 1.000 | 0.845 | 0.801 |
| Scoped to the paper | MiniLM stand-in | 10 | 0.105 | 1.000 | 1.000 | 0.848 | 0.801 |
| Scoped to the paper | hash | 1 | 0.867 | 0.850 | 0.867 | 0.867 | 0.921 |
| Scoped to the paper | hash | 3 | 0.322 | 0.942 | 0.967 | 0.911 | 0.921 |
| Scoped to the paper | hash | 5 | 0.203 | 0.983 | 1.000 | 0.929 | 0.921 |
| Scoped to the paper | hash | 10 | 0.102 | 0.983 | 1.000 | 0.929 | 0.921 |

Precision@K falls with K because most questions have only one relevant chunk. On this corpus hash embeddings rank first hits better than the MiniLM stand-in; the questions share words with the text, which favours hashing. Do not switch defaults on this evidence.

![Retrieval](docs/evidence/final/retrieval.png)

## Cross-paper retrieval
| Embeddings | Recall@3 | Recall@5 | Hit@5 | Q&A answered | Q&A gold-paper recall |
|---|---|---|---|---|---|
| MiniLM stand-in | 0.850 | 1.000 | 1.000 | 50.0% | 50.0% |
| hash | 0.800 | 0.950 | 1.000 | 50.0% | 35.0% |

Search finds both papers, but Q&A refuses half of the comparison questions.

## RAG answers, citations and refusal
| Metric | MiniLM baseline | MiniLM after fix | hash baseline | hash after fix |
|---|---|---|---|---|
| Answerable questions answered | 76.7% | 80.0% | 75.0% | 78.3% |
| Answer contains expected value | 73.3% | 76.7% | 71.7% | 76.7% |
| Exact Match vs gold sentence | 0.0% | 0.0% | 0.0% | 0.0% |
| Token precision | 0.155 | 0.167 | 0.193 | 0.202 |
| Token recall | 0.747 | 0.780 | 0.730 | 0.772 |
| Token F1 | 0.253 | 0.270 | 0.293 | 0.308 |
| Citation precision | 39.1% | 40.3% | 43.6% | 43.8% |
| Citation recall | 75.0% | 78.3% | 71.7% | 76.7% |
| Citation excerpt verbatim | 100.0% | 99.4% | 100.0% | 99.3% |
| Refusal precision | 60.4% | 63.0% | 59.2% | 61.7% |
| Refusal recall (correct refusal rate) | 96.7% | 96.7% | 96.7% | 96.7% |
| Refusal F1 | 0.744 | 0.763 | 0.734 | 0.753 |

![Answers](docs/evidence/final/answers.png)

## Summaries and comparisons
| Metric | Summaries | Comparisons |
|---|---|---|
| Cells scored | 60 | 60 |
| Field accuracy | 70.0% | 75.0% |
| Completeness (reported facts filled) | 91.4% | 79.3% |
| Absent facts correctly marked | 100.0% of 2 | 100.0% of 2 |
| Sentences found in source (factual consistency) | 98.1% | 97.8% |
| Citation excerpts verbatim | 100.0% of 53 | 100.0% of 46 |

| Field | Summary | Comparison |
|---|---|---|
| problem | 0.0% | - |
| objective | 90.0% | 90.0% |
| method | 100.0% | 100.0% |
| dataset | 40.0% | 40.0% |
| results | 90.0% | 90.0% |
| limitations | 100.0% | 100.0% |
| metric | - | 30.0% |

![Fields](docs/evidence/final/fields.png)

## Performance (one Linux sandbox, small corpus)
| Operation | MiniLM stand-in mean / p95 ms | hash mean / p95 ms | calls |
|---|---|---|---|
| upload_and_index | 702.1 / 939.5 | 59.8 / 134.5 | 10 |
| search | 168.6 / 227.2 | 15.5 / 30.6 | 130 |
| qa | 260.3 / 276.7 | 40.8 / 64.1 | 100 |
| summary | 6.1 / 7.2 | 7.1 / 13.5 | 10 |
| compare | 12.3 / 15.5 | 10.7 / 13.2 | 5 |
| Server start (s) | 1.37 | 1.72 | 1 |
| Peak server memory (MB) | 323.1 | 162.0 | - |

Upload with indexing includes embedding. Times will differ on your PC.

## Manual review (by the AI auditor, not a human)
- 15 answerable questions sampled with a fixed seed from the after-fix run, checking which passage held the answer: 12 answered, all containing the expected value (10 in the first passage, 2 in the second); 3 refused although the paper states the answer.
- Summary failures were read. Research problem returns a generic introduction sentence in all 10 papers. This is partly my corpus (its introductions never restate the problem), but choosing it over the abstract is the extractor's behaviour.
- Dataset says "Not found in paper" for five papers that do describe their data. This is a false statement to the user.
- One orchard summary returns the title block as a key finding.
- One verbatim "failure" is an excerpt joining two real fragments with "...".

## Failures after the fix (MiniLM stand-in)
Answerable questions refused (12):
- How long did training GraniteNet take?
- For how many epochs was StrataFormer optimized?
- To which rock type might StrataFormer fail to transfer?
- How many sentences does the RidgeText collection hold?
- What loss function was used to train PulseGuard?
- How much memory does the deployed PulseGuard model occupy?
- After how many stagnant epochs does early stopping occur?
- How long does each patient model take to train?
- Which patient activity was not recorded in the glucose study?
- How many harvest seasons does the imagery span?
- What assumption about rainfall limits the analysis?
- What problem do fixed irrigation calendars cause?

Unanswerable questions answered (1):
- What is the yield error of CanopyCount for mango trees?

Full per-case outputs are in `docs/evaluation/results/final_synthetic/`.

## Earlier real-paper results (not reproduced)
The repository records, for round 6 on the ten original papers: retrieval Hit@5 22/22, expected keyword present 12/16, unanswerable refused 8/10. Those are the project's own earlier figures, measured before this audit's changes to the refusal gate. Re-run them with the commands in `FINAL_SETUP_GUIDE.md`.
