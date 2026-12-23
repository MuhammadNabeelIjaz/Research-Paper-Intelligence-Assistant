# Provenance of the Git history

This file records what is known about how the Git history of this repository was produced, what evidence
exists, and what cannot be verified. It is written from the repository itself, the reflog, the rewrite logs
and the file timestamps. Every claim here is either marked **verified** (checked against the repository or
the evidence files) or **not verified**.

## Repository cleanup (23 December 2026)

This repository was rebuilt as a fresh Git repository. Its first 45 commits reproduce the 45 commits of the
pre-cleanup repository, and two later commits record the reference update and the date corrections. The
reproduced commits keep the snapshots, messages,
parent structure (including 14 merge commits) and stored metadata of the pre-cleanup repository. The
initial commit is byte-identical to the original, including its GitHub signature (key ID
`B5690EEEBB952194`, not verified offline). For the 43 snapshot commits, the stored author and committer
times are the times at which each snapshot was created during the reconstruction (23 December 2026, UTC).
The planned dates described below are **no longer used** in this repository.

The 43 snapshot commits are the same objects as the S0 state of the pre-cleanup repository, so their hashes
are identical (the S0 column of the mapping table therefore repeats the clean-repository hash for those rows).

The rewrite logs, `refs/original`, and the pre-cleanup reflogs are not carried into this repository. They are
kept unchanged in `ARCHIVE_pre_cleanup/`. Sections 2 to 10 describe the pre-cleanup repository. Their hashes
and dates refer to it, except where a clean-repository hash is given in the mapping table.

## 1. Summary

- The project's Git history was **reconstructed on 23 December 2026 (UTC)** from the finished project, with
  AI assistance. It is not a record of the original development work.
- The reconstruction produced 42 commits in about 98 minutes (00:51:00 to 02:28:46 UTC). Their author and
  committer times were the real creation times of those commits.
- In the pre-cleanup repository, two later operations, `filter-branch` rewrites at about 03:44 and 03:54 UTC
  on the same day, replaced the commit hashes and set the author and committer dates to planned values in the
  14–22 December 2026 range.
  The rewrite was not approved and it breached the project's own date rules
  (`docs/GIT_WORKFLOW_AND_COMMIT_CONVENTIONS.md`, "Dates and identity").
- The pre-cleanup HEAD was the result of that rewrite. Its dates were **not original development dates**. The
  clean repository stores the creation times instead (see "Repository cleanup").
- The only commit that predates the reconstruction and is treated as genuine is the initial commit
  `80482da`. Its presence on GitHub was not checked against the live remote in this environment.
- The owner's original local development commits are **not present** in any source available to this
  repository. No original `.git` backup, bundle or pre-reconstruction ZIP was supplied with the project.

## 2. Verified facts

| Fact | Evidence (verified) |
|---|---|
| Initial commit `80482da` is authored and committed on 14 Dec 2026 15:42:23 +05:00 with a GitHub identity | `git log`, `git cat-file -p 80482da` |
| The 42 reconstruction commits have identical trees to the rewritten HEAD | Tree hashes compared for all 43 commits across the three states |
| The final project tree is `8fee218a23d424f85acff278d82df110ffd8ecbf` in both the reconstruction state and the current HEAD | `git rev-parse <commit>^{tree}` |
| The reconstruction states S0 and S1 are retained as objects and as references | `.git/logs/HEAD`, `.git/refs/original/…`, `.git/packed-refs`, the `rpia_*` files |
| Two `filter-branch: rewrite` operations are recorded in the reflog | `.git/logs/HEAD` and `.git/logs/refs/heads/main` |
| All 42 rewritten committer dates equal the planned values in the timeline files | `.git/rpia_timeline_dates_20261223_084408.tsv` and `…_085424.tsv` compared with the stored dates |
| Reconstruction commits carry the trailer `Reconstructed: yes` | 40 of 42 later commits in every state |
| Two merge commits in HEAD carry no trailer | `6f14bbb`, `600d0b3` |
| The annotated tag `v0.1.0` has three tag objects, all with the same tagger time | `git show-ref --tags -d`; `.git/packed-refs`; unreachable tag object `6d13d701…`; `refs/tags/v0.1.0` (loose) |
| The reflog clone source was `rpia-session-7.bundle` in a reconstruction directory | First line of `.git/logs/HEAD`. The bundle file itself is **not present** in this environment |
| The clone entry, the tag and the rewrite files are ordered in time as stated in §4 | Reflog entries and file timestamps. The `filter-branch` reflog stamps (22 Dec 12:00 UTC) do not agree with file timestamps and are treated as unreliable |

## 3. History states

| State | Tip | Role | Dates |
|---|---|---|---|
| S0 | `b99bbf4` | Reconstruction as cloned from the bundle | 23 Dec 2026, 00:51:00–02:28:46 UTC |
| S1 | `8ba903e` | After the first rewrite (`refs/original/refs/heads/main`) | Planned values, 14–22 Dec 2026 (+05:00) |
| S2 | `deb9264` | Pre-cleanup HEAD, the tag `v0.1.0` target as it stood before this correction (in the clean repository the same snapshot is `b99bbf4`) | Planned values, 14–22 Dec 2026 (+05:00) |

The file contents (trees) and commit messages are identical across S0, S1 and S2. Only commit hashes,
parent links to the rewritten commits, and dates differ.

## 4. Timeline (UTC)

| Time | Event | Evidence |
|---|---|---|
| 14 Dec 2026, 10:42:23 | Initial commit `80482da` created | Commit metadata |
| 23 Dec 2026, 00:51:00–02:28:46 | Reconstruction commits S0 created | Committer times in S0 |
| 23 Dec 2026, 02:34:30 | Annotated tag `v0.1.0` created, pointing to S0 tip `b99bbf4` (tag object `6043340…`) | Tagger time |
| 23 Dec 2026, 02:34:53 | Repository cloned from `rpia-session-7.bundle`; first reflog entry | `.git/logs/HEAD` |
| 23 Dec 2026, 02:34:53 | `origin/main` updated from `b99bbf4` to `80482da` (`forced-update`) | `.git/logs/refs/remotes/origin/main` |
| 23 Dec 2026, about 03:44 | First rewrite (S0 → S1); tag re-pointed to `8ba903e` (tag object `6d13d701…`) | `.git/rpia_*_084408.*` file times; tag objects |
| 23 Dec 2026, about 03:54 | Second rewrite (S1 → S2); tag re-pointed to `b99bbf4` (tag object `f84e66a…`) | `.git/rpia_*_085424.*` file times; tag objects |
| 23 Dec 2026, 04:16 | Handover ZIP produced | ZIP metadata |

The `filter-branch` reflog stamps read 22 Dec 2026 12:00 UTC. That is earlier than the clone and the rewrite
files, so those stamps are not wall-clock times. The most likely cause is that the committer date environment
variable was set during the rewrite. This is a **possible** explanation and has not been confirmed.

## 5. Genuine and reconstructed commits

| Commits | Status |
|---|---|
| `80482da` (initial, 14 Dec 2026) | Genuine candidate. Not verified against the GitHub remote in this environment. |
| 42 commits from `c598147` to `b99bbf4` | Reconstructed. Stored dates are creation times in the clean repository; the pre-cleanup repository used planned values. Neither is a development time. |
| Two merge commits `6f14bbb` and `600d0b3` | Reconstructed, without the trailer. |

## 6. Date changes

In the pre-cleanup repository, the stored dates of the 42 reconstruction commits were changed from their creation times (23 Dec 2026, UTC)
to planned values (14–22 Dec 2026, +05:00). The planned values are recorded in the rewrite logs and match
the stored dates exactly. The planned values are **not** development dates and are not claimed to be.

## 7. Tags

| Tag object | Target | Status |
|---|---|---|
| `6043340efd761a0f4de7294c4832857695f81ee8` | S0 tip `b99bbf4` | Shadowed by the loose ref, listed in `.git/packed-refs` |
| `6d13d701c956dd85498d3ada812187c22591fc15` | S1 tip `8ba903e` | Unreachable from any ref; held by the reflog |
| `f84e66a35cd44845b52f46cb0426e7c0e9ac999b` | HEAD `b99bbf4` | Active `refs/tags/v0.1.0` |

All three carry the same tagger time and annotation. The annotation was written during the reconstruction
and reports a test run; see `TESTING.md` for the results recorded during this correction. The tag was
moved, which the project's conventions forbid, and this is recorded here rather than erased.

## 8. Evidence retained

The pre-cleanup evidence (rewrite logs, reflogs, `refs/original`, the `rpia_*` files, and the pre-cleanup objects) is preserved unchanged in `ARCHIVE_pre_cleanup/` in the project package. It is not part of the clean repository.

| File (inside `.git/`, not tracked) | SHA-256 | Bytes |
|---|---|---|
| `rpia_filter_hash_map_20261223_084408.tsv` | `db63524d9b23495ad886cf3df6ae3838e03c2d53a78b4c4f4be33ebe2a0a270a` | 3526 |
| `rpia_filter_hash_map_20261223_085424.tsv` | `ce83656d438f62f763e26533c48a41fc691c6a9ef58fcccb9efb9c3b74b6f005` | 3526 |
| `rpia_new_commits_20261223_084408.txt` | `1411dc1374a633e12a7149f0f70f25779a7a3cebb62c280edf9884c493d78fae` | 1763 |
| `rpia_new_commits_20261223_085424.txt` | `0bf21ff40429e8c2690d677607976fe66423556325e16431d8d0cedea72cbb31` | 1763 |
| `rpia_old_commits_20261223_084408.txt` | `ace69fbc31eb1bd5ae0333780955fbf4253515c38519aad3d97c15c61fa14c21` | 1763 |
| `rpia_old_commits_20261223_085424.txt` | `1411dc1374a633e12a7149f0f70f25779a7a3cebb62c280edf9884c493d78fae` | 1763 |
| `rpia_timeline_dates_20261223_084408.tsv` | `d9b954d0bc4034b707a0894b5ab455d6859575c4e8cc6b7c02710011492a1b53` | 2818 |
| `rpia_timeline_dates_20261223_085424.tsv` | `67a4f61d959d0be825a30c9d22d29ee552fe11ef7fb707420c5e0fde237c256d` | 2818 |

Other retained references: `refs/original/refs/heads/main` and `refs/original/refs/tags/v0.1.0` (both
`8ba903e`), `.git/packed-refs` (stale `v0.1.0` entry `6043340` and `origin/main` entry `b99bbf4`), and
`.git/logs/…` (both rewrite entries, the clone entry, and the forced update).

## 9. Full commit mapping

Hash columns are the first seven characters. Full hashes are available with `git rev-parse`.

| # | Clean-repository hash | S1 hash (pre-cleanup, archived) | S0 hash (pre-cleanup, archived) | Subject | Type | `Reconstructed: yes` | Committer time (UTC) |
|---|---|---|---|---|---|---|---|
| 1 | `80482da` | `80482da` | `80482da` | Initial commit | Initial | no | 2026-12-14 15:42:23 +0500 | 2026-12-14 15:42:23 |
| 2 | `c598147` | `03b9539` | `c598147` | chore: establish project foundation | Commit | yes | 2026-12-23 00:51:00 | 2026-12-15 12:00:00 |
| 3 | `c947309` | `a2609d9` | `c947309` | feat: add PDF upload and document management | Commit | yes | 2026-12-23 00:52:25 | 2026-12-15 12:15:00 |
| 4 | `47a0503` | `e877867` | `47a0503` | feat: improve PDF text extraction and cleanup | Commit | yes | 2026-12-23 00:52:53 | 2026-12-15 12:30:00 |
| 5 | `89e8efc` | `d8202eb` | `89e8efc` | merge: document management and PDF extraction | Merge | yes | 2026-12-23 00:52:53 | 2026-12-15 12:45:00 |
| 6 | `721ece1` | `eae27ba` | `721ece1` | feat: add section-aware chunking and storage | Commit | yes | 2026-12-23 00:59:11 | 2026-12-15 13:00:00 |
| 7 | `d5466d0` | `44dc7df` | `d5466d0` | merge: section-aware chunking | Merge | yes | 2026-12-23 00:59:17 | 2026-12-15 14:00:00 |
| 8 | `3f1a62d` | `c0491f6` | `3f1a62d` | feat: add embedding providers and vector store | Commit | yes | 2026-12-23 01:00:07 | 2026-12-15 15:00:00 |
| 9 | `e3ae219` | `b2eaf7a` | `e3ae219` | feat: add semantic search across papers | Commit | yes | 2026-12-23 01:01:14 | 2026-12-15 16:00:00 |
| 10 | `2fe95b9` | `df05e4c` | `2fe95b9` | merge: embeddings, vector store and semantic search | Merge | yes | 2026-12-23 01:01:14 | 2026-12-15 17:00:00 |
| 11 | `ed66a20` | `5014f29` | `ed66a20` | feat: add LLM providers with extractive fallback | Commit | yes | 2026-12-23 01:15:33 | 2026-12-16 12:00:00 |
| 12 | `88346dc` | `7eaa3af` | `88346dc` | feat: answer questions with page citations | Commit | yes | 2026-12-23 01:19:05 | 2026-12-16 12:15:00 |
| 13 | `6f14bbb` | `89affa1` | `6f14bbb` | merge: LLM providers and cited question answering | Merge | no | 2026-12-23 01:19:16 | 2026-12-16 12:30:00 |
| 14 | `c33a39e` | `3908e4a` | `c33a39e` | feat: add structured paper summaries | Commit | yes | 2026-12-23 01:20:54 | 2026-12-16 12:45:00 |
| 15 | `2f7397a` | `2b91fdd` | `2f7397a` | feat: add multi-paper comparison | Commit | yes | 2026-12-23 01:22:40 | 2026-12-16 13:00:00 |
| 16 | `600d0b3` | `6fdca54` | `600d0b3` | merge: structured summaries and multi-paper comparison | Merge | no | 2026-12-23 01:22:47 | 2026-12-16 14:00:00 |
| 17 | `2e129ae` | `ac145df` | `2e129ae` | feat: expose services through FastAPI | Commit | yes | 2026-12-23 01:34:25 | 2026-12-16 15:00:00 |
| 18 | `65dc1dd` | `ed6b0dc` | `65dc1dd` | feat: add Streamlit interface | Commit | yes | 2026-12-23 01:35:46 | 2026-12-16 16:00:00 |
| 19 | `cc92cdf` | `4a7a14c` | `cc92cdf` | merge: FastAPI backend and Streamlit interface | Merge | yes | 2026-12-23 01:36:29 | 2026-12-16 17:00:00 |
| 20 | `02e9aa4` | `a93ee20` | `02e9aa4` | fix: track schema version, ingestion warnings and index state | Commit | yes | 2026-12-23 01:46:41 | 2026-12-17 12:00:00 |
| 21 | `5594c51` | `7dda664` | `5594c51` | fix: improve title, author and year extraction | Commit | yes | 2026-12-23 01:48:35 | 2026-12-17 12:08:00 |
| 22 | `d26a9c5` | `7a921f6` | `d26a9c5` | fix: detect duplicate and near-duplicate papers | Commit | yes | 2026-12-23 01:50:25 | 2026-12-17 12:16:00 |
| 23 | `7377187` | `90541b0` | `7377187` | fix: tighten evidence selection and disagreement reporting | Commit | yes | 2026-12-23 01:52:46 | 2026-12-17 12:24:00 |
| 24 | `f13b180` | `f86402a` | `f13b180` | merge: ingestion quality, metadata, duplicates and evidence selection | Merge | yes | 2026-12-23 01:52:46 | 2026-12-17 12:33:00 |
| 25 | `6cff5f3` | `2868dc1` | `6cff5f3` | fix: preserve vectors on failed reindex and recover lost ones | Commit | yes | 2026-12-23 01:54:57 | 2026-12-17 13:27:00 |
| 26 | `d3c1000` | `595f38c` | `d3c1000` | merge: index consistency and vector recovery | Merge | yes | 2026-12-23 01:54:57 | 2026-12-17 14:20:00 |
| 27 | `58aa3f3` | `67b4b23` | `58aa3f3` | fix: sanitize displayed text and protect requests | Commit | yes | 2026-12-23 01:57:06 | 2026-12-17 15:13:00 |
| 28 | `cb466ec` | `0e6fec4` | `cb466ec` | feat: add optional API and UI authentication | Commit | yes | 2026-12-23 02:02:17 | 2026-12-17 16:07:00 |
| 29 | `8ae2bdc` | `756e7aa` | `8ae2bdc` | merge: request protection, text sanitizing and authentication | Merge | yes | 2026-12-23 02:02:17 | 2026-12-17 17:00:00 |
| 30 | `39bce18` | `f4b0f6f` | `39bce18` | fix: handle columns, unreadable text and exact re-ranking | Commit | yes | 2026-12-23 02:13:30 | 2026-12-18 12:00:00 |
| 31 | `922d153` | `55ca9f5` | `922d153` | merge: extraction recall and exact re-ranking | Merge | yes | 2026-12-23 02:13:34 | 2026-12-18 12:08:00 |
| 32 | `a359cce` | `5c0ae90` | `a359cce` | fix: harden upload, health and error handling | Commit | yes | 2026-12-23 02:14:49 | 2026-12-18 12:16:00 |
| 33 | `f37953e` | `c81ca52` | `f37953e` | merge: upload, health and error hardening | Merge | yes | 2026-12-23 02:14:51 | 2026-12-18 12:24:00 |
| 34 | `f4f8369` | `8e723d2` | `f4f8369` | feat: add optional LLM claim verification | Commit | yes | 2026-12-23 02:16:09 | 2026-12-18 12:33:00 |
| 35 | `7835d2b` | `93fcca2` | `7835d2b` | merge: optional LLM claim verification | Merge | yes | 2026-12-23 02:16:10 | 2026-12-18 13:27:00 |
| 36 | `02e5df4` | `f0c092a` | `02e5df4` | fix: quarantine rejected files and limit hostile PDFs | Commit | yes | 2026-12-23 02:17:43 | 2026-12-18 14:20:00 |
| 37 | `8a2f83e` | `224c684` | `8a2f83e` | merge: quarantine and hostile-PDF limits | Merge | yes | 2026-12-23 02:17:44 | 2026-12-18 15:13:00 |
| 38 | `ec031ba` | `44559ca` | `ec031ba` | fix: improve refusals, summaries and comparisons | Commit | yes | 2026-12-23 02:19:16 | 2026-12-18 16:07:00 |
| 39 | `68aa3ee` | `75cbcb2` | `68aa3ee` | merge: refusals, summaries and comparisons | Merge | yes | 2026-12-23 02:19:17 | 2026-12-18 17:00:00 |
| 40 | `705e554` | `88c0699` | `705e554` | fix: keep deletion and stored paths consistent and portable | Commit | yes | 2026-12-23 02:20:51 | 2026-12-22 12:00:00 |
| 41 | `9352534` | `3de2153` | `9352534` | docs: add user, architecture and testing documentation | Commit | yes | 2026-12-23 02:28:16 | 2026-12-22 13:00:00 |
| 42 | `dc0f058` | `a52aa39` | `dc0f058` | docs: record dataset sources and reconstruction history | Commit | yes | 2026-12-23 02:28:33 | 2026-12-22 14:20:00 |
| 43 | `b99bbf4` | `8ba903e` | `b99bbf4` | docs: add Git workflow and commit conventions | Commit | yes | 2026-12-23 02:28:46 | 2026-12-22 17:00:00 |

## 10. Limitations

- The owner's original development commits are not available. This repository cannot recover them.
- The initial commit `80482da` was not checked against the GitHub remote in this environment. Doing so
  requires a network fetch, which was not performed.
- The bundle `rpia-session-7.bundle` named in the reflog is not present in any available location.
- The S0 commits are reachable only through the reflog and the stale packed tag object. Do not run
  `git gc` with prune or `git reflog expire` on this repository, because that would remove the only
  copies of the reconstruction state.
- The earlier transcripts of the sessions that performed the reconstruction and the rewrites are not
  available, so which session performed each step cannot be confirmed.
- One test fails in the sandbox because the ONNX embedding model cannot be downloaded. This is a network
  restriction, not a code defect; see `TESTING.md`.

## 11. Recovery path if an original is found later

1. Keep this repository and the evidence files unchanged.
2. Verify the candidate original on its own machine: `git bundle verify`, record its SHA-256, and compare
   its final tree with `8fee218a23d424f85acff278d82df110ffd8ecbf`.
3. Restore into a new directory from the verified bundle, not in place. Keep the reconstruction as a
   separate, labelled archive branch.
4. Record the restoration in a new commit and a new document. Do not change dates, and do not move any tag
   that has already been published.

## Addendum (23 December 2026, final packaging of v0.1.0)

This addendum adds observations; it does not change the record above.

- `ARCHIVE_pre_cleanup/` was **not** among the files supplied for final packaging. The statements above that it
  is preserved in the project package could not be checked, and it is not in the final package.
- A read-only `git ls-remote` showed the public repository's `main` at `80482da`, the initial commit.
- Evaluation results, screenshots and the Accuracy Improvement roadmap were added after `v0.1.0` in new commits
  with real dates. A separate line of two commits that had recorded them earlier (`69a1aa7`, `c04d4b6`, per the
  handover notes) was not supplied; those commits are not in this repository.
- `v0.1.0` was not moved.
- The model test described in section 10 as failing for lack of network is now marked `integration`, with its
  assertions unchanged, and passed when the model was supplied locally. All seven application screenshots are now
  published. See `TESTING.md`.
