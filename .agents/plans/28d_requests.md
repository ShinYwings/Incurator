# Plan 28d — direct method lookup in source-location requests
## 1. Objective
Fix the two real misses captured in USER_REPORT.md at 6a226a99. Repeat the
identical questions in separate sidebar conversations after the fix.
## 2. Explicit Non-Goals
No broader reading permissions, translation changes, question-specific
rewrites or relaxed source filtering. No changes to budget or storage.
## 3. Strict Quality Conditions & Release Gates
A page number display request must not suppress multi-page lookup. Keep
numbered scopes, version ambiguity, literal and exclusion rules. Test
strong competing titles and explicit multi-paper requests. Keep the
existing primary ranking unless two locations independently support a
specific limitation in a requested main-text and appendix comparison.
## 4. Locked Design Decisions (Arena Consensus)
The source reviewer reproduced a literal unnumbered page-number phrase
introduced in one derived query. The independent reviewer distinguished
this from the actual constraints and identified a missing Korean method
cue. Preserve raw queries. Ignore only a supported display phrase when
checking the derived scope. For trigram conflicts prefer a complete
contiguous original title only when competing hits are subsumed and
there is no independent competing subject. Prove the cited limitation
across verified pages before promoting it for appendix requests.
## 5. Scope Exclusions & Stop Conditions
Keep ambiguous copies and titles, conflicting references, exclusions and
specific page requests on the ordinary path. No additional model call per
request or extra corpus pass. Retain direct tool access.
## 6. Evidence Ledger
Independent replay of the two original questions, two fresh translations
per question and existing real corpus fixtures. The first live answers
were correct via direct tools but neither delivered the targeted pair.
## 7. Execution Phases (Follow TDD and CI at each phase)
Update paired guides and specs. Test negative scopes first. Patch and
verify targeted passages on both fixed and live queries. Review and repeat
local and remote checks on the new head before merging.

Adversarial check. Original locator-first Korean phrases with optional
punctuation must constrain the result even if the translation drops the
number. Extend the same explicit scope check and its adversarial tests.

Use the downstream numeric consistency guard for early repeated-claim
promotion too. Retain the original ranking when both candidates specify
different thresholds. Test before changing the ranking.

Preserve explicit section requests when a complete title happens to have
a repeated objection. Restrict early promotion to a request for the
appendix or limiting conditions, then retest the corpus.
