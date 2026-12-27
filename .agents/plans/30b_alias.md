# Plan 30b — verify local Markdown ownership before projecting aliases

## 1. Problem
Review of PR #234 reproduced stale anchors and incomplete ownership checks
(see 30b_alias_arena/00_problem.md, original report 3e86077c and follow-up).

## 2. Scope and non-goals
Limit changes to aliases of local Markdown files. No schema, reference
contract, PDF changes, source rewrites or reindexing on the Mac.

## 3. Decision
Parse the verified local spelling directly. Require a registered unchanged
source and reject stubs. Preserve matching full bodies and original scoring.
When text repeats or its heading changed, clear anchors and navigate only to
the source. Preserve a verified unique heading when only its TOC ID drifted.
Inspect short aliases without rewriting their previews. Withhold rejected
links, including a direct cached locator justified by an unrelated span.

## 4. Verification
Reproduce with temporary local fixtures, test duplicate owners, changes in
reference mode, stale headings, multi-span citations and materialized short
links. Check the isolated Linux reindex against the Mac body, title and
chunk hashes. Repeat the full gates and review.

## 5. Risks and rollback
Rejecting an unverifiable path can omit evidence. Keep previous immutable
spans and diagnostic records intact. A new verified reindex suffices.

## 6. Review record
The designated command on PR #234 could not refresh its expired OAuth
session. Under the previously recorded user direction, three independent
reviews covered rules, introduced regressions, history, prior PR guidance
and comment contracts. They found the reference redirection, stale exact
links and short provenance problems in the briefing. Tests reproduced
them before changes. The complete local suite passed, including both
TypeScript checks, lint, type checks, build and testbed smoke. An isolated
rebuild retained the reference titles, bodies and chunk input hashes.
Historical fragments with no matching parsed span or intact block stay
unverified, even when a substring looks familiar. No matches are invented.
