# Plan 29c — automatic paper verification on PR #232
## 1. Objective
Close the live misses logged in USER_REPORT after the fixed-rank tests.
Take named-paper evidence from the verified source. Avoid unnecessary
global search when adequate paper evidence exists on the graph route.
## 2. Explicit Non-Goals
No new prompt, classifier shortcut, input override, quota increase,
schema change, permission change, vault edits or title-specific templates.
## 3. Strict Quality Conditions & Release Gates
Exercise both deep routes with fresh search derivations from the desktop,
preserve paired original text in both frozen rankings, verify date,
precision, scopes, ties, captions and distractors. Repeat relevant gates
and compare actual duration including unsuccessful runs.
## 4. Locked Design Decisions (Arena Consensus)
Runtime found a ten-second secondary rerank of citations. Independent
source review found a 1,200-character exclusion that dropped entire OCR
papers. Graph review objected that the first window can omit an essential
end-of-page claim. Keep short ranks and consider bounded, corroborated
windows from long OCR text only where ordinary text is insufficient.
Require literal, local topic support on verified pages, without treating
mention in a reference list as proof. Graph review proposed corroboration
from separate adjacent phrases for a renamed operation. Source review
requires sentence-local support and rejects generic phrase overlaps.
The lead rejects replacing unscoped hybrid search or relying on title
matches alone. Preserve ranking and use strong verified method and failure
statements in the same paper as complementary original text only.
## 5. Scope Exclusions & Stop Conditions
Retain earlier eligibility and conflict guards. No edits to experimental
data, truncation of chat, grading by page alone, or relaxation to tokens
alone for automatic exception attribution.
## 6. Evidence Ledger
The same questions with independently derived terms exposed a missing
claim when two views of a method used different words, an OCR-only source
miss, and missing limits in discussions of counts and measurement noise.
Fresh query terms are not stored as text. Use independent wording variants.
## 7. Execution Phases
Pair docs, red tests, implement and replay. Rerun directly in Obsidian,
review, local CI and remote checks. Keep the raw measurements private.
