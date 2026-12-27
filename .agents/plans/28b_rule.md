# Plan 28b — retain the main definition in an appendix-first result
## 1. Objective
Solve the multi-heading omission in USER_REPORT.md at 42c2934d.
## 2. Explicit Non-Goals
No hardcoded titles, citations, constants or new paragraph scan.
## 3. Strict Quality Conditions & Release Gates
Retain both leading hits, including the condition. Reject ties, units,
reference labels, irrelevant evaluations and conflicting thresholds.
Recheck named, native and fallback ranking on unchanged fixtures.
## 4. Locked Design Decisions (Arena Consensus)
The retrieval reviewer showed that a third local hit adds no query terms.
The isolation reviewer identified unrelated measurements and similar digits
as counterexamples. Limit replacement to a redundant third paragraph behind
a verified conditional excerpt. Require one distinct explicitly requested
multiword heading, topical support in the body and a shared decimal. A
secondary threshold alone is insufficient. Never rewrite source prose.
## 5. Scope Exclusions & Stop Conditions
Preserve access policy, title ambiguity handling and evidence budgets.
Abstain on ambiguity or when the third hit brings its own condition.
## 6. Evidence Ledger
Synthetic translation of a previously fixed query gives only the appendix
when both headings are in the input. Keep private examples out of Git.
## 7. Execution Phases (Follow TDD and CI at each phase)
Document, show failing multi-topic test, patch, rerun and review.

### Review amendment
USER_REPORT.md at 1c976b7b extends the original negative control. A peer
showed an accuracy measurement in the very same sentence can still match.
The author agreed that using an operative threshold predicate directly
governing the decimal plus a shared technical subject is stronger than a
sentence bag. Verify both ordinary accuracy reports and reports using
threshold verbs, as well as an alternate positive. Same release gates and
scope. Preserve the independent title, unit and ambiguity checks.

An independent cross-review also found that a group citation plus another
standalone citation can appear to have a single source. Reject additional
bracketed references on the repeated-predicate shortcut, including ranges.
Keep existing non-citation paths unchanged. Test the exact synthetic case
captured in USER_REPORT.md and rerun the frozen replay.
