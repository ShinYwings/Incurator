# v0.82.12 Master Implementation Plan

Date: 2026-12-21
Status: APPROVED — Arena debate concluded. Specs are authored, tests are spec-first.

## 1. Objective

Restore ordinary questions about large Markdown files in Obsidian Agent.
A two-document Korean reproduction must send the original question, the
unique distant answer, complete wrappers and history in a bounded request.

## 2. Explicit Non-Goals

No schema, model, provider tool, automatic Knowledge, stored history format,
bulk edit, indexing, remote upload or external resource access change.

## 3. Strict Quality Conditions & Release Gates

The 11 mocked Send cases must all retain the relevant evidence. Add regression
coverage for short exact content, select-all, long headings, hidden tabs,
pins, attachments and follow-ups. Measure CLI serialization and exercise a
synthetic live question when available. Run local and remote checks, independent
review and installed bundle checks. Never send the actual vault as a probe.

## 4. Locked Design Decisions (Arena Consensus)

See long_markdown_arena/A_selection.md and B_assembly.md. Retrieval and budget
reviewers demonstrated the loss of specific terms and independently additive
limits. Safety review identified early persistence and range replacement risk.
Use in-memory passage selection across the original note and a shared allowance
for Markdown on reading turns. Keep the complete dialogue, original line ranges,
edit SEARCH text and explicit link access. Use the existing model metadata.
Fix only the broken input path in a patch, with no new public surface.

## 5. Scope Exclusions & Stop Conditions

- **Exclusions**: provider-specific tokenizers, history compaction and exhaustive
  whole-file summaries. No retries of potentially effectful requests.
- **Stop Conditions**: no release on a missing question, new source exposure,
  altered user data, lost selection safety, or new failing test.

## 6. Evidence Ledger

- **Current Repository & Schema Reality**: schema 14, plugin v0.82.11. Details
  in 10_roadmap_evidence.md. No migration.
- **Current Dirty Worktree**: unrelated untracked output.md and separate
  lifetime worktree preserved.
- **Rollback Requirements**: revert hotfix from 6d3c7f16 and restore verified
  prior bundle if needed. No vault content, settings or DB changes.

## 7. Execution Phases (Follow TDD and CI at each phase)

- **P0 — Research & Measured Baseline**: original Send replay and ResNet
  testbed note, disabled Knowledge, remote input contains synthetic text only.
- **P1 — Contract Specification**: plugin spec and EN then KR guides. Verify
  spec sync and Ruff.
- **P2 — Regression tests**: demonstrate failures before application changes.
- **P3 — Core Logic**: question-aware windows, heading caps and safe allocation.
- **P4 — Integration**: wire sidebar and Quick Query. Run Vitest, tsc, build,
  pytest, Ruff and mypy. Preserve normal conversational replay.
- **P5 — Testbed Smoke**: compare the 11 cases and check provider input, testbed
  status and read-only reference handling. Review, release, verify, merge and
  install after green CI.

## PR #213 review addendum

The verbatim review from USER_REPORT.md is preserved in the Arena file
04_review.md. The first two proposals favored either exact owner grouping
or keeping a second body whenever a live view is partial. The cross-check
identified a whole-file drop that also needs a primary label. Group only
proven exact, same-source whole documents that fit in full. Otherwise give
the pin its own allocation. Current selections need priority before replayed
background attachments. Never synthesize a selection out of whitespace.

**P0** Reproduce the recorded TOC, exact duplicate, saturated history, Korean
question, whitespace and repeated suffix. **P1** Document that a named heading
outranks a link, and that edit verbs differ from change descriptions.
**P2** Red tests at selector and message boundaries, including Korean edit pairs.
**P3** Prefer ATX title hits on the original source, check an exact suffix
before a potentially quadratic scan, preselect complete duplicate owners and
reserve fresh focus. **P4** Re-run local checks and original reproducers,
then review the revision. **P5** Validate release bundle and remote checks.
All objective, safety and rollback conditions from the parent remain in force.
The selection gate also exercises a fitting edit range straddling the old head and a live selection under historical attachment pressure. Keep SEARCH literals and the oversized bulk tests.

Revision checks extend the same reproduction matrix to a final headed section,
a UTF-8 short pin, live context competing with historical versions, aggregate
outline pressure and an explicit line-range whose editor selection is now
empty. Match a current literal against its original line and path. A mismatch
cannot acquire a new line number. Resolve context before provider projection,
with no extra/editable focus or source access. Preserve the user draft on
activation. See 04_review.md for the additional reviewer inputs.
