# v0.83.0 Master Implementation Plan

Date: 2026-12-21
Status: APPROVED following the three independent proposals and cross-reviews in full_context_arena.

## 1. Objective
Answer explicit whole Markdown questions over an entire included snapshot.
Support continued discussion when replay alone would overflow by reading
all prior text across bounded requests. Honor the H2 reversal of a recent-only
window. The saved transcript always remains the source for subsequent turns.

## 2. Explicit Non-Goals
No destructive history window, stored summary, schema or index changes,
model substitution, general tool-loop rewrite, bulk edits from summaries,
or expansion of the active selection to every open note without scope.
Keep popup history ephemeral. Leave the incomplete lifetime WIP intact.

## 3. Strict Quality Conditions & Release Gates
Require tests covering direct replay, giant single turns, first/middle/last
facts, combined documents and dialogue, recent corrections, raw inputs,
duplicate basenames, exclusion, Stop, activation, partial outputs and budget
checks on actual provider requests. Verify with the testbed and isolated
synthetic model calls. Stop a failing analysis before claiming completion.

## 4. Locked Design Decisions (Arena Consensus)
- Domain A, Markdown. Recognize explicit read scope in the current request.
  Capture included editor text, uniquely identified files or fresh pins
  before clipping. Popup uses the selection owner. Keep edit coordinates
  separate. Prefer a single complete call when possible.
- Domain B, conversation. Preserve the normal provider representation of
  fitting turns. Keep the current question, recent exchanges and image parts
  where possible. On overflow read the earlier conversation in order with
  role labels and immutable documents with ranges. Split large spans with
  Unicode-safe forward progress. Reduce only while needed. Require measurable
  shrinkage. Never silently discard a reply, old instruction or summary.
- Domain C, provider. Charge UTF-8 bytes and reserve output room, including
  a transport limit for Claude. Sequential reads use the existing provider
  and ephemeral tool policy. Own cancellation through all stages. Reject
  reported truncation, tool activity, empty, failed or cancelled reads.
  Display progress and leave intermediate material out of saved sessions.
  Recheck automatic and manual continuation. No extra model for short Q&A.
- Supporting references include Google Cloud's map/reduce walkthrough
  https://cloud.google.com/blog/products/ai-machine-learning/long-document-summarization-with-workflows-and-gemini-models
  and Anthropic's compaction discussion
  https://www.anthropic.com/research/effective-context-engineering-for-ai-agents

## 5. Scope Exclusions & Stop Conditions
- **Exclusions**: No destructive data operations, migration, new permissions,
  vault-wide discovery or reindex. No universal claim of exact model recall.
- **Stop Conditions**: If fixed instructions, question, or indivisible inputs
  are too large, surface the limit. Stop on nonprogress or lost ownership.

## 6. Evidence Ledger
- **Current Repository & Schema Reality**: master 692b3afc, v0.82.14, schema
  14. H2 rejected dropping older turns. Current provider window 272000.
  Previous Send serialized 596779 bytes for dialogue and 600633 combined.
  The 452010-byte ResNet fixture missed the middle and tail.
- **Current Dirty Worktree**: preserve output.md and separate worktree
  Incurator-lifetime-dev at 52783718. Its planned minor has never shipped.
- **Rollback Requirements**: back up v0.82.14 before installing. No user
  data mutation. Validate active bundle, draft and configuration.

## 7. Execution Phases (Follow TDD and CI at each phase)
- P0. Measure raw provider inputs on the active ResNet testbed and verify H2.
- P1. English then Korean guides, static specs, no storage changes.
- P2. Reproduce each failure with tests. Leave schema 14 intact.
- P3. Implement exact source selection, bounded reading and provider ownership.
- P4. Sidebar and popup integration, cancellation, continuation, review and CI.
- P5. Testbed Send smoke, synthetic provider checks, release and installed probe.

## PR #216 scope review
The independent reviewers reproduced the three input ownership failures
listed in full_context_arena/04_review.md. Capture tabs, included file refs
and Knowledge before the first wait. Use a live per-reply continuation
base for incomplete whole reads and refuse an unavailable original after
reload. Distinguish an explicit scope exclusion, a how-to question and
a plural request before reading. Bind a named path on both boundaries.
Reproduce each case first and rerun the full gates.

The remaining PR #216 counterexample in 04_review.md crosses the retention
boundary for identical answers. On overflow use the original assistant
content where a repeat pointer would refer to a different reply. Keep
original turn labels on retained and condensed messages when a historical
attachment points to another turn. Exact fitting replay remains unchanged.

Capture provider and model values before launch verification. Check
them before authentication, on every provider round, after credential
resolution and before fallback. Test mutable settings across the guard for
both streaming and nonstreaming launches. A turn cannot change its recipient.

## Review addendum at 769b1043
See 04_review.md. Independent scope and budget reviewers reproduced negative
and quoted requests widening to an excluded document. Do not infer a positive
source from an exclusion. Stop mixed file scopes before the ordinary excerpt
path too. Keep positive quoted paths, isolate intent outside quotes and test
negated necessity. Recipient review reproduced Ollama A to B between reads.
The independent critique confirms that checks within one launch are insufficient.
Share a by-value recipient assertion with the reader, transport, both entry
points and live whole continuation, including host changes only for Ollama.
Test with no live server. Keep abort ownership separate. No new settings.

## Verification and review
Both examples use the real sidebar assembly and CLI serialization. With
a marker provider, the 452010-byte note or oversized chat individually
took four calls. Together they took seven, including final synthesis.
All six markers reached synthesis and all original dialogue remained.
Each serialized text input measured at most 203925 bytes against 204000.
All eleven prior long-Markdown probes passed. No live user note, draft or
history was sent to a provider.

The initial four synthetic Codex reading calls succeeded. Synthesis was
rate-limited and succeeded on a separate retry using the selected Obsidian
profile. A fresh end-to-end test on that profile (gpt-6-astra, read only)
processed two input groups plus the answer. The answer included AMBER-431,
TEAL-825, INDIGO-512 and the user's revised 9.25 in place of 7.5.
Only the Obsidian model setting was changed, with explicit approval.

The official /code-review:code-review 216 invocation failed due to expired
Claude OAuth. The prior recorded waiver applied. Three independent reviewers
covered the five lenses, recorded counterexamples in 04_review.md and
retested the fixes. No successful Claude review is claimed. Backend tests
2063 passed, six skipped, four expected failures. The ten spec sync tests,
Ruff, mypy (134 files), testbed status, TypeScript and production build
passed. Changes leave the stored transcript, schema 14 and index intact.
Plugin tests passed on both local runners (1688 passed, three skipped).
