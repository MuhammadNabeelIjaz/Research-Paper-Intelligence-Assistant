# Known Limitations

This list is evidence-based: every item below is tied to a specific place in the code or to a gap
found in evaluation round 1. Items that could not be verified are marked explicitly.

## Accuracy (measured in [evaluation round 1](evaluation/README.md))

- No answer was fully correct (0 of 13, library-wide or scoped) in extractive mode. Retrieval precision@5
  was 0.25.
- The extractive answer quotes only the first three passages, and snippets are cut at 400 characters, which
  can drop the value asked for.
- Text on some two-column pages is interleaved (confirmed on BERT and RAG Survey page 1).
- Ordinary question verbs and inconsistent stemming cause some answerable questions to be refused.

Causes and proposed fixes are in the [Accuracy Improvement roadmap](RPIA_IMPROVEMENT_ROADMAP.md).

## Retrieval

- **Approximate search beyond 10,000 candidates.** `search/vector_store.py::EXACT_SEARCH_LIMIT` re-ranks
  candidate sets up to 10,000 chunks exactly; larger candidate pools fall back to ChromaDB's HNSW
  approximate search, which is not guaranteed to surface the single best-matching chunk. For a personal
  research library this ceiling is high, but it is not unlimited.
- **The lexical "shared word" filter only activates for the keyless hash embedding provider.** It exists
  to compensate for that provider's lack of real semantic understanding and is not a general hybrid
  (dense + keyword) retrieval layer available with the local or Gemini embedding providers.

## Metadata extraction

- **Title/author/year extraction is heuristic**, based on pattern matching over a paper's front matter
  (`documents/metadata.py`). Its own docstring states it was *"calibrated on the 10 Stage 3 papers only (2
  real, 8 synthetic)"* and that *"their generality is an open item"* — this is the implementation's own
  documented caveat, not an assumption added by this review. Papers with unusual front-matter layouts may
  have incomplete or incorrect extracted metadata; every extracted field records its provenance
  (embedded vs. inferred) so this can be audited per paper.
- No OCR is implemented, matching the brief's "Out of Scope" list. Scanned, image-only PDFs will not
  yield extractable text and will likely fail processing or produce an empty document.

## LLM and embedding providers

- **Free-tier availability and limits are external and can change.** Gemini, Groq, OpenRouter, and Hugging
  Face each set their own rate limits and model availability independent of this project; the
  `.env.example` default (`LLM_PROVIDER=extractive`) sidesteps this by not depending on any external API
  until one is explicitly configured.
- **The extractive fallback mode does not generate free-form natural language.** When no real LLM is
  configured, answers/summaries/comparisons are assembled directly from retrieved passage text rather than
  paraphrased or synthesized, which is a deliberate grounding guarantee but a different user experience
  than a fully generative answer.

- **Default Gemini models are retired.** The code defaults to `gemini-2.0-flash` (shut down by Google on
  1 June 2026) and `text-embedding-004` (shut down on 14 January 2026). Set `LLM_MODEL` and `EMBEDDING_MODEL`
  to current models. No Gemini call was tested.
- The Hugging Face endpoint hard-coded in `rag/llm.py` was not tested and may no longer be current.

## Concurrency and scale

- PyMuPDF extraction is serialized behind a single process-wide lock (`upload_lock` in `api/app.py`)
  because PyMuPDF is not thread-safe; concurrent uploads from multiple users will queue rather than run in
  parallel. This matches the brief's statement that a single-process application is sufficient and that
  distributed infrastructure is not required.
- There is no multi-user account system; `API_TOKEN`/`UI_PASSWORD` gate the whole deployment, not
  individual users (see [`docs/SECURITY.md`](SECURITY.md)).

## Not verified or not available

- Windows, Python 3.11, live LLM providers, Gemini embeddings and a manual browser session were not tested.
- The 16 questions in [`EVALUATION.md`](EVALUATION.md) have not been run.
- No screen-recorded demo is included.

## Explicitly out of scope (by design, per the brief)

LLM fine-tuning, autonomous research agents, web-wide literature crawling, reference-manager integrations,
OCR for complex scanned papers, multi-user authentication, cloud deployment, and production-scale
infrastructure. Their absence is intentional and matches the brief, not an oversight.
