# v0.85.6 Master Implementation Plan

2026-12-26. Approved by Arena. User request in knowledge_latency_arena/00_problem.md.

## 1. Objective
Reduce fresh Knowledge latency after the 27.66 s baseline. Recheck the
same twelve Korean questions with gpt-6-astra. Restore gpt-6.3-astra.

## 2. Explicit Non-Goals
No stored answer, translation or evidence cache, new endpoint, schema,
reindex, background model server, alternate model or reduced candidate count.

## 3. Strict Quality Conditions & Release Gates
Twelve expected source equations in the prompt and twelve correct primary
note links. Verify Korean answers and all actual anchors. Compare identical
model inputs on the same corpus. Check negative gates, failures, concurrency,
settings freshness and stale reads. Run the repository release pipeline.

## 4. Locked Design Decisions
Scope lighter Codex launch to query classification. Prepare bundled weights
in the one-shot CLI during slow remote classification without data access,
then reuse only for identical configuration and files. Overlap CPU query
embedding and fresh vector loading after admission. Verify intervening
changes. Preserve exact ranking, confidence labels and scope.

## 5. Scope Exclusions & Stop Conditions
Respect refusals. No unapproved provider switches, retention changes, live
schema operations, note edits, or loss of answer capability.

## 6. Evidence Ledger
Baseline f6929cdc. Keep untracked output.md and separate lifetime worktree.
Actual profile and release assets backed up outside Git. Testbed smoke in
the usual venv. Revert only test-specific overrides.

## 7. Execution Phases
Measure launch and native components. Document rules, add failing tests,
implement and measure parity. Review, run CI, deploy, verify the installed
Obsidian plugin with fresh terms and user-selected answer model, restore
the original model and record limitations.

## Review addendum — PR #224, inbox 8226c40a

1. Goal. A rejected scheduling attempt must leave the entire normal fetch path available.
2. Non-goals. No change to provider, SQL, capacity refusals, or concurrency limits.
3. Verification. Simulate a RuntimeError from thread creation in an eligible command.
   Require one classifier call and the ordinary factories only on admission.
4. Design. Three independent repros agree. The retrieval reviewer proposed a
   submit-only guard. The graph reviewer checked a real command veto against
   ordinary API behavior. The interface reviewer checked the parallel read
   guard as a counterexample to catching all worker errors. Reject a retry
   of the entire command as it could duplicate inference. Preserve the
   existing handling of failures inside the future.
5. Stop on provider replay or changed gate behavior.
6. Evidence. USER_REPORT.md at 8226c40a contains the exact reproducer.
7. Specify, test red for both dispositions, fix the single submission,
   run all checks and re-review the diff before release.

## Review addendum — PR #224, inbox d8218ca6

1. Keep custom repositories on ordinary paths and recover from early read contention.
2. No filename-based provenance inference, repeated encoding or DB repair.
3. Check both overridden repository names. Verify unavailable SQL during
   encoding, persistent read failures, invalidated snapshots, and encoder failure.
4. Arena. The graph reviewer demonstrated a custom download occupying the
   bundled cache path. The interface reviewer reproduced a shared-memory
   lock and proposed one normal read on a transient lock. Both independent
   critiques favor a single unavailable-result sentinel from the speculative
   worker on OperationalError or invalidation, leaving all synchronous
   errors visible. The retrieval reviewer checked pre-3.11 SQLite support.
   Distinguish empty results from absence. Only repeat SQL after a valid vector.
5. No third scan, suppression of the authoritative failure, or extra DB
   activity after a failed embedding.
6. Evidence. USER_REPORT.md at d8218ca6 preserves both edge cases.
7. Document, reproduce, implement, rerun guards, review and audit the D2
   fingerprint without evaluating the consumed holdout again.
