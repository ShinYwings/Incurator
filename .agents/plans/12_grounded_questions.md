# v0.82.14 Master Implementation Plan

Date: 2026-12-21
Status: APPROVED following independent observations, adversarial checks and revisions.

## 1. Objective
Resolve the failures reproduced in USER_REPORT.md at 9b30af6d and
grounded_questions_arena/00_problem.md. A reading question stays within
the bounded path. An ambiguous continuation can reach the preceding source
passage. Selection drives relevant retrieval. A different viewer never
supplies the answer for a captured source. A search hit's matched passage
survives projection into evidence.

## 2. Explicit Non-Goals
No additional model calls, automatic summary, ontology, data repair, hidden
note access, implicit expansion of permissions, history deletion or edits.
Keep the prompt format, query API, trace identifiers, scoring, output widths,
schema and transports. Do not change provider access, historical timeout
recovery, retention work or redirect the separate lifetime worktree.

## 3. Strict Quality Conditions & Release Gates
Reproduce each case with synthetic data. Check two same-basename sources,
topic changes, hidden files, rollover of a pending read, active and explicit
focus, no Knowledge lookups when off, original questions and labels, full
IDs and source bodies. Check both sides of each gate. Require green local
and remote validation with independent review of the final behavior.

## 4. Locked Design Decisions
- Keep the current user wording for intent, visible conversation and answer.
  For tightly scoped referential follow-ups, use the preceding user topic
  only to find current text in the same source. A new topic or selection wins.
  Historical generated answers cannot become a retrieval query.
- Use the enabled current selection, bounded as in Quick Query, for automatic
  search. Refetch uses the same search and workspace. Never create a second
  index. Use the cached top workspace documents to render relevant passages.
- A popup owns the source of the selection and PDF reader. Bind viewer tools
  to captured identity. Never expand an old attachment using a new question
  or use a different viewer after a wait.
- Search projections use query-matched verbatim passages within existing
  limits. Preserve full documents, rankings, support flags and IDs.
- Treat conditional Korean questions as reading, preserve express edits.

## 5. Scope Exclusions & Stop Conditions
No migrations or reindexing, destructive vault operations or 1.0. Retain
the original selection on any ambiguous identity. Do not reload while busy.

## 6. Evidence Ledger
- Base 1a6656bc on master, schema 14. Previously active v0.82.13 verified.
- Local synthetic draft about a named heading. The short continuation lost
  the answer, conditional question sent 637642 bytes on the edit route.
  Two different selections produced identical searches, zero project hits.
  Old A.pdf references read a hidden B.pdf. A's popup switched to B's
  same-named section. A 2829-character search hit lost its tail in both
  the 280-character projection and 1200-character evidence.
- Separate lifetime worktree and untracked output.md stay untouched.
- Rollback via a revert and the verified prior plugin backup. No DB change.

## 7. Execution Phases
- P0. Archive independent synthetic checks and counterexamples.
- P1. Define search, source and selection behavior in specs and paired guides.
- P2. Test failing attention, selection, identity and query projection cases.
- P3. Fix each owner directly, keeping source filters and caller APIs intact.
- P4. Run both test suites, static checks, build and cross-review, then CI.
- P5. Smoke-test synthetic question chains, testbed status and the deployed
  plugin without sending any user draft. Record evidence before cleanup.

## Additional verification of displayed evidence
A successful fetchContext pack carries root identifiers. The synthetic
legacy trace attributed zero latency and L3 completeness without a measured
value. Keep the root IDs for rendering and require absence of unsupported
metrics on fetch and refetch. Preserve genuine legacy traces where provided.

## Validation adjustment from USER_REPORT.md
Full CI caught both D2 fingerprint assertions. The ranked engine and
lexical evaluator must stay byte-identical to 1a6656bc. Keep the change
at the public SearchHit boundary where both the literal user query and
the full ranked hit are available, including non-hydrated callers.
Share the projection with answer evidence. Validate both frozen-code
assertions unchanged, hydrate=False and the original answer regressions.
