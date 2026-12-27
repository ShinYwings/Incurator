# RELAY

**Branch:** `release/v0.88.0`

## Goal

Continue the ROADMAP active queue from B1/B2 retention; the cache correctness
prerequisite shipped as v0.82.6 / PR #207 on 2026-09-12.
The popover report concerned fabricated evidence for a References page
outside the supplied context. The separate v0.82.8 fix shipped in PR #209.

## Plan Reference

Implemented prerequisite plan: `08_schema_open_guard.md`, v0.82.7, in Git history.
Independent review accepted pre-setup refusal of newer/malformed schema stamps.
The prompt-lifetime Arena is underway at
`.agents/plans/prompt_lifetime_arena/00_problem.md`. Prior prompt-lifetime and
session-writer findings remain in `.agents/plans/retention_followup_arena/`.
Implemented cache plan/evidence are in Git history, removed from active files.
Active approved master is `.agents/plans/09_prompt_lifetime.md`; independent
review accepted core schema/evidence/lifetime/fleet implementation. Native
cross-platform packaging and AGY adapter qualification remain release gates.

## Analysis & Reasoning

Cache selection now preserves retained data and unknown files/schema, inspects
only a private DB copy, and rejects observed stale candidates before deletion.
Opening a WAL DB even mode=ro created sidecars; private-copy inspection fixes
that without altering originals. Final checks are not an atomic writer lease.

Next correctness issue: prompt runs commit before provider completion and before
artifact publication. A finite cap can delete a live producer's unreferenced run.
BEGIN IMMEDIATE alone merely postpones a publisher until after deletion. Need
an ownership/lifetime design across callers and peers, not a timing grace period.
Session pruning races Obsidian's writer and stale selected-message state.
User decided on 2026-09-13: "Protect saved chat links too; retain diagnostics
while those chats exist". Saved chats are retention owners alongside knowledge
records and stored query traces. Session save/delete/sync coordination is now
a prerequisite of this lifetime contract, not a later optional protection.
Full replay and thumbnails remain required. Tombstones have no fleet
acknowledgement floor.

## Progress Status

- PR #207 merged; v0.82.6. Backend 2015 passed, 6 skipped, 4 xfailed; plugin
  Vitest 4.1.11 1286 passed, 3 skipped. Ruff, mypy, TypeScript, testbed gc preview
  and all GitHub CI passed.
- Actual `/code-review:code-review 207` failed expired Claude OAuth. User said
  "don't care claude code" and authorized proceeding with available agents.
  Three independent reviewers covered five lenses; no introduced findings ≥80.
  This was a recorded substitution, not a successful skill invocation.
- No production GC, migration, reindex or retention setting change. Production
  last_root remains `/Users/shin/shinywings/second_brain`.
- Independent producer/fleet/retention proposals and cross-critiques are saved
  in prompt_lifetime_arena. A two-device private reproduction proved both
  directions of GC tombstone import can leave live report references dangling.
  Latest Arena extension covers saved chat ownership, offline saving and
  recoverable session commits. No lifetime application code changed yet.
- v0.82.7 prerequisite implemented on fix/schema-open-guard: reject future or
  malformed schema stamps before application setup. Review found and fixed
  same-name trigger ambiguity. Final backend 2045 passed, 6 skipped, 4 xfailed;
  plugin 1286 passed, 3 skipped. Ruff/mypy/TypeScript/testbed status passed.
  D2 hash re-armed with demonstrated unchanged 141-object initialized schema;
  consumed holdout was not rerun. PR #208 merged as 1d614e06 on 2026-09-14
  (KST), all remote CI green. Completed plan removed; merged branch pruned.

## Critical Context/Blockers

Do not disable useful reclamation, truncate chats or expire history as a silent
stability trade. Product capability reductions need a concrete user decision.
Actual production data deletion/migration still needs authorization. Prompt-run
policy was delegated; session window remains user-selected. No new finite
job/query/compiler history windows have been selected.

## Historical runtime incident and recovery

Runtime incident 2026-09-14: `.venv` contains an editable source link refreshed at
15:55; it was not used for dev-tool installation, but made the active MCP server
load unmerged schema15 code. Antigravity MCP config also pointed at a deleted
temporary probe vault. Restored `VAULT_ROOT` to `/Users/shin/shinywings/second_brain`
and routed the configured command through `/tmp/incurator-runtime-wrapper`, which
uses detached v0.82.7 commit `1d614e06` until v0.83.0 is shipped. Production DB
was not migrated or written; stable-wrapper `wiki status --json` returned 0.
Because direct user commands invoke `.venv/bin/wiki` and bypass MCP config, the
editable `.pth` now points at the detached v0.82.7 runtime source as well.
Direct `wiki status --json` succeeds with and without `VAULT_ROOT`.

### Runtime recovery correction (2026-09-14)

The temporary runtime changes also moved config/cache resolution because
config.get_global_config_dir derives its root from __file__. Prior status
success did not validate the original production DB. Preserve all v0.83 WIP in
a local checkpoint commit and move its branch to a separate development
worktree. Restore canonical root checkout to shipped schema14 and the runtime
.pth/MCP command to canonical paths, then verify original cache identity and
read-only aggregate counts. Do not migrate or copy production data.

Finish saved-chat extension and synthesize the template-compliant prompt
lifetime plan. Session writer correctness belongs in this design; Dashboard
controls and new history-window policy remain subsequent.
The v0.82.7 prerequisite is shipped. Close remaining implementation feasibility:
native plugin/Python lock compatibility versus immutable session files, and
actual AGY per-launch context forwarding. Reviews/consensus are saved as 05_*
and 07_session_files_critique.md. Native dependency Linux locks may differ from
Python flock; verify exact primitives. Real probes remain private. No lifetime
code or production migration yet.
Cache release cleanup is complete: master bookkeeping pushed, merged branch
pruned locally/remotely, sole worktree clean before new Arena bookkeeping.

### Update (2026-09-15, historical hotfix verification)

Earlier progress text above is historical: v0.83 implementation IS underway,
preserved in local commit52783718 on release/v0.83.0 at
/Users/shin/shinywings/Incurator-lifetime-dev. It is incomplete/unshipped.
Original checkout is master with shipped schema14. Restored .venv editable
path and Antigravity MCP command to the original checkout. Previous /tmp runtime
redirected config/cache resolution; its status success was not production
validation. Verified original cache13ed51f8b06cb88e: schema14,49sources,
5063prompt_runs,123query_traces; canonical .venv/bin/wiki status --json exit0,
empty stderr. No migration. Temporary runtime checkout remains unused.

PDF hotfix implemented and independently reviewed in94b755bc/9f441c78; completed
plan/evidence retained in Git history. Backend2045passed,6skip,4xfail,3subtests;
Ruff/mypy134files; plugin1308passed,3skip; TypeScript/build/private11-pagePDF/
testbed status passed. Native7->11 actual bibliography payload and revised-file
followup tested. Final reviewer closed native stale-cache P2; no remaining
introduced >=80 findings. Five-lens substitution was authorized by user after
Claude OAuth failure; code-review skill was not used. Actual incident viewer/
document unavailable, so exact incident cause remains unconfirmed.

### Update (2026-12-27, Codex, prompt lifetime worktree)

PR #209 shipped as f184c99d. Resolved the interrupted merge of that commit
into the 52783718 checkpoint. The lifetime implementation remains local and
incomplete. The branch name predates the unrelated v0.83.0 release in PR
#216. Keep schema 15 isolated from the running application.
Production data migration/deletion still needs explicit authorization.

### Update (2026-09-21, Codex vault-read hotfix)

Current checkout branch: `hotfix/v0.82.9-vault-read`, base f184c99d.
PDF v0.82.8 already merged as PR #209; earlier awaiting-PR state is stale.
Investigating user sandbox_apply read failure. Arena: plans/vault_read_arena.
Preserve separate lifetime worktree and existing timeout USER_REPORT verbatim.
No production data/config changes. Next: reproduce launch, synthesize fix, TDD.

### Update (2026-09-22, Codex vault-read release)

Current branch `hotfix/v0.82.9-vault-read`, PR #210. Root fix complete: native
Codex containment only, vault-only write grants, external reference reads intact.
Actual auto/read-only/inherited-root exec probes passed; backend2045passed,
plugin1313passed, TypeScript/Ruff/mypy/build/testbed status passed. All6remote
checks passed on a44962fb. Review/evidence archived in commit5a20a43d; completed
plans removed in release commit. Actual Claude code-review invocation failed
expired OAuth; two independent reviews (including five lenses) found no>=80
introduced issue, using standing recorded substitution permission.
Next: push final release commit, green CI, merge/prune, deploy v0.82.9 bundle.
Production notes/DB/config unchanged. Separate lifetime WIP remains untouched.
Claude/AGY read parity is separately queued, not claimed fixed by this patch.

### Update (2026-09-22, vault-read hotfix SHIPPED)

Current original checkout is master. PR #210 merged82aeceec after all6final CI
checks passed. v0.82.9 bundle deployed to second_brain's incurator-obsidian-agent;
manifest/main.js/styles.css byte-match local verified build. Old0.82.8 bundle
backup at .cache/vault-read-plugin-backup. Obsidian reload remains necessary to
activate newly installed code; no forced reload of user UI was performed.
Merged hotfix branch pruned locally/remotely, fetch --prune done. No task-owned
worktree created. Separate lifetime worktree preserved. Original notes/DB/global
CLI config unchanged; last_root still second_brain. Private probe environment
snapshots and auth symlink removed. Arena/evidence/reviews remain in Git5a20a43d.
Current user's configured Codex sandbox incident complete; other provider read
parity and prior timeout report remain queued, not claimed implemented.

### Update (2026-12-16, Codex provider compatibility)

PR #211 merged at 9d6ae733, all six final checks green. Original checkout
is master. v0.82.10 backend and Obsidian bundle installed and verified.
Release branch pruned locally and remotely. No task-owned worktree. The
separate lifetime worktree, output.md, user data and CLI configuration were
preserved. Production last_root remains second_brain. The previous plugin
bundle is in .cache/provider-refresh/plugin-backup-0.82.9.

Reload Obsidian once for activation. No forced reload. Verified the installed
bundle maps the previous Gemini Flash preset to Hydrogen with high effort,
Knowledge disabled and Quick Query enabled. Synthetic Gemini and Codex
open-document and popup probes passed. Backend 2052 passed, plugin 1364
passed, lint, typing, build and testbed checks green. Claude review command
failed expired OAuth. The recorded user waiver applied. Three independent
reviewers checked the release and fixes. Evidence at ed687541, 1a7372d8 and
f78a72fe. No change to separate queued work.

### Update (2026-12-16, Codex token audit)

Audit only on master, v0.82.10. Offline fixtures show repeated PDF spans,
pinned bodies and bibliography excerpts in some turns. Tab-list questions
include live editor text. A standalone metadata-only path and any reduction
of history or implicit link coverage would require separate scope. No product
code, settings or stored conversations changed. No live inference. Existing
lifetime worktree and queue remain independent.

### Update (2026-12-16, Codex) — input audit follow-up

v0.82.11 merged to master via PR #212 at bafee7a7. Runtime metadata and
Obsidian plugin installed. Ready for Obsidian reload. All six PR and push
checks green. Backend 2052 passed, plugin 1438 passed. The independent
review fallback covered five lenses. No authenticated review CLI after the
user excluded Keychain access. Two pin regressions and one guide issue fixed.
Evidence at e27f7d99. Inert MCP sizes measured, live enabled/disabled cost
delta unverified. No changes to vault data, settings or prior counters.
Separate lifetime worktree and direct-read follow-up remain independent.

### Update (2026-12-16, Codex) — MCP input audit

Audit only on master after PR #212. No provider CLI execution, Keychain access,
product code or configuration change. CLI tool schemas and actual input usage
must be distinguished. Codex profiles layer over user config. Check per-launch
MCP exclusions for Quick Query while retaining explicit sidebar requests.
Antigravity normally loads tool definitions on demand. Large HTML results
are a separate potential cost when URL tools are used. Billing delta unknown.
The separate lifetime worktree has an unfinished merge. Leave it untouched.

### Update (2026-12-21, Codex long Markdown hotfix)

Branch `hotfix/v0.82.12-long-markdown` from 6d3c7f16. Investigating blocked
questions on large Markdown in Obsidian Agent. Arena in long_markdown_arena.
Preserve complete chat history, active editor truth and original user files,
including output.md. Leave separate lifetime worktree untouched.

Arena completed with independent retrieval, budget and safety proposals,
cross-critiques and defenses. Active master plan 10_long_markdown.md. Reproduced
overlong requests and lost evidence via real Send and CLI serialization with
mocked host/inference. Next steps are docs, red tests and implementation.

Long Markdown hotfix implemented through TDD. All eleven synthetic Send
cases now preserve the target and conversation. A read-only live Codex
probe returned the unique synthetic tail answer. Preparing PR review
and full QA before the release commit.

PR #213 local checks passed. Archive a99c02a1. Independent review fixes
verified after expired Claude OAuth. Next: final remote CI, merge and deploy
while preserving the existing unsent composer and original user data.

### Update (2026-12-21, Codex reference verification)

PR #213 merged at cc2effc9 after all six checks passed. v0.82.12 runtime
and plugin installed. Active bundle verified. Composer and line chip restored
exactly. Local two-note input decreased from 413986 to 51128 serialized
characters. A pre-existing one-line mismatch hid nearby evidence. Tracking
the reading-only follow-up on fix/markdown-reference-neighbors. No user
content sent to a provider. The unrelated lifetime worktree is untouched.

Plan 11_markdown_neighbors.md approved after independent cross-review.
The user asked for a multi-agent system audit and improvements to context
and answers after the Markdown work. Queued immediately after this check.

v0.82.13 PR #214 implementation verified locally. Archive fbbbc98b.
Backend 2052 passed, plugin 1480 passed. All three reviews clear after
expired Claude OAuth. Remote checks then merge and verify in Obsidian.

### Update (2026-12-21, Codex grounded questions)

PR #214 merged at 1a6656bc. v0.82.13 activated and verified. The same
two-note unsent payload is 50953 serialized characters, question, line
reference and neighbors present. Preserved the unsent input and selection.
On release/v0.82.14 for the requested broad QA review. The independent
agents reproduced loss of question subject, wrong-tab answers and clipped
retrieval. No change to the lifetime branch, existing output.md or vault.

Plan 12_grounded_questions.md approved after independent reproductions and
cross-review. Next are English and Korean documentation, TDD and verification.

v0.82.14 synthetic Codex follow-up returned the exact tail code and 41
observations. Keeping the evaluated engine byte-identical and applying
the excerpt projection at public search and evidence assembly. Verify D2
fingerprints without touching the benchmark or its tests.

PR #215 on release/v0.82.14 verified locally. Plan and reviews archived
at c78e078a. Reviewed follow-up fixes for repeated normalized text, source
identity, interrupted continuation and delayed evidence across chats.
Backend 2063 and plugin 1556 passed. Claude OAuth unavailable. Three agents
completed the authorized substitute review. Next verify GitHub checks,
merge, prune this branch and verify the running plugin and unsent state.

### Update (2026-12-21, Codex Markdown and QA shipped)

Original checkout on master. PR #215 merged at 93281bfa after six green
checks. v0.82.14 activated in second_brain. Verified loaded bundle and
matching installed files, testbed backend 0.82.14 and production last_root.
Release branches pruned. No task worktree. Existing lifetime worktree,
output.md, vault notes, settings and saved history preserved. No reindex
or schema change. Plan and verification in c78e078a. Claude review failed
expired OAuth. The recorded waiver applied and independent reviewers
confirmed fixes to their counterexamples. No Keychain access.

Obsidian recovered the original unsent question and line chip. A local
two-note check retained both and the surrounding text in 50953 serialized
characters (413986 before #213). No user question or note was submitted.
An in-memory 315k-character fixture against the running plugin found the
distant evidence on a same-note follow-up and conditional question, but
did not reuse the prior topic on a different note. The conditional switched
from a 275119-character edit prompt on v0.82.13 to 34243 characters for
reading on v0.82.14. No additional work remains on these reports. The
separate lifetime and provider parity work retain their existing scope.

### Update (2026-12-21, Codex full-context questions)

Branch feature/whole-note-and-history from 692b3afc. Arena in full_context_arena.
Preserve H2 history semantics and stored sessions. Existing lifetime worktree
and output.md remain separate. Production second_brain is on v0.82.14.

Arena and plan 13_full_context.md approved. Baseline Send on testbed ResNet
missed middle and tail. Overflow dialogue alone serialized 596779 bytes.

PR #216 on feature/whole-note-and-history verified locally. Plan and review
archived in b1b4d239. Whole Markdown and ordered replay verified with
synthetic materials. Next verify final checks, merge, prune and activate
while preserving the unsent composer and independent lifetime worktree.

### Update (2026-12-21, Codex full-context release shipped)

PR #216 merged at a7fdafb2 after six green checks. Current original checkout
on master. Completed feature branch pruned. Archive b1b4d239. Installed
and verified v0.83.0 backend metadata and running Obsidian bundle. Testbed
status ready. Production last_root remains second_brain, schema unchanged.
Restored unsent composer and original line chip. No user note, chat or draft
was sent in synthetic tests. The user selected gpt-6-astra only in Obsidian.
Checked the selector, persisted model and live client. Codex config unchanged.

Local in-app replay with synthetic history and a complete Markdown note
retained all six markers in the final prompt and left history unchanged.
Claude review failed expired OAuth. Applied the recorded waiver and independent
reviewers verified the fixes. No Keychain access. Original output.md and
separate unshipped lifetime worktree untouched. Its working branch name
predates this release. Use the next free minor when it is ready.

### Update (2026-12-21, Codex retrieval comparison)

Branch feature/contextual-retrieval from 5bda040e. Reviewing search and
evidence against public Cursor behavior. Knowledge currently off on the
user's v0.83.0 plugin. Preserve this choice, schema 14, evaluation isolation,
output.md and the independent lifetime worktree. No production reindex.

User clarified the focus on LLM Wiki note and formula understanding.
Plan 14_contextual_retrieval.md agreed. Baseline 9/40 and 23/40 top-one
on private lexical source probes. No actual content leaves this machine.

On feature/contextual-retrieval, PR #217. Local gates green on 1c1ec14f.
Claude code review OAuth expired. Three independent reviewers reproduced
scope, citation, label and focus defects. P4 follow-up active.

P4 complete on feature/contextual-retrieval. PR #217 final checks pending.
Plan and acceptance archived at d8bf8253. Review findings covered. Local
gates green. Next merge and verify deployment in original checkout.

### Update (2026-12-21, Codex LLM Wiki v0.84.0 shipped)

Current original checkout on master. PR #217 merged at 2d4f4029 after
six green checks. Completed feature branch pruned. Plan and verification
archived at d8bf8253. 2159 backend and 1690 plugin tests passed. Claude
review invocation failed expired OAuth. Applied the recorded waiver.
Three reviewers reproduced nine scope, citation, label and focus issues.
Added regression tests and verified fixes before merge.

Backend metadata, testbed readiness and active Obsidian bundle verified
at v0.84.0. Retained schema 14 and second_brain root. No reindex or
migration. Removed temporary measurement DB. No user notes were sent to
a model for testing. The live formatter processed the synthetic pack
once with automatic retrieval on and skipped it with retrieval off.
The actual Knowledge setting remains off. Unsent draft and line chip
restored, Obsidian model gpt-6-astra unchanged. Global Codex config
unchanged. Existing output.md and independent lifetime worktree preserved.
Use the next available minor for that work when ready.

### Update (2026-12-21, Codex natural questions and long-document graphs)

Branch feature/natural-questions-long-graph from a1907dd6. Active v0.85.0
brief in natural_graph_arena/00_problem.md. Use an isolated DB copy. No
production data change or reindex. Preserve independent lifetime branch.

Arena and plan 15_natural_graph.md approved. Private baseline collected.
Review the complete source lifecycle, including discarded and reused IDs.

PR #218 on feature/natural-questions-long-graph. Code-review command failed
expired OAuth. Three independent reviewers supplied counterexamples. Plan
15 P4 follow-ups active. Private tests and source work remain isolated.

Work on feature/natural-questions-long-graph verified. All review cases
closed, acceptance archived in fa74395c. Next verify PR #218 remote checks,
merge and install, preserving the active Knowledge setting and draft.

### Update (2026-12-21, Codex LLM Wiki v0.85.0 shipped)

Original checkout on master. PR #218 merged at e2e2c2de after six green
checks. Completed local and remote branch pruned. Archive fa74395c.
Local backend 2238 and plugin 1690 tests passed. CLI status ready, isolated
testbed MCP check passed. Claude review unavailable due to expired OAuth.
Recorded waiver applied. All six independently reproduced findings closed.

Private benchmark results in local-only .cache/natural/LLM-Wiki-QA-KR.md.
Local Qwen2.5 answered the real-note samples. Private DB copies, retrieved
excerpts and raw answers removed. No external provider received user notes
for this experiment. The user-authorized Obsidian model gpt-6-astra was
restored after gpt-6.3-astra again rejected even a synthetic request.
Verified selected, client and persisted values. Synthetic formula and id
returned via gpt-6-astra. Global Codex config unchanged.

Backend and running Obsidian verified at 0.85.0, Knowledge off retained,
line chip intact, installed formatter verified with synthetic evidence.
Production root remains second_brain. No reindex, migration or live ingest.
Historical jobs still require a retry. Original output.md and lifetime
worktree untouched. Use the next free minor for that independent work.

### Update (2026-12-21, Codex live graph and Astra)

Branch fix/knowledge-grounding from 8278a9da. User authorized retry of
26 failed graph jobs and Knowledge on with gpt-6-astra. Preflight verified
IDs 167–192. Isolated backups under .cache/retry. Keep user files, global
settings, lifetime work and output.md unchanged. Arena in grounding_arena.
Arena accepted. Plan 16_grounding.md active. Scoped graph jobs and initial Knowledge requests in progress.

Scoped jobs running, original plugin backed up and updated locally to 0.85.1.
Knowledge enabled. Local scope includes 26 L2 retries and real Astra questions.
Remote release pending, original user notes stay out of repository and CI.

PR #219 opened on fix/knowledge-grounding. All 26 L2 jobs terminal, 20 published
and six skipped. Deterministic graph and search materialized, audit clean.
Global prose and embeddings left out of scope. v0.85.1 installed, active
Knowledge with gpt-6-astra, line chip restored. Verification, review and local
gates green. Rate-limited individual answers are being retried separately.

Implementation archived in a534ceac. Review follow-ups covered and remote checks
passed. Final release CI in progress. The twelve actual prompts match the installed
plugin byte-for-byte. After projection, six earlier questions retrieved the target
display and span again, all in the first seven slots.

P4g addressed an unverified heading on a headingless Markdown note. Rechecked
the affected answer and all 12 complete assembled prompts under the installed
release. All 12 inputs contain the target expression and exact source ID.
Answers cite the requested note via path or heading. 1704 plugin tests passed,
three skipped, TypeScript and production build green. Waiting on PR #219 CI.

P4g final Unicode follow-up ac734b1f. When the raw path was decomposed,
Obsidian recognized only its NFC spelling. Retain the verified spelling in
the presentation copy. All twelve prompts NFC-equivalent. Vitest 1705 green
plus TypeScript and production build. Await final release gates.

### Update (2026-12-21, Codex v0.85.1 shipped)

Original checkout on master. PR #219 merged at 587197b5 after six green checks.
Release branches pruned. Implementation archives at a534ceac, a4604546 and
ac734b1f. Actual review command failed expired OAuth, recorded waiver applied.
Three independent reviewers verified fixes. Backend 2324 passed and plugin
1705 passed. Ruff, mypy, TypeScript, build and testbed status green.

All 26 scoped L2 retries terminal, 20 published and six skipped with no eligible
unit. No remaining retry error. Deterministic generation and search refreshed.
Leave global prose/synthesis and a full vector refresh out of this scope.
Prior duplicate community rows remain. No migration, full reindex or edits
to source notes. Original root second_brain and schema 14 preserved.

Knowledge enabled in Obsidian only. Runtime and plugin at 0.85.1, gpt-6-astra,
existing context chip restored. 12/12 independent answers, primary equations
and note citations verified. Fifteen native link targets resolved, 14 heading
and one file. Private local-only report .cache/retry/LLM-Wiki-Astra-KR.md.
Pre-run backup stays private. Existing output.md and independent lifetime
worktree remain untouched. Continue independent lifetime work in its own checkout.

### Update (2026-12-21, Codex search speed and graph prose)

Original branch fix/fast-knowledge from 233165a1. Full vector reindex and L3/L4 refresh explicitly authorized. Preserve 12/12 original equations, source notes, independent worktree and output.md. Snapshot and Arena started.

### Update (2026-12-26, Codex system audit)

On fix/fast-knowledge from 233165a1. Knowledge audit Arena active.
Existing private snapshot available. Respect the existing refresh pause.
Keep production, output.md and the independent lifetime worktree untouched.

Plan 17_knowledge_audit.md approved after independent proposals and critiques.

PR #220 opened on fix/fast-knowledge. Focused tests green. Claude review CLI unauthenticated. Recorded review substitution active. No live vault changes.

Code complete at 620a177a. All review findings reproduced and corrected,
including all-retired replica selection. Independent verification passed.
Backend 2375 passed, plugin 1713 passed, lint, types, build, ResNet testbed
and reference tests passed. Review CLI required login again. No production
reindex, deployment, prompt submission or change to the pause marker.
Next action is final PR #220 CI, merge and branch cleanup.

### Update (2026-12-26, Codex system audit shipped)

Original checkout on master. PR #220 merged at abf36353, all six checks green
on aa3f609c. Tree matched the verified release. Merged branch pruned locally
and removed remotely. No audit worktree. Research and review at ff350df1.
The separate lifetime checkout remains at 52783718. Preserve output.md.

The offline audit found 703 stale dependencies among 17,264 ready vector rows.
Six paired lexical searches kept identical results with median 1.227 s before
and 0.080 s after. Median hybrid evidence construction on 12 untranslated
Korean questions was 13.21 s before and 10.48 s after. Exact equation retrieval
remained 4/12 without query derivation. This run cannot establish full plugin
answer parity. Audit details and limitations in .cache/audit-dec26/AUDIT.md.
The detached working database was byte-identical to the preserved original
before cleanup. Production last_root remains second_brain. Schema 14 unchanged.

The operational vector and L3/L4 refresh remains paused. No installation,
reindex, migration, provider submission or data change on the production vault.
No remaining code task for PR #220. Keep lifetime work in its separate checkout.

### Update (2026-12-26, live Knowledge verification)

On fix/knowledge-throughput, base 877a4b49. The user has now authorized
v0.85.2 deployment, resuming the paused full reindex and graph generation,
12 live Knowledge questions, fixes and research grounded in their vault.
Check actual note structure first. Preserve source files, unrelated worktrees
and output.md. No global model-setting edits. Planning and preflight active.

Arena complete. Plan 18_live_knowledge.md active for v0.85.3.
0.85.2 installed and running in Obsidian. Knowledge enabled. The
gpt-6.3-astra selector was rejected by the account. Use tested gpt-6-astra
for the replay, then RESTORE gpt-6.3-astra per user. Private snapshots
in .cache/live-dec26. Initial CPU reindex interrupted under contention.

On fix/knowledge-throughput, PR #221. P4b under review. Production graph
repair after isolated rehearsal covers all 40 published L2 sources, audit
clean. 44 exact reuses and 17 new reports saved. Configured provider
returned individual quota with 113h43m to reset on one post-cooldown retry.
No further attempts until reset. Asked user about per-job fallback. The
first corpus pass continues. Restore gpt-6.3-astra after testing.

P5. v0.85.3 built and installed, Knowledge active. After first pass, the
fresh graph projection and CLI reindex verified current normalized vectors
for every indexed chunk. Registered sources and span rows preserved. L3
provider still blocked, L4 absent. The initial replay completed under
query-derivation fallback. Twelve resolved primary note citations but only
nine exact target spans. P5 tests cover single-entity citations, same-source
reserve evidence, path collisions, scope, ambiguity and punctuation. New
independent verification in progress. Keep the selected model restoration.

### Update (2026-12-26, release candidate)

fix/knowledge-throughput, PR #221. Release patch 0.85.3 running in Obsidian,
Knowledge enabled. User-selected gpt-6.3-astra restored in the live client
and saved configuration after testing gpt-6-astra. Original model rejected
by account. All 12 answer contexts contained the designated full equation,
all 20 wikilinks and 17 heading targets verified. Provider term derivation
degraded. Validated complete current vectors, L3 prose 61/250 and 189 left.
L4 awaits provider capacity. No graph provider substitution authorized.
Check current eligibility and runtime before resumption. Private evaluation
in .cache/live-dec26. No edits to primary notes. Local gates passed.
Plan 18 and alternate reviews archived in d1f2511c. Check remote CI.

### Update (2026-12-26, deployment and graph continuation)

PR #221 merged at 5117b4d7 with all six checks green. Branch pruned.
Installed assets matched, model restoration confirmed. Current vectors
28,977/28,977 and all 133 rechecked Knowledge items matched. Do not
rerun graph begin. Resume idempotently on the approved provider after
quota reset, estimated 2026-12-31 12:45 KST. No background retry scheduled.
Retain the previous lifetime state above and the separate worktree.

### Update (2026-12-26, workspace excerpt audit)
On fix/workspace-passages from c3f096e3. Plan 19 in preparation for a narrow
v0.85.4 patch. File priority from PR #221 holds but explicit paths displace
identifiers inside long note excerpts. Keep graph blocker and model unchanged.

Plan 19 archived in 3d5cb564. PR #222, all local gates passed, actual review
command could not log in. Standing alternate reviewers verified fixes.
Compare the installed workspace snippets before and after deployment.

### Update (2026-12-26, finished workspace release)
Master 33c2c0af. PR #222 merged after six green checks. Local and remote
branches pruned. No changes to the lifetime worktree. Plugin and backend
0.85.4 installed with gpt-6.3-astra restored and Knowledge on. Actual
sidebar named-note lookup recovered 27/27 subjects. The 12 recorded
Knowledge packs regenerated byte-identical prompts without additional
model calls. All 28,977 current vectors verified after merge. No active
implementation plan for this work. Only the previously recorded operational
graph quota item remains. Preserve the earlier lifetime relay above.

### Update (2026-12-26, graph and Knowledge work complete)
Master bab09919, PR #223 merged after six green checks. Plan 20 and
review evidence in fc007ac4. The review CLI required authentication and
the standing alternate review procedure verified every confirmed finding.
Installed v0.85.5. Approved graph continuation is complete. No pending
reports, six current syntheses and all vectors checked. Both matched and
fresh runs passed all twelve Korean equation and primary note checks.
gpt-6.3-astra restored in the sidebar and saved settings, Knowledge on.
Private evaluation in .cache/astra-refresh/REPORT.md. The local and remote
release branches are pruned. The independent lifetime worktree and
output.md remain untouched. No open task from the graph quota item.

### Update (2026-12-26, Knowledge latency complete)

On master. PR #224 merged 35f13e38 after six green checks. Plan 21 at
d0134bef. Local and remote fix/knowledge-latency branches pruned.
The installed plugin and runtime are v0.85.6. Twelve fresh Korean
questions with Knowledge and gpt-6-astra passed. 18 links and 17 anchors
resolved. Fixed-input native results matched all 96 records and scores.
The original gpt-6.3-astra model is restored in the live client and
settings. Knowledge remains on. No change to the global backend provider.
Private timings and answers in .cache/knowledge-latency/REPORT.md and
ANSWERS_KR.md. No open task on this release. Preserve the independent
lifetime worktree and untracked output.md.

### Update (2026-12-26, Knowledge answer and retrieval time complete)

Master, PR #225 merged a1648de5 after six green checks. Plan 22 archived
at 870c8a0e. Release branches pruned locally and remotely. v0.85.7 installed.
The fresh twelve-question Korean Knowledge comparison passed with
gpt-6-astra. Median complete turn fell from 32.81 s to 25.71 s.
All primary note links resolved, 96 fixed-input ranked records matched.
Restored gpt-6.3-astra in the live client and saved settings, Knowledge on.
No change to global backend provider, notes or index. Private evaluation
in .cache/answer-time/REPORT.md and ANSWERS_KR.md. Independent worktree
and output.md preserved. No open task on this release.

### Update (2026-12-27, Knowledge design audit)

Read-only product audit on master at 4882a8d5, v0.85.7. The prior
25.71 s median measured an isolated prompt-builder and CLI replay.
Actual Send and first-visible-token latency remain unmeasured. All
twelve questions took the local route. No L4 evidence was exercised.
Reproduced loss of provenance labels, incomplete source checks,
unchecked dependencies and contradictions, split UTF-8 decoding and
send/save/cancel races. Findings and reproduction details remain local
in .cache/answer-time/SYSTEM_AUDIT_KR.md. No fixes shipped in this audit.
Verified Knowledge on and gpt-6.3-astra unchanged. No edits to product
code, settings, notes or index. Preserve unrelated output.md and the
independent lifetime worktree.

### Update (2026-12-27, Knowledge integrity and live Send)
On fix/knowledge-integrity from 05170b6a. User authorized fixes to all
audit findings, accuracy-preserving speed improvements and real Obsidian
Send verification with Knowledge, gpt-6-astra, the original twelve questions,
L3/L4, conflict and follow-ups. Restore gpt-6.3-astra. Keep live data,
independent worktree and output.md intact. Planning in progress.
Plan 23 accepted after three independent proposals and cross-critiques. Real Send baseline started.
Plan 23 revision. Two reviewers checked initial item admission and version compatibility. Additive CLI option requires v0.86.0.
PR #226 opened on fix/knowledge-integrity. Review command requires login. Using the recorded independent review procedure. Local validation and live acceptance underway.
PR #226 review fixes P4a–f implemented. Six checks green on e618bb0b.
All twelve live original questions retained the intended source/formula
and core answer. Finish extended live checks, verify settings restoration,
complete rank parity, full local tests and final release checks before merge.
Extended sends completed and settings restored. All 96 fixed-input records
matched. Actual answer rendering caught three split table links and PDF
label overrides. Plan 23 P4g is scoped to display and navigation.
Installed 0.86.0. P4g corrected and all 27 rendered anchors verified.
Both full local suites passed. Live sends, settings, original chat and
config restoration verified. Plan 23 archived at 6db482a2. Awaiting
release CI on fix/knowledge-integrity and merge of #226.

### Update (2026-12-27, Knowledge v0.86.0 complete)
On master. PR #226 merged 44d82435 after all six checks passed on
e08e8fef. Plan 23 archive 6db482a2. Deleted the merged release branch.
The original twelve questions and six extended sends passed. Three
paired completion medians improved from 33.08 s to 25.27 s. All twelve
finished at a median of 26.00 s. The slowest extended case took 53.25 s
including direct file lookup. Final installed renderer resolved 27/27
links. Local-only evidence in .cache/integrity/REPORT_KR.md and
ANSWERS_KR.md. Original active chat, local configuration and saved and
runtime gpt-6.3-astra restored, Knowledge on. No open tasks for this
release. Preserve unrelated output.md and the independent lifetime worktree.

### Update (2026-12-27, Knowledge utility assessment)
Read-only product audit on master after #226. Private evidence and limits
in .cache/integrity/KNOWLEDGE_VALUE_KR.md. Fixed-rank removal of L3/L4
left the twelve reference expression ranks unchanged. This is an evidence
assembly comparison only. It does not measure Knowledge off, agent answer
quality or discovery. An L3 report omitted a condition present in its
source because only graph descriptions and source IDs reached the model.
No new implementation or retention decision requested. No settings,
vault data, index or backup changes. Preserve the independent lifetime
worktree and output.md.

### Update (2026-12-27, Knowledge modes)
Master 19d38ad7, PR #227 merged. v0.87.0 installed. All six checks green.
15 comparisons plus 6 repeats completed. Original model, note, session,
scroll settings and config verified restored. Knowledge enabled on Search.
Review CLI required login. Existing waiver and independent review applied.
No vault refresh. New PDF parsing does not backfill historical gaps.
No active release task. Preserve output.md and the separate lifetime tree.

### Update (2026-12-27, Codex, IDLE)

- On master. v0.87.1 landed in PR #228 at 4b00b5c9. Six remote checks
  passed. Plan 25 archived at 1c5aeead. The prescribed review tool required
  login. Independent review findings were corrected with regression tests.
- Installed and verified desktop/backend parity, source recovery, both
  full-text indexes and current vector coverage. Paired app validation and
  an additional control completed. Original saved and running model,
  workspace, mode, active session and backend configuration verified.
  Local audit records remain private. No unrelated worktree changes.

### Update (2026-12-27, Codex, IDLE)

- On master. v0.87.2 landed in PR #229 at 8902025b. Plan 26 archived
  at 0fa127f6. Six checks passed. Review tool blocked on login. Independent
  review cases fixed and covered. Local checks and both scopes verified.
- Installed matching builds, verified paired desktop responses, repeated
  the affected method lookup, and restored the saved and running settings.
  A separated appendix qualification can still require manual checking.
  No index rebuild. Unrelated worktrees and untracked material preserved.

### Update (2026-12-27, Codex, PR #230 merged)

- v0.87.3 merged f49098a3 on master. Plan 27 archived at e92e1f49.
  All six remote checks and local gates passed. Review CLI required login.
  Fallback review fixes are in the release. Scoped release branch removed.
- Paired desktop suite and additional checks completed. Restored the
  original model, Search toggle, session, file and backend settings. No
  reindex. Application usage counters and test conversations retained.
  Coverage still depends on the query and ranking path. Whole-response
  latency in Research varied with tools and session persistence.
- No active task in this release. Preserve the independent lifetime tree
  and output.md. Private reports remain outside source control.

### Update (2026-12-27, Codex, PR #231 merged)

Knowledge isolation and condition retrieval complete at 6c77525c. Plans
28–28c archived at eff90595 and 28d at dd803105. Both review invocations
and retries returned a login error. Independent review under the standing
waiver verified corrections. An unrelated shared evaluation number in two
paragraphs may still affect early ordering. No Keychain access.
Six checks passed after one slow PR backend run was cancelled and retried.
The clean merge build is installed and loaded on desktop. All 47 sends,
including paired comparisons and targeted repeats, restored the original
model, chat, note and Search. No reindex or deletion of prior sessions.
Private records remain under .cache/refine. Independent lifetime work and
untracked output.md are unchanged.

### Update (2026-12-27, Codex, Discovery)

On fix/discovery-evidence from 7248aedb. Arena in discovery_arena for
missed paired paragraphs, prior-work comparison and latency. Locked the
existing desktop trial inputs. Use only a private frozen index for
replays. Restore the active model and workspace after desktop sends.
Preserve separate lifetime work, personal data and output.md.
Plan 29 accepted after independent proposals and cross-critique.

PR #232 active on fix/discovery-evidence. Authorized desktop runs underway.
Plans 29 and 29a. Code review CLI required login. Standing independent
review in progress. Paired primary and qualification clauses recovered on
both frozen rankings. Verify the full app and restore settings before merge.

### Update (2026-12-27, Codex #232 automatic paper verification)
Completed 39 isolated desktop questions. Answer model restored. Hold the
merge on Plan 29c. A supplementary test drawing new query derivations for
the seven papers reproduced missed original paragraphs despite passing
fixed-rank tests. Keep the previous evidence and compare both routes.

Final 29c verification passed on seven fresh paper lookups in each mode.
A generic discussion of an unrelated failure remained lower in one local
ranking. Restored original answer model and backend settings. The user
changed the active note and selected Off after the answer trial. Preserve
the live desktop state, do not restore the earlier tab over new activity.

### Update (2026-12-27, Codex, #232 closed)

Merged 6d8f8a93 and returned to master. Pruned the merged branch and
temporary build worktree. Deployed clean 0.87.5 and verified installed
assets, model, backend, current note, mode and chat. No rebuild of the
vault or change to personal notes. The review CLI still needs login.
Independent review findings addressed. All local gates and six remote
checks passed. Private evaluation in .cache/insight/REPORT_KR.md.
Automatic retrieval recovered all seven paper pairs on both deep routes.
Graph time improved but prior end-to-end latency was not beaten and
hypothesis novelty varied. Do not claim a uniform Discovery advantage.
Independent lifetime branch and output.md untouched.

### Update (2026-12-27, Codex, Discovery milestone)

Queued F6 in ROADMAP.md for cross-paper mathematical comparison, assumption
conflicts and ranked, falsifiable hypotheses checked against experiment
history. This is a milestone entry only. Implementation and evaluation are
pending. Verified PR #232 merged at 6d8f8a93 with six successful checks.
The running Obsidian bundle matched the installed build and the plugin's
backend reported the same clean v0.87.5 commit. No settings or vault data
changed. The separate lifetime worktree still has an unfinished merge in
three agent files. Left that worktree and output.md untouched.

### Update (2026-12-27, Codex, lifetime merge recovery)

The interrupted PR #209 merge in Incurator-lifetime-dev is resolved in
local merge fbce213f. Its parents are the lifetime checkpoint 52783718
and the shipped PDF fix f184c99d. Only the three conflicting agent files
needed manual edits. The user requested conflict resolution. Integration
flows from master into the local development worktree. Keep its unfinished
schema 15 work off master and out of the installed runtime. The historical
branch name release/v0.83.0 is separate from the release shipped as #216.

### Update (2026-12-27, Codex, local lifetime branch sync)

Merged master a6006067 into release/v0.83.0 after fbce213f. Retained F6,
the original PDF report, the September triage and the shipped Send/Stop
guide in both languages. The schema 15 contract is an unreleased design.
No release version assigned. No changes to the installed runtime or vault.

The backend and plugin patch against master matches the original checkpoint
against 14b793f4, including whitespace. TypeScript passed. The same 10 backend
tests failed before and after the merge (134 passed in each run). The
pending retention work covers sync, eviction and reference scanning. Three
native packaging tests also failed on both trees because require-addon does
not export its package.json. Four lock tests passed in each tree, as did 40
additional PDF tests on the combined tree. Resume the existing lifetime plan
in isolation before considering a release. Do not deploy this checkpoint.

### Update (2026-12-27, Codex, lifetime release)

On release/v0.88.0 in Incurator-lifetime-dev, resuming approved plan 09.
The user requests the 13 failures fixed, schema completion, then a tested
release and deployment. Keep production isolated through rehearsal.

### Update (2026-12-27, Codex, v0.88.0 candidate)

Active branch release/v0.88.0. Original 13 failures resolved. Local CLI,
MCP, plugin build, private schema adoption and recovery rehearsed. User
explicitly approved backup, verification, production migration and install
after tests and merge. Preserve current Obsidian state and output.md.
Do not use any stale chat model or mode from prior release notes.

### Update (2026-12-27, Codex, review 09a)

PR #233, release/v0.88.0. Review corrections covered first creation,
delayed proof and source recovery, chat revisions, package detection, MCP
configuration and receipt reporting. Rehearsed adoption and rollback again.
Both review CLI attempts failed with expired OAuth. The prior waiver and
independent review evidence are recorded in 09a. Check the final remote
commit before adoption. Old peers need a full desktop install and local
database adoption before exchanging schema 15 data.

### Update (2026-12-27, Codex, two-device rollout)

Review 09b on release/v0.88.0 covers the historical ingest_jobs column
order seen on Linux. The user requested both devices upgraded, retaining
Syncthing rules. Both live databases remain at schema 14.
