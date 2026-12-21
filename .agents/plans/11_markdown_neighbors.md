# v0.82.13 Master Implementation Plan

Date: 2026-12-21
Status: APPROVED after three independent proposals, cross-review and revision.

## 1. Objective
Recover the surrounding passage in the observed two-note question when
the referenced heading moved by one line. See USER_REPORT.md in a3692efd
and markdown_neighbors_arena/00_problem.md.

## 2. Explicit Non-Goals
No replacement of the user's chip, edit coordinates, buffer, history or
current selection. No other files, global index or change to the input cap.

## 3. Strict Quality Conditions & Release Gates
Require the correct named background to contain its neighboring body,
one primary, no text from the wrong location, intact source metadata,
green focused and full checks, independent review and green remote CI.

## 4. Locked Design Decisions
Check the original line first. Use only a unique verbatim nonblank match
beginning on an adjacent line in the included buffer, on a reading turn.
Overlaps count. Limit this extra search to the smaller of the passage allowance
and 2048 UTF-16 units given measured repeated-text costs. A distant surviving
bibliography mention cannot justify recovering a missing original section.

## 5. Scope Exclusions & Stop Conditions
Keep unrelated queue entries separate. Stop deployment on changed plugin
artifacts or busy composer. Do not delete, migrate or reindex vault data.

## 6. Evidence Ledger
- cc2effc9, schema 14. Local pre-send measurement found 51128 characters,
  with the quoted text present and neighboring body absent.
- Existing untracked output.md and lifetime worktree remain separate.
- Back up deployed v0.82.12 and verify the exact hashes before replacement.

## 7. Execution Phases
- P0. Record local evidence and compare repeated-literal costs in the Arena.
- P1. Document reading-only placement in the spec and EN then KR guides.
- P2. Red tests for two-note assembly, adjacency, duplicates and edit safety.
- P3. Update the selection offset calculation and rerun targeted tests.
- P4. Run local suites, build, review, verify release and remote checks.
- P5. Testbed status, synthetic requests and a local unsent prompt check.

## Verification
Four red failures turned green. All 88 focused and 1480 plugin tests
passed. TypeScript, build, 11 request scenarios, testbed, Ruff and mypy
passed. PR #214 review skill failed expired OAuth. Under the recorded
waiver the three independent reviewers covered rule compliance, regressions,
history, previous PR and comment consistency. Their independent positional
oracles checked 144342, 14452 and 40224 inputs, respectively, without a
mismatch. No introduced finding at or above 80 confidence.
