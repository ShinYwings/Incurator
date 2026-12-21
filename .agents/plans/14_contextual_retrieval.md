# v0.84.0 Master Implementation Plan

Date: 2026-12-21
Status: APPROVED following three independent proposals, critiques and defenses.

## 1. Objective
Retrieve the original note, expression and its cited local explanation from
the LLM Wiki. Keep the distinction between a compiled claim and its source
in the input actually used for answers.

## 2. Explicit Non-Goals
No model training, new provider, reindex, PDF recovery, raw folder search,
new permission, automatic ingestion or DB migration. No algebra solver.

## 3. Strict Quality Conditions & Release Gates
Improve both first-hit and eight-hit source retrieval on the deterministic
private L1 probes. Stop on a regression, a known sign/order false promotion,
leaked scoped text, second model pass, wrong provenance, or an extra QTR.
Run real model synthesis on synthetic data only. Verify installed plugin and
preserve composer and Knowledge choice.

## 4. Locked Design Decisions (Arena Consensus)
See contextual_retrieval_arena/A_search.md and B_evidence.md. The user
clarified that .curator LLM Wiki, mathematical notation and notes are the
focus. Apply typed literal retrieval on top of the existing DB index. Use
the working query for semantic search and the original only for structural
references. Cap the new stage. Keep authoritative identifiers, KRS, source
status and native alternatives. Mark ambiguous references. On the local
route admit direct evidence before graph volume. Keep consumer labels and
omission reporting distinct. Add only optional pack metadata. A minor
release is appropriate for a new lookup capability.

## 5. Scope Exclusions & Stop Conditions
Preserve explicit route, family, classification and Knowledge gates.
Skip absent or uncertain definitions. Defer new index and data operations.
Do not access a holdout or change any frozen fingerprint.

## 6. Evidence Ledger
See 14_roadmap_evidence.md. Roll back to 5bda040e and installed v0.83.0
artifacts. The unrelated lifetime worktree and output.md stay untouched.

## 7. Execution Phases (Follow TDD and CI at each phase)
- P0. Private lexical measurement and real SQLite counterexamples.
- P1. Specs, English guides then Korean translations.
- P2. Red tests for scope, notation, final evidence and trace.
- P3. Implement scoped candidate lookup, context assembly and rendering.
- P4. Cross-review and compare identical private samples. Validate real
  ContextService, plugin, CLI/MCP, guardrails and no extra model calls.
- P5. Local QA and PR, review, CI, release and installed verification.

### P4 addendum for the review of PR #217
The USER_REPORT.md reproductions are archived verbatim in
contextual_retrieval_arena/04_review.md. Three independent counterexample
reviews challenge the first design. Accept the following refinements.

1. Check balanced tags including suffixes. Prefer later anchors across
   mixed types. Apply the same normalized heading predicate in SQLite
   before both limits. Avoid unbounded span-id lists and offset changes.
2. A healthy oversized graph copy must not bury the matched passage.
   Loss and stale markings win. Test prose annotations and code as
   false definitions. Render safe in-vault locators for synthesis.
3. Source policy must precede exposure even with persistence off. Preserve
   omission counts without excluded doc ids. Normalize patterns with
   paths. Persist one result in the requested workspace on fallback.
4. Refine the spec and guides, reproduce each case in failing tests,
   implement, run targeted suites then repeat full gates and field checks.
