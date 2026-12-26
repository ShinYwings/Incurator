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

## P4 review revision for PR #220

The inbox review items below extend P4 before release. Independent graph
and retrieval reviewers agreed that purging rows only at the end of a rebuild
leaves stale FTS results visible through lengthy inference and interruptions.
Compare the ranked report or synthesis with its current projection in one
snapshot. Retain only validated graph diagnostics and persist once after
filtering. Reuse the layer check at projection and status boundaries.
For duplicate keys, prefer a matching live report and retire only live
siblings whose dependency conflicts with the deterministic build. Keep
matching duplicates and historical data. Advance the sync revision on
synthesis finalization only. Reproduce failures before implementing. Run
focused tests, both full suites and provider-free testbed validation.
### PR #220 review, Plan 17 P4
- “current_synthesis_nodes returns [] but global fallback returns BOTH old report and SYN text via _search_hits.” Check the lookup between graph changes and index refresh, including empty skeletons, interrupted inference, persisted fused identities and hydrate=False.
- “After edit and rebuild two live reports: one empty with current dep, one obsolete dep with 'oldprose'. _report_items returns only the stale replica!” Include a matching first row and a conflicting peer.
- “In-memory two-peer test pushed an initial 2020 QTR, finalized via _update_context_trace_after_synthesis with ['PTR-A'], then _lw_upsert returned 'skipped' and peer retained [].” Preserve ordinary feedback creation time and advance synthesis finalization.

### P4 verification addendum

### PR #220 P4 residual cases
- A fresh fetch with an expected ID from a stale action immediately conflicted. Derive the same ID on both paths without storing raw paths.
- A build without SQLite JSON1 raised during lexical-only materialization. Keep the shared readiness test portable and exercise such a connection directly.
Store a digest of the invariant request scope in internal trace diagnostics.
Use its combination with the current source epoch for fetch and conflict.
An old pack lacking the digest can only request a refetch on epoch drift.
No raw workspace, question or source path goes into this additional diagnostic.
No schema or public payload shape changes. Test round-trip rebase. For SQLite
without JSON1 use one deterministic connection-local provenance predicate.

### PR #220 review, Plan 17 P4 replica revival
- “If ALL same-key replicas are retired, rebuild prefers matching hash but upsert prefers lowest id. In-memory fixture retired REP-z with correct hash, retired REP-a with stale hash and 'OLD FACT'. Rebuild revived REP-a with CURRENT hash and 'OLD FACT', leaving correct REP-z retired.” Include a future peer revision.

Graph and retrieval reviewers independently reproduced the failure. Prefer
the exact dependency even among retired siblings because it preserves valid
grounding. A stable id resolves ties. Use one selector for validation and
upsert. Preserve live row priority and advance a revived report's revision
past both observed peer clocks. Reproduce before coding, test both the exact
match and a changed dependency, then repeat all backend gates.
