# 23 · Knowledge integrity and real sidebar acceptance · v0.86.0
2026-12-27 · fix/knowledge-integrity · integrity_arena/00_problem.md

## 1. Intent
Fix all reproduced failures in order of data integrity and provenance,
then improve latency while preserving the ranked candidate budget and
evaluate the installed Obsidian Send path. This minor release repairs documented
contracts. No new endpoint, policy, setting or stored format.

## 2. Non-goals
No note rewrite, migration, reindex, history purge, new inference service,
automatic mathematical proof, evaluation fixture in application logic or
global provider default change.

## 3. Release gates
Prove split Unicode, delayed saves, failure, cancel and late-result cases.
Prove truth survives hydration and a lost cited span degrades the item.
Verify direct recorded dependencies and conflicts under the existing snapshot.
Exercise bad query and row vectors and redirects. Replay identical input for
exact score parity. Exercise actual Send, measure DOM receipt and completion,
confirm answers and primary citations on the original twelve plus L3/L4,
conflicts and subsequent questions. Restore all model selections. Run all
local gates, isolated testbed smoke, review and remote checks.

## 4. Consensus
Accept the three proposals subject to critiques and defenses. Commit the
captured send, isolate revisions and cancel owned work. Keep separate UTF-8
stream states. Prove all cited sources using bulk lookups. Preserve direct
and derived labels through hydration. Limit verification to recorded links
and eligible identities. Show scope in verification and distinguish source
support from consistency. Keep the full search and expansion paths. Mark
initial and fitted prompt subsets as partial. Restrict prior-question hints
to referential, unambiguous same-conversation follow-ups. Benchmark exact
matrix assembly avoiding new persistent caches. Resolve canonical aliases
for lookup only. A fixed score change, unbounded memory or a weaker snapshot
rejects a speed optimization.

## 5. Exclusions and stops
Preserve user files and unpublished work. Stop on a destructive need, user
intervention during a test, or an unresolved capability trade. Do not strip
context, skip reranking or reduce recall for a latency target.

## 6. Evidence ledger
Current master 05170b6a, v0.85.7, schema 14. Local read-only audit found
the payload and Send defects. The old evaluation used a separate answer
process and never exercised L4. Baseline real Send sample 1, 6, 12 before
backend edits. Private results and backups under ignored .cache/integrity.
Keep output.md and the separate lifetime worktree. Revert by code and
bundle only. Back up and restore settings, retain existing chats.

## 7. Execution
P0 collect baseline and proposals. P1 English docs then Korean and specs.
P2 failing cases, transport and provenance fixes. P3 vector and alias tests,
prompt coverage and follow-up fixes. P4 review, verify native ranking,
testbed and full CI. P5 install, run live Korean acceptance, correct any
regressions and verify restoration. Archive plan in Git before release.

### Revision after baseline and second cross-review
The full prompt subset needs matching backend accounting. The integration
proposal to limit initial item admission received two objections. Older
backends cannot interpret a new flag and truncating the pack destroys
scope and expansion. Accept a single opt-in additive CLI option
`--max-items` only on a matching build. Keep defaults and normal MCP intact.
Bind the cap to fetch admission after policy and ranking. Keep every
remaining payload on the trace, ordered and eligible for normal expansion
and verification, preserving token limits. Update version to v0.86.0.
No persistent schema change. Profile the large real session store and
eliminate the redundant parse of an already validated JSON object while
retaining the atomic process-time recheck. Check that status messages
are excluded from time to first answer text.

### P4a · Same-span revisions (USER_REPORT PR #226)
Reviewer reproduced a stale report and entity resolving to newly edited
dependencies without a changed source span. Proposed repair is to match
the currently eligible displayed source identity and its text, preserving
bounded excerpts and restricted scope. Reject changed generation or content
before recording verification. Preserve normal clipped search results,
check L3/L4 projections and fail closed on malformed links. No source
mutation or new version of the pack. Document and test both directions
before repair. Check the installed responses against the current DB.

### P4b · Scoped vector failures (USER_REPORT PR #226)
Reject invalid norm inside the Metal retry boundary. Retain valid rows and
carry degraded coverage through the engine even when origin stderr is not
shown. Scope invalid-row checks to the requested families. Fail closed
for the all-invalid eligible case. Do not convert a family with no candidates
to a spurious outage. Keep exact scores, no API changes and a single CPU
retry. Red tests must assert the engine outcomes as well as raw vector
output. Validate with native parity and tests. No user data operation.

### P4c · Send ownership after a remote deletion (USER_REPORT PR #226)
Pin the session owner across saves and verify the committed question still
exists before consuming draft input. A deleted or superseded conversation
must never overwrite the fallback session. Preserve drafts and handle
concurrent intentional switches without reactivating a prior conversation.
Test remote tombstone at start and later save, same-ID replacement, success
and manual switches. Keep valid local-only tests and no storage change.

### P4c follow-up and P4d · Stale turn and launcher guards
Preserve a visible interrupted state for partial stops. Require a completed
reply for a previous user question to guide retrieval. Do not match arbitrary
emoji as errors. Bind item-limit capability to checked launch settings and
verify again after the asynchronous version response. On missing proof,
use token-only admission. Test a changed launcher during and after the check.
Never replay an uncertain provider request.

### P4e · Distinguish historical citations from new retrieval
The live global follow-up falsely retracted a report present in the prior pack.
Two reviewers rejected replaying old text or trusting answer prose alone.
Keep an ephemeral list of the typed IDs in the prior sidebar projection, keyed
by the precise assistant object and workspace. On eligible short follow-ups,
intersect exact visible references with these IDs. Disclose that historical
membership does not verify current claims. Provide general absence guidance
on reload. Red tests cover unrelated and prefix IDs, hidden statuses, different
workspaces and new queries. Verify on live global Send and conflict follow-up.

### P4f · Current eligibility of explicit conflict relations
Apply the existing authoritative support gate under the same connection
before reporting contradictory relation IDs, including for claims linked
to relations. Preserve active, correctly authored contradictions and
restricted policy. Red test failed support after fetch, valid and invalid
supports on one edge, and direct authored evidence. Verify no query per
edge or new model/DB operation. No change to ranking or eligibility rules.

### P4g · Preserve citation links inside assistant tables
Apply display-only table syntax handling to the two Markdown answer
renderers. Restrict to complete wikilink aliases in a header/delimiter
table, skip fences, code, math and already escaped separators. Use the
same display text for formula stamping. Never normalize or mutate source
answers. Protect native internal Markdown links before applying page
and section heuristics. Preserve hidden pages, explicit block locators,
PDF navigation and modifier clicks. Cover synthetic variants under Vitest.
Re-render every actual final answer inside installed Obsidian and check
rendered anchors, table structure, resolved notes, headings and handler
ownership, especially when the title itself looks like a page.

P4g boundary tests require literal indented code, block transitions,
quoted tables and actual href precedence over an alias. Both reviewers
concur on preserving native note ownership and literal code.
