# v0.88.1 — verified file destinations for stale Markdown anchors

## 1. Problem
See the report in 73d5009e. Eleven moved passages receive an exact link
to a file that is absent on Linux. The source still exists at its registered
destination but the occurrence or heading cannot be certified.

## 2. Non-goals
No writes to history, filenames, schema, export contract, rankings or scope.
No lower bar for a verified quotation. Do not touch PDF handling.

## 3. Evidence
The two private replicas agree on content, have three differing source
directories, and show nine duplicate hashes and two changed section labels.

## 4. Decision
Use the same guarded source proof for navigation and carry a separate
file-only destination for the limited eligible cases. Clear all unverified
anchors. Never allow the fallback to supply new verified passage text.
Require source, type, hash and preview consistency and retain index checks.

## 5. Acceptance
Test direct and indirect links, true exact cases, duplicate sections, changed
headings, policy, owner and content drift, plus no changed ranking inputs.

## 6. Execution
Docs, red tests, narrow fix, review, full checks and live verification with
the original 219 affected spans. Keep this in the same in-flight patch.
