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

### Admission review
The short-passage review predicted loss of topical support to one
unrelated textbook hit. The long-page review confirmed the second OCR
window can be the caveat. Automatic desktop verification exhibited
three named hits but a missing original in local mode. Preserve all
previously selected early passages and independent-source diversity.
When a newly verified named result has no entry of its own in the
ordinary ranking, keep it after the verified prefix under the existing
item and token limits. Do not override stale, competing or previously
ranked versions of the same ID. Recheck primary and condition replay.
The independent reviewer reproduced subfigure and dash labels at the
start of a long caption. Detect those boundaries before window scoring,
with a regression retaining complete figure mentions in prose.
Reject experimental boilerplate and require stronger than one two-word
phrase per source when the candidate repeats no topical term. Use the
independent reviewer's measurement counterexample as a negative control.
Treat a proven qualification as sufficient before admitting extra
named hits. Preserve the independently requested counted unit when
an unambiguous Korean lower bound has been paraphrased, without
changing retrieval routing. The graph reviewer requires original
unit evidence. The independent minimum reviewer vetoes weakening
count or noun matching. Verify exact nouns and counts, ambiguity,
wrong units, and no implicit English equivalence.

### Verification
All seven pairs survived separate new desktop derivations in both
modes. One lower-ranked ordinary hit concerned a different type of
failure. It was not annotated as a related condition. All twenty pairs
in both fixed replays passed, without the designated distractors.
These checks used development cases. The textbook still misses the
specified earlier locus. Whole-answer latency on the primary desktop
run increased against the previous version despite cheaper graph work.
Independent review reproduced long caption and generic phrase leakage.
Both now have passing counterexamples. The requested review CLI again
required login. Backend tests passed (3093), including the new probes,
along with Ruff, mypy, earlier plugin type checks, test suite and build.
