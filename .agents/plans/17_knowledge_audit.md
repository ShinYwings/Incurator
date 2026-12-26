# v0.85.2 Master Implementation Plan

Date: 2026-12-26
Status: APPROVED — Arena debate concluded. Specs precede regression tests.

## 1. Objective
Repair stale graph publication, false vector readiness, scoped fallback and
lost context actions. Reduce measured search overhead with stable evidence.

## 2. Explicit Non-Goals
No schema, API, provider, candidate count, policy or history-window change.
No reindex of the user vault, source writes, historic graph merges, D2 rerun
or automatic resumption of the paused graph job.

## 3. Strict Quality Conditions & Release Gates
Show red and green cases for each change. No stale publication after retirement
or dependency change. One durable entry per acknowledged action. No leaked
excluded IDs. Same candidate count and formatting. Check native score parity,
both test suites, lint, types, build, scenario and external reference behavior.

## 4. Locked Design Decisions (Arena Consensus)
- Retrieval and red team agree to forward source scope and raw questions
  through global fallback, omit empty reports and account for drops once.
  Use only required providers. Measure batch execution without shortening input.
- Schema and source reviewers require the current input and document dependency
  for ready vectors. Publish completed provider batches only against their input.
- Recheck the live L3 revision and rendered grounding. Invalidate superseded
  prose at rebuild. Confirm ready inputs under a short writer lease before
  replacing L4 in one commit. No provider work inside a write transaction.
- Serialize root context decisions across processes with SQLite. Update the
  action payload in place. Bind sidebar responses to pack, snapshot and item.
  Use omitted expansion handles and retain refused handles for retry.

## 5. Scope Exclusions & Stop Conditions
- **Exclusions**. Historical duplicate reports, chunk schema changes, fleet
  retention, persistent model servers and the unrelated lifetime worktree.
- **Stop Conditions**. Any user data migration, reduced retrieval capability,
  incompatible model-output contract or production data overwrite.

## 6. Evidence Ledger
See 17_roadmap_evidence.md and knowledge_audit_arena for the independent
proposals, counterexamples and revisions. Schema 14 and all wire shapes stay.
Existing relay and roadmap edits belong to the open milestone. Leave output.md
untracked. Revert code by commit. Keep private fixtures out of Git.

## 7. Execution Phases (Follow TDD and CI at each phase)
- **P0 — Research & Measured Baseline**. Profile local models and private copy.
- **P1 — Contract Specification**. English then Korean guides and relevant specs.
- **P2 — DB Schema**. No DDL. Test retirement, writer races and vector validity.
- **P3 — Core Logic**. Implement and check each domain with targeted pytest and Ruff.
- **P4 — Integration**. Client normalization, sidebar controls and Vitest.
- **P5 — Testbed Smoke**. ResNet scenario, reference mode, full local gates,
  independent review, patch release and remote CI. Recheck source fingerprints
  for the frozen lexical harness without consuming the holdout.
