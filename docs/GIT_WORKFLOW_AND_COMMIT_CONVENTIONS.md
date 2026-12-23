# Git workflow and commit conventions

This document records the practice already used in this repository up to `v0.1.0`. Follow it for all later
work. Propose any deviation and get the owner's approval **before** making it.

## Commit messages

    <type>: <what changes, imperative, lower case, no final full stop>

    <body: what the change does and why, wrapped at about 75 characters>

    <trailers, only when true>

- One type, no scope. Keep the subject under about 70 characters.
- Every non-merge commit has a body.

| Type | Use | In history |
|---|---|---|
| `feat` | a new capability | yes |
| `fix` | a correction or hardening of existing behaviour, with evidence of the defect | yes |
| `docs` | documentation only | yes, from C26 |
| `chore` | foundation and maintenance that changes no behaviour | yes |
| `merge` | subject of a `--no-ff` merge commit, naming the branch's outcome | yes |

No other type (`test`, `refactor`, `perf`, `ci` and so on) has been used. Adding one needs approval.
Tests are committed **with** the change they test, not separately.

The GitHub initial commit `80482da` predates these conventions and carries a GitHub identity; see
"Dates and identity".

## What makes a commit

A commit is one meaningful change that can be understood on its own and leaves the project working.

- Group related edits, their tests, settings and dependency declarations.
- Do not commit progress notes, temporary files, generated output, or trivial formatting on its own.
- Do not split work to raise the commit count, and do not mix unrelated changes.
- Stage named paths. Never use `git add -A` without reviewing every path.

## Branches and merging

- `main` is always testable.
- Code work goes on a short branch: `feature/<topic>` for new capabilities, `fix/<topic>` for corrections.
- Merge with `git merge --no-ff` and a `merge: <outcome>` subject, then delete the branch.
- The branch names used for the reconstructed history are not preserved in this repository; see
  `DEVELOPMENT_HISTORY.md`.
- Commit directly on `main` only for the foundation, documentation, and a single self-contained final change.
- Do not rewrite, rebase or force-push commits that are merged or shared.

## Milestones

C1 to C25 build the application, C26 and C27 add documentation, and C28 adds this document. The full mapping
is in `DEVELOPMENT_HISTORY.md`. Numbers are planning labels, not part of commit subjects.

## Dates and identity

- Author and committer: `muhammad_nabeel_ijaz` with the owner's configured identity. The exception is the
  initial commit `80482da`, which was created on GitHub and carries a GitHub identity.
- Dates are the real time of the operation. Never set `GIT_AUTHOR_DATE` or `GIT_COMMITTER_DATE` to another
  time, and never present reconstructed or later work as original development.
- The 42 reconstruction commits `c598147` to `b99bbf4` were created during a reconstruction on 23 December 2026
  (UTC). They are not original development work. An intermediate history with planned dates, set by an
  unapproved rewrite, is recorded in `PROVENANCE.md`; that rewrite is not a precedent.
- Amending is allowed only before a commit is merged or shared.
- If history ever has to be rewritten (for example to remove a secret): get approval, keep genuine author
  dates, use the actual rewrite time as committer date, and record old and new hashes.
- `Reconstructed: yes` marks commits made during the reconstruction that ended at `v0.1.0`. Two merge commits
  from that reconstruction (`6f14bbb`, `600d0b3`) lack it; they were not rewritten to add it.
  **Do not add it to later work.**
- State AI assistance honestly where it materially applies.

## Verification before committing

1. Run the tests for the changed area; run the full suite before merging into `main`.
2. Record real results. Name every failure; never report a test that was not run.
3. Check imports, declared dependencies and that the application starts.
4. Review the diff and scan it for secrets and private data.
5. After merging, check that `git status` is clean.

Line endings are stored as in the source files; clone with `-c core.autocrlf=false` when comparing bytes.

## Tags, releases and pushing

- Annotated tags `vMAJOR.MINOR.PATCH`, created only after verification, with the real creation date.
- Never move or reuse a tag. The `v0.1.0` tag was moved twice during the 23 December 2026 rewrite; see
  `PROVENANCE.md`. It is recorded as it stands and must not be moved again.
- Push nothing without the owner's explicit approval.

## Evaluation work and later improvements

Integrating evaluation results is a separate stage that needs explicit authorisation.

- Keep the original results unchanged so that before and after can be compared. Add new runs beside them.
- Say which commit was evaluated, with which configuration and who judged the answers.
- Do not change expected answers, and do not tune to the evaluation questions alone.
- Evidence and reports: a `docs:` commit, grouped by evaluation round, without secrets, logs holding
  personal data, or third-party material that may not be redistributed.
- Evaluation scripts that are part of the project: a `feature/` branch.
- Each defect found: confirm it first, then one `fix:` commit with a regression test on a `fix/` branch.
