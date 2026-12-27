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

### Scoped replay follow-up from USER_REPORT.md (56287ad7)
An independently nominated display group disappeared when an active policy
removed its old path before move verification. Lexical review reproduced
this and verified that the native section lookup alone can restore the
group. Performance review proposed retaining blocked candidate positions
to restore rank but that crosses the global search boundary. Prefer the
existing verified move resolver only at the independent Search nomination
and retain the admitted primary prefix. Neither generic filters nor graph
authorization change. Test both paths, identity, hash and locator.

### PR #229 review follow-up from USER_REPORT.md (fbaa4332)
Three independent reviewers reproduced unintended matches from title
extensions, excluded papers, unknown comparison subjects, generic words,
heading-only evidence and partial lexical identifiers. Preserve the exact
synthetic controls in the inbox commit. Counterexamples include the
legitimate paper versus workspace comparison and irrelevant exclusions.
Use local title context for those controls and count whole lexical terms
or distinct prose words only. Keep a heading for ranking only. Normalize
stop words by the same rule as candidate terms. Protect strong existing
evidence in the fixed replay. Test negative cases first and repeat the
desktop controls for any affected positive decisions.
