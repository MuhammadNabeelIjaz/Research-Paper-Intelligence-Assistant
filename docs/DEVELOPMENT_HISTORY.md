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
- The commit dates shown for those 42 commits in the current HEAD (14–22 December 2026, +05:00) are
  **planned values applied by a later history rewrite**. They are not the dates on which any work was
  done. Do not read them as development dates.
- The original development sequence of the project is **not present** in this repository. The earlier
  dated ranges that this file used to list were not verified and have been withdrawn.

## What the trailer means

Each commit created during the reconstruction carries the trailer `Reconstructed: yes`. Of the 42 later
commits, 40 carry it. The two merge commits without it are `a9c38f7` (merge: LLM providers and cited question answering), `4e472f9` (merge: structured summaries and multi-paper comparison). Those merges are part of the
reconstruction too; they were left without the trailer when the history was built, and the history was
not rewritten to add it.

## Branches

Feature and fix branch names are **not preserved** in this repository. The 14 merge commits record the
`--no-ff` topology, but the branch refs that existed during reconstruction are not in the repository.

## Milestones

The milestone labels C1 to C28 are planning labels. Commit subjects do not contain them. The table gives
the commit each milestone has in the current HEAD, and the commit it had in the reconstruction state S0
before the history was rewritten. S0 commits remain reachable through the reflog and the packed `v0.1.0`
tag object; see `PROVENANCE.md`.

| Milestone | Commit in current HEAD | Commit in reconstruction state S0 | Subject |
|---|---|---|---|
| C1 | `67149de` | `c598147` | chore: establish project foundation |
| C2 | `b5da5e9` | `c947309` | feat: add PDF upload and document management |
| C3 | `84e580f` | `47a0503` | feat: improve PDF text extraction and cleanup |
| C4 | `b507a6a` | `721ece1` | feat: add section-aware chunking and storage |
| C5 | `c3c5dc5` | `3f1a62d` | feat: add embedding providers and vector store |
| C6 | `99d4cf2` | `e3ae219` | feat: add semantic search across papers |
| C7 | `0211afc` | `ed66a20` | feat: add LLM providers with extractive fallback |
| C8 | `3aa9996` | `88346dc` | feat: answer questions with page citations |
| C9 | `931fa0a` | `c33a39e` | feat: add structured paper summaries |
| C10 | `9ecd698` | `2f7397a` | feat: add multi-paper comparison |
| C11 | `d4a3295` | `2e129ae` | feat: expose services through FastAPI |
| C12 | `f299d88` | `65dc1dd` | feat: add Streamlit interface |
| C13 | `031a363` | `02e9aa4` | fix: track schema version, ingestion warnings and index state |
| C14 | `2a29cb1` | `5594c51` | fix: improve title, author and year extraction |
| C15 | `1e8b368` | `d26a9c5` | fix: detect duplicate and near-duplicate papers |
| C16 | `381c2a1` | `7377187` | fix: tighten evidence selection and disagreement reporting |
| C17 | `3d5b0ee` | `6cff5f3` | fix: preserve vectors on failed reindex and recover lost ones |
| C18 | `c4d45c1` | `58aa3f3` | fix: sanitize displayed text and protect requests |
| C19 | `7a7f98b` | `cb466ec` | feat: add optional API and UI authentication |
| C20 | `c6c334a` | `39bce18` | fix: handle columns, unreadable text and exact re-ranking |
| C21 | `4df6c7a` | `a359cce` | fix: harden upload, health and error handling |
| C22 | `2735e5e` | `f4f8369` | feat: add optional LLM claim verification |
| C23 | `88a5e1e` | `02e5df4` | fix: quarantine rejected files and limit hostile PDFs |
| C24 | `7992ad8` | `ec031ba` | fix: improve refusals, summaries and comparisons |
| C25 | `623e90e` | `705e554` | fix: keep deletion and stored paths consistent and portable |
| C26 | `c1d834a` | `9352534` | docs: add user, architecture and testing documentation |
| C27 | `558d7d3` | `dc0f058` | docs: record dataset sources and reconstruction history |
| C28 | `deb9264` | `b99bbf4` | docs: add Git workflow and commit conventions |

## Tags

The annotated tag `v0.1.0` currently points to `deb9264` (the commit that is the current HEAD at the time
of this correction). The tag was re-pointed twice during the rewrite described in `PROVENANCE.md`. Its
annotation text was written during the reconstruction and describes a test run; the test results recorded
on 23 December 2026 during this correction are in `TESTING.md` and `PROVENANCE.md`.

## Corrections to earlier statements

This file previously said that each later commit "carries the real time it was created" and that "no date
was backdated". Both statements were **wrong** for the current HEAD. The commit dates were changed by a
rewrite on 23 December 2026 at about 03:44 and 03:54 UTC, and the planned dates they carry are listed in
`PROVENANCE.md`. The earlier statement about amended commits also no longer holds for the current HEAD:
the two commits that were amended during reconstruction (`88346dc` and `2e129ae` in S0) show equal author
and committer dates in HEAD, because the rewrite set both to the same planned value.
