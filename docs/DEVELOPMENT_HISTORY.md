# Development history

## How this history was made

This Git history was **reconstructed** on 23 December 2026 (UTC), with AI assistance (Claude), from the
finished project. It is not a record of how the code was originally written.

- `80482da` is the one genuine earlier commit, the initial commit on GitHub (14 December 2026, +05:00).
- Each later commit carries the real time it was created. No date was backdated.
- Intermediate versions of files were derived from the finished files by leaving out later parts. They never
  existed in exactly that form. Some versions in C1 to C19 also contain a few lines adjusted so that the
  earlier stage runs. C20 to C25 add no line that is absent from the finished files.
- Commits made during the reconstruction carry the trailer `Reconstructed: yes`.
- The earlier local commits reported for this project were not available, so they are not included.

## Commits

| Milestone | Commit | Message |
|---|---|---|
| C1 | `c598147` | chore: establish project foundation |
| C2 | `c947309` | feat: add PDF upload and document management |
| C3 | `47a0503` | feat: improve PDF text extraction and cleanup |
| C4 | `721ece1` | feat: add section-aware chunking and storage |
| C5 | `3f1a62d` | feat: add embedding providers and vector store |
| C6 | `e3ae219` | feat: add semantic search across papers |
| C7 | `ed66a20` | feat: add LLM providers with extractive fallback |
| C8 | `88346dc` | feat: answer questions with page citations |
| C9 | `c33a39e` | feat: add structured paper summaries |
| C10 | `2f7397a` | feat: add multi-paper comparison |
| C11 | `2e129ae` | feat: expose services through FastAPI |
| C12 | `65dc1dd` | feat: add Streamlit interface |
| C13 | `02e9aa4` | fix: track schema version, ingestion warnings and index state |
| C14 | `5594c51` | fix: improve title, author and year extraction |
| C15 | `d26a9c5` | fix: detect duplicate and near-duplicate papers |
| C16 | `7377187` | fix: tighten evidence selection and disagreement reporting |
| C17 | `6cff5f3` | fix: preserve vectors on failed reindex and recover lost ones |
| C18 | `58aa3f3` | fix: sanitize displayed text and protect requests |
| C19 | `cb466ec` | feat: add optional API and UI authentication |
| C20 | `39bce18` | fix: handle columns, unreadable text and exact re-ranking |
| C21 | `a359cce` | fix: harden upload, health and error handling |
| C22 | `f4f8369` | feat: add optional LLM claim verification |
| C23 | `02e5df4` | fix: quarantine rejected files and limit hostile PDFs |
| C24 | `ec031ba` | fix: improve refusals, summaries and comparisons |
| C25 | `705e554` | fix: keep deletion and stored paths consistent and portable |
| C26 | `9352534` | docs: add user, architecture and testing documentation |
| C27 | this file’s own commit | docs: record dataset sources and reconstruction history |

Feature and fix branches were merged with `--no-ff`; the merge commits record the branch boundaries.

## Evidence of original development dates

These are claims from the project's own history document, which ends partway through. They were not
independently verified, and no start or end times are established.

| Date (2026) | Claim | Status |
|---|---|---|
| 14 December | Initial foundation and first phases | Also supported by commit `80482da` |
| 15 to 17 December | Only inside a “14–18” range | Not established |
| 18 December | Later phases; quality assurance starts | Reported |
| 19 December | Only inside “18–20” and “18–21” ranges | Not established |
| 20 to 22 December | Quality assurance stages, fixes, documentation | Reported |

## Where commits differ from a clean stage boundary

Some later refinements could not be separated without writing new code, so they arrived earlier.

- C2 and C3 include the Unicode filename rule, column reading order and header and footer detection.
- C8 includes the grounding module and excerpt positioning; C9 and C10 include field selection rules,
  conflict signals and quote validation.
- C11 and C12 include the threaded upload lock, bounded upload reads, the long upload timeout, the UI error
  wrapper and the always-enabled Search and Ask buttons.
- C13 includes the whole version 2 schema and the sanitized indexing error message.
- C21 includes the tab-wrapping style whose test arrives at C23; C23 includes page-footer removal.

## Known irregularities

- The Session 3 merge commits `6f14bbb` and `600d0b3` lack the `Reconstructed: yes` trailer. They are part of
  the reconstruction. They were left unchanged instead of rewriting merged history.
- `88346dc` (C8) and `2e129ae` (C11) were amended before merging, so their committer time is a little later
  than their author time.

## Testing during reconstruction

The project tests present at each milestone were run before it was committed. From C5 onward one test,
the local MiniLM embedding test, failed in the reconstruction environment because the model download was
blocked; it was the only failure. C11 has no project test of its own, because the API tests also need the
UI added in C12.

## Known gaps in the documentation

The finished project's `README.md` and `docs/PROJECT_BRIEF_MAPPING.md` link to `docs/sample_papers/` and to
the internship brief PDF. The sample papers are under `docs/RPIA_REAL_RESEARCH_PAPERS/sample_papers/`, and
PDF files other than the test fixture are not tracked in Git. The text was kept as in the finished project.
