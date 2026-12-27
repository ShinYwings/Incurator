# v0.87.2 Master Implementation Plan
## 1. Objective
Recover missed display passages and named-paper mechanisms. Reduce deep
retrieval time and verify source delivery and response quality in the app.
## 2. Explicit Non-Goals
No index migration, new settings, persistent caches, model changes, ranking
weight changes, per-question rules or changes to the frozen evaluation.
## 3. Strict Quality Conditions & Release Gates
Require exact source and complete display in twelve slots, unchanged native
hits, verified body text in the prompt, negative controls, paired disabled
comparisons, restored preferences, local gates, review and green remote CI.
## 4. Locked Design Decisions (Arena Consensus)
Normalize compound particles and add a narrow bilingual fallback using
distinct body concepts and bounded title support. Verify current complete
groups. For a single resolved PDF with strong topic support use its indexed
primary prose in the original reservation. Preserve graph context and reuse
existing ranked lists. Keep hybrid lookup on uncertainty or complex intent.
## 5. Scope Exclusions & Stop Conditions
Do not reindex, expose private artifacts, lower policy checks or alter
calibrated code. Reject a faster path if it drops required evidence.
## 6. Evidence Ledger
See recall_arena for proposals and adversarial review. Keep fixed inputs,
source checks, measurements and answer reviews private and local.
## 7. Execution Phases (Follow TDD and CI at each phase)
1. Specify the lexical and PDF paths. Reproduce misses in failing fixtures.
2. Implement and test independently, integrate, verify retrieval and controls.
3. Validate the release candidate in desktop, restore settings, review and
   run local and remote gates before merge and cleanup.
