# Plan 29 — v0.87.5
## 1. Objective
Improve Discovery over direct reading by connecting current observations,
known attempts, specific paper mechanisms and testable alternatives.
Recover the seven unpaired hybrid claims. Speed up both deep modes.
## 2. Explicit Non-Goals
No new setting, schema, prompt format, evidence limit, index build, model
substitution, external lookup or change to stored experiments.
## 3. Strict Quality Conditions & Release Gates
Keep primary conditions and reject frozen distractors on both lexical
and native rankings. Compare exact passages, unsupported inferences,
novelty and matched controls separately. Run the locked Korean and
research desktop trials, off comparisons, local checks, smoke, review
and remote checks. Restore model and workspace.
## 4. Locked Design Decisions (Arena Consensus)
See discovery_arena. Protect originals before topical, distinct entity
leads. Ground local complements in admitted original text. Require an
independently meaningful earlier claim. Compare alternatives in the
answer pass, retaining abstention and targeted source checks. Preserve
parallel work, scope and existing fallback.
## 5. Scope Exclusions & Stop Conditions
No modifications to personal notes, previously recorded sessions, global
CLI preferences or retrieval databases outside ordinary sends. Do not
deploy over unsent edits or proceed with missing access controls.
## 6. Evidence Ledger
The previous paired run revealed many bare provenance labels, a
method section missed despite selecting the correct file, and a
repeated earlier explanation. Freeze the same prompts and retrieval
cases before coding. Keep all personal evidence private.
## 7. Execution Phases (Follow TDD and CI at each phase)
1. Paired docs, specs and failing tests for paired recall, topicality,
   coverage and guidance.
2. Implement root fixes, inspect rejected cases, replay frozen inputs
   and verify no regression in policies, original terms or locators.
3. Deploy, compare independent desktop sends and blind evaluations.
   Review and fix findings, complete all gates, merge and verify assets.

### Runtime evidence
Repeated frozen walks with twenty paths spent tens of milliseconds
on separate SQLite transactions for each set of reads and writes.
Keep one read snapshot per walk and one batch transaction per record
group. Reject partial writes and keep input, order and empty behavior.
