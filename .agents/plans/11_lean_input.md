# v0.82.11 Master Implementation Plan

2026-12-16 · Approved by standing workflow, see lean_input_arena.

## 1. Objective

Reduce repeated inputs in existing sidebar and popup operations. Preserve
editing, source attribution, previous revisions and all session turns.

## 2. Explicit Non-Goals

No API, setting, migration, model, global MCP, vault or retention changes.

## 3. Strict Quality Conditions & Release Gates

Test zero provider calls for exact tab lists, single coverage of identical
evidence, unrelated-link exclusion, fallback for ambiguous citations and
newest follow-up survival. Compare synthetic CLI input. Require plugin and
backend tests, type checks, build, smoke, review and CI.

## 4. Locked Design Decisions (Arena Consensus)

Use request-local projections only. Send different revisions independently.
Use the included ready tab set. Keep judgment, mixed requests and explicit
attachments on the provider path. Reuse only entire repeated long plain
replies and preserve the full session. Bound speculative popup links, target
only confident numbered references and retain real document-bound reads.

## 5. Scope Exclusions & Stop Conditions

No Keychain access. Stop before destructive or migration work or a capability
trade. No change to lifetime work or direct-read follow-up.

## 6. Evidence Ledger

See 11_roadmap_evidence.md. v0.82.10 Gemini estimated 15,890 tokens for two
open drafts, 12,135 for three PDF pages, 46,543 with a repeated pin. Schema
14 unchanged. Leave the untracked user file alone. Roll back via merge revert
and restore the previous three plugin distribution files from a local backup.

## 7. Execution Phases (Follow TDD and CI at each phase)

1. Freeze baseline code and compare synthetic captures.
2. Update specifications and paired guides. No database work.
3. Reproduce with failing tests, then implement independent UI paths.
4. Verify exact wire payloads, fallback behavior and CLI measurement limits.
5. Run local gates, testbed status and review. Release as a compatibility
   patch with no new public operation or stored contract. Verify deployment.

### Usage correction from [audit feedback](../USER_REPORT.md)

Apply the same gates to the in-memory CLI usage reducer. Prefer per-field
terminal counts, preserving explicit zero. Recover absent fields from observed
steps with a stable identity, never deduplicate by equal numbers alone. Retain
cache and thinking subcounts separately. No historical rewrite, authentication
or charge estimate. Test real-shape fragmented replay, malformed and missing
values, partial results, independent steps, stream and completion.

### PR #212 review amendment · pin identity in local inventories

[Feedback](../USER_REPORT.md) concerns the same release and gates. Preserve
plain inventory routing for whole-file pins even if named Selection or Crop.
Only ready, open tabs can match an enabled whole pin. Keep original ordering
and path/page identity. A disabled whole pin still suppresses the automatic
tab. Leave primary attachments and the model's tab filtering unchanged.
No stored change. Reproduce both cases, same-basename siblings, a real PDF
crop and a deferred leaf before modifying the gate. Reuse the release checks.
