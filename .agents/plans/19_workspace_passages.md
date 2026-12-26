# v0.85.4 Master Implementation Plan
December 26, 2026. Branch fix/workspace-passages. Approved after Arena.

## 1. Objective
Recover the same named-note subject with and without a path. Reduce warm
lookup cost by generating excerpts only for returned pages.

## 2. Explicit Non-Goals
Preserve BM25 scores, original selection hints, editor targeting, global
Knowledge, scope, public interfaces, and source documents. No checkbox
classification or new routing based on a particular note or language.

## 3. Strict Quality Conditions & Release Gates
Reproduce path term interference and unused preview work independently
before implementation. Verify 27 paired questions, path and basename
fixtures, ambiguity, long lines, Unicode, PDF order and bounded previews.
Run review before CI, both local suites, types, build and live verification.

## 4. Locked Design Decisions
Mask only successfully resolved file references on their original NFC
coordinates. Keep selected hints and path-only behavior. For positive
pages selected by name, use content terms for the excerpt anchor and
window. Keep body-only matches on the original terms. Sort with internal
priority for named positives, then slice before line tokenization. Retain
zero-score named notes in the outer mapping. No candidate score changes.

## 5. Scope Exclusions & Stop Conditions
Stop on project leakage, a changed link or edit contract, or evidence loss.
Keep gpt-6.3-astra and the pending graph refresh unchanged.

## 6. Evidence Ledger
See workspace_passage_arena, originating report at c3f096e3. Current
project probe retained the intended note in first place in all 27 cases.
Adding its path reduced exact subject presence from 27 to 22. The three
unqualified task queries remain a separate exploratory quality gap.

## 7. Execution Phases
Document, reproduce, repair, validate both ranking and cost, install,
verify restored settings, review, run CI and merge. Preserve all private
fixtures in the ignored audit directory.

### Plan 19 review feedback, PR #222
- “Plucker.md?”, “"Plucker.md"”, “Plucker.md 설명해줘”. Only punctuation or an unmatched topic remains. A clipped normalized filename hit loses its original terms at the excerpt step.
- “File manual_handbook.md, text 'camera rotation' then a long gap then 'manual handbook Plücker FOUND', ask='manual_handbook.md Plucker', query=buildRetrievalQuery('camera rotation', ask).” Two selected hint terms can outvote the actual normalized question. Include NFD Korean.

Three independent reproductions show that punctuation is an inadequate
proxy for content. Use one per-page decision from actual indexed term
frequencies for both the line scorer and the window. Prioritize a matching
subject, then a matching selection, then the complete original terms.
Keep the secondary hint available to the window. Re-run all paired cases.

### Plan 19 page boundary and multiline review
- “blank.md = Protocol. plus 6 pages containing topic, query blank.md topic, topK=1 returns only blank but still tokenizes one discarded topic page.”
- “manual.md has related concepts such as coordinate transformations geometry texture linear models inverse imaging projection matrix color points sampling and gradients.” After a blank line, “AX42는 어디에?” gets dropped by the 16-term cutoff.

Preserve the established final paragraph rotation in both questions.
Subtract absent named scores from available preview slots before slicing.
Both fixtures fail on the first implementation. No separate scoring rule.

## Verification
The /code-review:code-review 222 command was attempted on the open PR
and repeated at 4aedfac2. Authentication was unavailable. Applied the
standing alternate review authorization in RELAY.md. Independent reviewers
checked project rules, concrete regressions, history, PR #221 guidance and
comment consistency. Fixed clipping on unmatched and punctuation-only
remainders, separate question versus hint priority, final paragraph priority
and vacant named slots. Reruns passed 14 targeted cases and 471 synthetic
comparisons including cache lifecycle, exclusions and PDF scores.
No unresolved high-confidence finding. All 75 paired local file orders and
scores were identical. The subject of 27 named questions was present in
27 excerpts, up from 22. These measurements concern the named subject,
not task classification. No test data or private paths published.

Backend 2,478 passed, six skipped, four expected failures. Plugin 1,757
passed, three skipped. Ruff, mypy, TypeScript and production build passed.
