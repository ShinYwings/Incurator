# v0.87.3 Master Implementation Plan

## 1. Objective
Surface distant qualifications of a retrieved method with independently
citable text. Reduce redundant answer work. Compare both suites against
disabled retrieval with fixed questions and the same desktop model.

## 2. Explicit Non-Goals
No reindex, new provider, schema, storage or command changes. No paper
or benchmark identifiers in code. No reduction in tool access or reasoning.

## 3. Strict Quality Conditions & Release Gates
Test distinct method, threshold, negation, wrong owner, outdated proof,
caption, code, ambiguity, duplicate and budget cases. Verify full-source
identity and both page locations in the provider input. Check original
formulas and their actual answers, timings and independent claims. Preserve
the disabled control. Require local checks, review and remote CI.

## 4. Locked Design Decisions (Arena Consensus)
Keep existing primary passages. Permit one additional verified explanation
on a different page in deep modes. Reuse current source and policy proof
and corroborate the qualification in its local text. Do not infer that
contradiction or novelty follows from the match. Provide precise workspace
locations and query-focused verbatim passages and avoid duplicate reads
where evidence is sufficient. Keep all ordinary fallback paths.

## 5. Scope Exclusions & Stop Conditions
No unsupported origin links or unsourced summaries. Isolate the audit
from live data. Do not touch independent worktrees, notes or history.
Restore the user's environment after testing.

## 6. Evidence Ledger
See conditions_arena. Frozen prompts, inventory, examples, source comparisons,
measurements and actual answers remain on this machine only.

## 7. Execution Phases (Follow TDD and CI at each phase)
1. Independently inventory the source corpus. Specify positive and negative tests.
2. Verify failures, implement and replay. Check isolated and end-to-end evidence.
3. Exercise paired app sends, restore the user's model and session, verify
   release checks and review before merge. Report uncertainties explicitly.

## 8. Review follow-up (inbox 74dfaebf)
Objective and scope remain those above. An independent corpus check found
right-span/wrong-sentence matches, repeated extraction across pages and noisy
conditional prose. A correct ID alone is insufficient. Validate the excerpt
together with the ranking path. Keep fixed positive and distractor examples
and compare against the same named route without the extra passage.

The retrieval proposal normalizes adjacent phrase inflections, recognizes
specific limitations and keeps a bounded original paragraph for short
qualifications. The workspace reviewer showed that arbitrary preceding
sentences, or lowering overlap globally, would create misleading links.
The independent auditor found relevant-looking OCR duplicates and off-topic
conditions even with a valid source proof. Favor sentence-local specificity
and direct query corroboration where available. Prioritize a verified
threshold exception, require independent support for broadened cases,
and withhold noisy or duplicated evidence. Do not require the user to know
the exception's terms. Preserve the direct evidence and budgets. Test these
failures first, implement, then re-evaluate both direct anchors and the
named route for missed and extraneous links. Keep residual gaps explicit.
