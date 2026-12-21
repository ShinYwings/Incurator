# v0.85.0 Master Implementation Plan
Date: 2026-12-21
Status: APPROVED. Independent Arena proposals, adversarial review, responses
and private counterexamples recorded under natural_graph_arena.

## 1. Objective
Recover a mathematical note's original evidence for a Korean natural
question without naming a file or typing a formula. Remove the observed
cross-document publication failure and make graph construction practical
for long Markdown and PDFs. Preserve source authority and complete reuse.

## 2. Explicit Non-Goals
No production rebuild, document edits, new index, schema migration, automatic
model switch, changed query gate, or loss of saved data. No provider fallback
that synthesizes an unsupported relation. Do not change benchmark weights.

## 3. Strict Quality Conditions & Release Gates
Use the same twelve questions, note IDs and selected math spans before and
after. Measure relevant note, formula in context, original L1 in context and
actual grounded answers separately. Require improved source-formula recall
without sacrificing note recall. Preserve literal questions and test stale,
mixed-source, ambiguous and unrelated evidence. Verify long sources by
controlled provider replay, transaction rollback, attributed supports and
call counts, then full local and remote gates.

## 4. Locked Design Decisions
- Follow verified primary/formula proof edges and bounded same-section
  evidence. Label supplemental choices, never infer equivalence. Keep
  original rank and use context budgeting and normal trace ownership.
- Preserve exact span ids and checkpoint contracts. Batch span persistence
  and validate staged units in bounded transactions. No provider inside.
- On final graph parse failure only, split once and validate each half with
  its own spans. Keep original cached batches usable. Resolve relation
  endpoints per producing batch and type. Reconcile relation supporters
  using only actual candidate-to-stable substitutions.
- Full lint remains global. Keep the publication gate strict except for a
  missing span on proven same-source discarded non-serving units. Do not
  carry discarded or unselected checkpoint rows into an authoritative set.
  Detect active, staged, retired, orphan and other structural defects.
- Apply document structure and on-demand expansion as discussed in
  [DocNavRAG](https://arxiv.org/abs/2608.01565) and
  [DocTrace](https://arxiv.org/abs/2606.10921). Keep evidence semantics
  instead of replacing typed relations with co-occurrence from
  [FastGraphRAG](https://microsoft.github.io/graphrag/index/methods/).

## 5. Scope Exclusions & Stop Conditions
Never bypass failed evidence checks, collapse a cross-document definition,
lose work on interrupted staging or publish half a source. Preserve independent
lifetime work. Remove only demonstrated waste. No holdout inspection.

## 6. Evidence Ledger
Baseline a1907dd6. Private isolated DB, 25 of 26 L2 errors share an audit
failure. Other failure is unparseable graph output. Twelve independent
Korean questions, note/body/original counts lexical 10/1/1 and hybrid
11/3/1 (same local embeddings, no expansion or neural rerank). Rehearse the
audit gate on the copy only. No raw examples, answers or private paths in Git.

## 7. Execution Phases
P0 above, P1 specs and bilingual documentation, P2 failing counterexamples,
P3 small scoped changes, P4 same-probe comparison and independent review,
P5 local and remote CI, merge and install while preserving settings and draft.

### P4 addendum for PR #218
USER_REPORT.md feedback archived verbatim in natural_graph_arena/04_review.md.
Cross-check the three independent reviews with the authors. Each change
needs a failing regression, targeted checks, full gates and private replay.

- Make Markdown code and display detection mutually exclusive during future
  parsing. Keep installed indexes safe by rejecting ambiguous code-backed
  equations at read time. Exclude annotations from selectors. Preserve
  answering prose and whole evidence when an id is already ranked.
- Verify nonempty citations per graph object in live and resumed responses.
  Keep truly empty sets distinct from objects claiming no support.
- Recompile only the permitted source generation or legacy initial units,
  then audit the selected ids transactionally. Never adopt a discarded
  claim or consume a live resumable checkpoint in the DB-only helper.
- Track asserting units by producing trace and apply stable substitutions at persistence. Test identical spans in two different batches.
