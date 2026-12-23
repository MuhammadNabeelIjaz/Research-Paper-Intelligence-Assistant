# Development history

This file states what the Git history of this repository is, and what it is not. The full record of how
it was produced, with the evidence and the limitations, is in [`PROVENANCE.md`](PROVENANCE.md).

## Summary

- The repository contains **one commit that is genuine and verifiable** as a commit made before the
  reconstruction: the initial commit `80482da` (14 December 2026, 15:42:23 +05:00), which carries a GitHub
  identity. It is the only commit the project treats as genuine. Its presence on GitHub was not checked
  against the live remote in this environment; the local remote-tracking reference records it.
- The other **42 commits were created during a reconstruction on 23 December 2026 (UTC)**, between
  00:51 and 02:28 UTC. They were built from the finished project, not from a record of the original work.
- The stored dates of those 42 commits are the times at which each was created during the reconstruction
  (23 December 2026, UTC). They are not the dates on which the original development work was done. An
  intermediate history carried planned dates (14–22 December 2026) that were applied by an unapproved
  rewrite; those dates are no longer used. See `PROVENANCE.md`.
- The original development sequence of the project is **not present** in this repository. The earlier
  dated ranges that this file used to list were not verified and have been withdrawn.

## What the trailer means

Each commit created during the reconstruction carries the trailer `Reconstructed: yes`. Of the 42 later
commits, 40 carry it. The two merge commits without it are `6f14bbb` (merge: LLM providers and cited question answering), `600d0b3` (merge: structured summaries and multi-paper comparison). Those merges are part of the
reconstruction too; they were left without the trailer when the history was built, and the history was
not rewritten to add it.

## Branches

Feature and fix branch names are **not preserved** in this repository. The 14 merge commits record the
`--no-ff` topology, but the branch refs that existed during reconstruction are not in the repository.

## Milestones

The milestone labels C1 to C28 are planning labels. Commit subjects do not contain them. The table gives
the commit each milestone has in the clean repository, and the commit it had in the pre-cleanup repository
(archived in `ARCHIVE_pre_cleanup/`, which is not part of this repository). The pre-cleanup hashes no longer exist in this repository.

| Milestone | Commit in clean repository | Commit in pre-cleanup repository (archived) | Subject |
|---|---|---|---|
| C1 | `c598147` | `c598147` | chore: establish project foundation |
| C2 | `c947309` | `c947309` | feat: add PDF upload and document management |
| C3 | `47a0503` | `47a0503` | feat: improve PDF text extraction and cleanup |
| C4 | `721ece1` | `721ece1` | feat: add section-aware chunking and storage |
| C5 | `3f1a62d` | `3f1a62d` | feat: add embedding providers and vector store |
| C6 | `e3ae219` | `e3ae219` | feat: add semantic search across papers |
| C7 | `ed66a20` | `ed66a20` | feat: add LLM providers with extractive fallback |
| C8 | `88346dc` | `88346dc` | feat: answer questions with page citations |
| C9 | `c33a39e` | `c33a39e` | feat: add structured paper summaries |
| C10 | `2f7397a` | `2f7397a` | feat: add multi-paper comparison |
| C11 | `2e129ae` | `2e129ae` | feat: expose services through FastAPI |
| C12 | `65dc1dd` | `65dc1dd` | feat: add Streamlit interface |
| C13 | `02e9aa4` | `02e9aa4` | fix: track schema version, ingestion warnings and index state |
| C14 | `5594c51` | `5594c51` | fix: improve title, author and year extraction |
| C15 | `d26a9c5` | `d26a9c5` | fix: detect duplicate and near-duplicate papers |
| C16 | `7377187` | `7377187` | fix: tighten evidence selection and disagreement reporting |
| C17 | `6cff5f3` | `6cff5f3` | fix: preserve vectors on failed reindex and recover lost ones |
| C18 | `58aa3f3` | `58aa3f3` | fix: sanitize displayed text and protect requests |
| C19 | `cb466ec` | `cb466ec` | feat: add optional API and UI authentication |
| C20 | `39bce18` | `39bce18` | fix: handle columns, unreadable text and exact re-ranking |
| C21 | `a359cce` | `a359cce` | fix: harden upload, health and error handling |
| C22 | `f4f8369` | `f4f8369` | feat: add optional LLM claim verification |
| C23 | `02e5df4` | `02e5df4` | fix: quarantine rejected files and limit hostile PDFs |
| C24 | `ec031ba` | `ec031ba` | fix: improve refusals, summaries and comparisons |
| C25 | `705e554` | `705e554` | fix: keep deletion and stored paths consistent and portable |
| C26 | `9352534` | `9352534` | docs: add user, architecture and testing documentation |
| C27 | `dc0f058` | `dc0f058` | docs: record dataset sources and reconstruction history |
| C28 | `b99bbf4` | `b99bbf4` | docs: add Git workflow and commit conventions |

## Tags

The annotated tag `v0.1.0` points to `b99bbf4`, the 43rd snapshot commit. The commits after it are
documentation commits. Its tag object is byte-identical to the original tag object `6043340` that the
pre-cleanup repository held in `packed-refs`. In the pre-cleanup repository the tag had been re-pointed
twice during the rewrite described in `PROVENANCE.md`. Its annotation text was written during the reconstruction and describes a test run; the test results recorded
on 23 December 2026 during this correction are in `TESTING.md` and `PROVENANCE.md`.

## Corrections to earlier statements

Earlier versions of this file said that each later commit "carries the real time it was created" and that "no
date was backdated". Those statements were wrong for the intermediate history that existed before the
repository cleanup. In that history, a rewrite on 23 December 2026 (about 03:44 and 03:54 UTC) set the commit
dates to planned values, and it set the two amended commits (`88346dc` and `2e129ae` in the reconstruction
state) to equal author and committer times. The clean repository restores the creation times recorded in the
reconstruction state. Its two amended commits keep their recorded author and committer times, which differ.
