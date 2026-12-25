# Final project audit (25 December 2026)

**Verdict: runs and passes its tests; submit only with the limitations below stated. It is not highly accurate.**

## Scope
Audit of a fresh copy of `RPIA_FINAL_CLEAN.zip` (SHA-256 `964b47a9c2cb4f769f1add30cdff9ec42d7e5bd0142dbfee0d5a02a79698dfab`). The original repository and GitHub were not touched. Code reviewed by reading: LLM and embedding providers, API, UI, search, refusal gate, comparison. Other modules (PDF processor, chunker, repositories, auth, quarantine) were covered by their tests, not line by line.

## Fixed
| Problem | Effect | Fix | File |
|---|---|---|---|
| Groq default `llama-3.1-8b-instant` shut down 16 Aug 2026 | `LLM_PROVIDER=groq` failed with defaults | `openai/gpt-oss-20b` | `rag/llm.py` |
| Hugging Face used the retired `api-inference.huggingface.co` endpoint; `LLM_BASE_URL` ignored | provider unusable | `router.huggingface.co/v1`, `openai/gpt-oss-20b` | `rag/llm.py` |
| OpenRouter default was a specific free Llama model that may no longer be served | risk of failure | `openrouter/free` (picks a free model at random, so answers vary) | `rag/llm.py` |
| Retry and metadata refresh parsed PDFs outside the lock, though PyMuPDF is not thread safe | possible crash during concurrent use | take the upload lock | `api/app.py` |
| A paper with a broken index had no recovery button | user had to call the API | "Re-index" button | `ui/app.py` |
| "How long" and "what percentage" were treated as topic words | false refusals | ignore that phrasing | `rag/evidence.py` |
| README said "NOT READY" while the readiness document said otherwise; test counts stale | contradictory submission | one status | `README.md`, `docs/SUBMISSION_READINESS.md` |

Provider defaults were checked against web documentation and mocked requests. **No real provider was called**, as no API key was available.

## Open problems, most important first
1. 12 of 60 answerable questions are still refused, because the gate requires question words to occur in the papers.
2. Some unrelated sentences are returned as summary or comparison values; "dataset" and "evaluation metrics" are often reported missing when the paper states them.
3. Q&A refused half of the cross-paper questions.
4. Extractive mode copies passages and does not write answers.
5. Two known layout cases (side-by-side tables) remain as expected-failure tests.

## Project brief (docs/PROJECT_03_RPIA.pdf)
| Deliverable | Status |
|---|---|
| Source in Git, README, dependency file, `.env.example` | Present |
| Upload, search, cited Q&A, summaries, comparison | Working, with the limits above |
| **Collection of public research PDFs** | **Missing from the ZIP.** Only `PAPER_CATALOG.csv` (sources; arXiv licences marked "Not Available") |
| 10 to 20 question test set with notes | Present; human verification of citations has never been done |
| Short final report | These documents and `docs/` |
| **Demo video or walkthrough** | **Not found** |

## Repository and security
- Pattern scan of the full history for common API key and private key formats: no matches. A pattern scan cannot prove there are no secrets.
- No dependency vulnerability scan was possible (no access to an advisory database).
- Dependencies use lower bounds only, so a future release can break installation; there is no lock file.
- Earlier evidence and evaluation files were kept: they support the project's history. Nothing tracked was deleted.
- The arriving working tree showed 152 modified files. All were Windows line endings (CRLF); `core.autocrlf=true` is now set.
- The brief PDF is in the folder but ignored by Git (`*.pdf`).
- `origin/main` is a remote-tracking reference, not an extra local branch.

## Recommendations
1. Add the ten PDFs (or a download script) and record a demo.
2. Have a person verify answers and citations for 20 real-paper questions.
3. Replace the word-matching refusal gate with an entailment or LLM check, and evaluate on questions not used to build it.
4. Test one real LLM provider before claiming LLM support.
