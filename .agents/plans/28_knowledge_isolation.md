# Plan 28 — v0.87.4
## 1. Objective
Close three missing paper qualifications, prevent transcript access through
direct Codex reads, and reduce persistence and repeated source lookup time.
## 2. Explicit Non-Goals
No data migration, new setting, model downgrade, evidence truncation, prompt
schema change or reindex. Preserve intentional current-thread follow-ups.
## 3. Strict Quality Conditions & Release Gates
Test two rankings, ambiguous and unrelated evidence, atomic failure, queued
edits, file denial and ordinary access. Run local gates, testbed smoke, review
and remote CI. Compare identical Korean and project questions on the desktop
in separate chats with and without retrieval. Report failures and timing
variation. Restore the original model, settings, conversation and workspace.
## 4. Locked Design Decisions (Arena Consensus)
Use body and conditional context rather than title overrides. Keep guarded
creation and validated atomic merge. Isolate private history per invocation,
retain scoped source tools. Give concise citation guidance for verified
excerpts. See isolation_arena for proposals, critique and defense.
## 5. Scope Exclusions & Stop Conditions
No deletion or overwrite of user content. Halt deployment on missing access
controls, loss of evidence, corrupt saves or an active user request.
## 6. Evidence Ledger
Prior replay and frozen local fixtures cover two direct history hits, three
missed cases, variable slow saves and repeated metadata lookups. Keep all
raw measurements and personal notes outside version control.
## 7. Execution Phases (Follow TDD and CI at each phase)
1. Update paired docs and specs. Reproduce each failure with focused tests.
2. Patch retrieval, persistence, per-run access and guidance. Recheck corpus.
3. Build and test in Obsidian, review, validate checks, ship and verify
   restoration. Publish only sanitized engineering outcomes.
