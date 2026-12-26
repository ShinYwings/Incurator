# v0.85.3 Master Implementation Plan

Date 2026-12-26. Arena in live_knowledge_arena. Release base 877a4b49.
Status APPROVED for backward-compatible repairs after independent critiques.

## 1. Objective
Complete the authorized v0.85.2 deployment and refresh. Correct graph
eligibility, search scope and source hydration. Reduce corpus indexing time
and investigate end-to-end latency on twelve original Korean questions.

## 2. Explicit Non-Goals
Retain the user's primary notes, registered corpus, history and workspace
boundaries. No bulk ingest, new schema, model-family or prompt change.
Restore the user's requested Obsidian selector after testing. No unrelated
changes to the separate lifetime worktree, output.md or global settings.

## 3. Strict Quality Conditions & Release Gates
Prove each bug with failing fixtures before editing the implementation.
Rehearse rebuild privately, inspect source coverage, verify replay safety,
require current nonempty report prose and L4 with grounded citations. Confirm
a full current vector count, finite output, active model and dimensions.
Verify fresh retrieval for each question, exact display, note locator,
mathematical response and latency. Keep limitations visible. Require both
suites, types, lint, build, testbed smoke, adversarial review and green CI.

## 4. Locked Design Decisions
- Recheck verified graph assertions against available authoritative generation,
  source, unit, lineage and span evidence during deterministic rebuild.
  Distinguish incomplete peer data from contradicted ownership. Transition only
  proven stale assertions. Keep live siblings and authored edges. Never attach
  an unsupported latest description to surviving evidence. Check relation
  projections, synthesis and the read-only audit.
- Apply strict scope to graph candidates before capping and choosing fallback,
  including ungrounded graph items. Preserve the existing spanless local entity
  contract, accurate exclusion counts and scoped explore persistence.
- For an interrupted local Markdown move, reuse the existing ownership, file,
  source hash and unique span proof before indexing full text. Do not relax
  workspace checks or rewrite the source registry.
- Use Metal for the default corpus GGUF on compatible Apple Silicon only.
  Preserve CPU queries, input limits, model, normalization, candidate counts
  and serial reranking. Validate and retry the same uncommitted batch once
  on CPU if GPU loading or computation fails. Verify ready rows and report
  any degraded indexing. No change to translation or intent classification.

## 5. Scope Exclusions & Stop Conditions
Keep private observations and prompts in ignored storage. Never re-run frozen
D2 inputs. Stop if the target vault changes, user sources would be rewritten,
a new storage contract is necessary, or real provider access is unavailable.
Keep progress that can safely be resumed across transient provider failures.

## 6. Evidence Ledger
Fresh SQLite backup passed quick_check. Generated files and plugin assets
backed up separately. Rehearsal on private copies preserved all completed
source coverage. See Arena for stale assertion, replica and scope cases.
The first embedding timing comparison retained top-five membership but
changed four of 144 top-twelve slots. Inspect downstream answers directly.
No assumption that corpus throughput predicts interactive latency.

## 7. Execution Phases
- P0 inspect vault, permissions and tools, benchmark, rehearse and protect state.
- P1 English docs and specs first, then faithful Korean guides.
- P2 no DDL. Exercise current, retired, mixed-lineage and partial graph states.
- P3 targeted red tests, small implementations and independent verification.
- P4 resume guarded batches, build L3/L4, materialize, check full vector
  coverage, then replay the actual questions through the installed client.
- P5 evaluate tool calls on testbed, local gates, PR review, CI, release,
  verify runtime configuration and preserve private acceptance evidence.

Graph review resolution. Keep the cached relation history in storage. Use
one shared projection of the supported fact and verified references for
generation, materialization and natural retrieval. Avoid changing raw prose
when the newest assertion is stale. Exercise a surviving valid sibling.

### Plan 18 inspection and review
- Retired units in discarded generations left verified graph supports, including references to absent spans. A rebuild trusts that flag and can feed stale citations to L4. A cached relation description may originate in a stale assertion even when an earlier support is valid.
- “Ten excluded reports outranked one allowed report. The global route returned zero items, ten policy exclusions and one report omission.” Include an ungrounded L3 and an empty admitted graph with a scoped native fallback.
- Reindexing after a note move produced truncated bodies despite a current owner and matching span hashes. Handle exact identity, ambiguity, drift and workspace restrictions.
- Corpus embedding is CPU-bound on Apple Silicon. Retain query execution and validate accelerated embeddings and CPU recovery.

### Plan 18 hydration verification
- Four failed long-span hydrations on reindex. One moved paragraph passes full source and span verification. Three heading/code spans still occur as exact unambiguous blank-line delimited blocks in unchanged parsed Markdown, although the current structural split differs. Do not authorize changed documents or guess a missing passage from a preview.

Keep current parser semantics. For a missing structural hash only, match
a unique whole block with the same hash and preview in a local unchanged
Markdown source. Keep reference documents out. Never emit guessed headings,
change persisted identity, reassign a source or index a matching prefix.
Exercise changed, repeated, stale-owner and redirected files.

### Plan 18, PR #221 review
- “Synthetic New.md with 600-char registered current paragraph and matching span stored under missing Old.md produced evidence_status='ok', locator Old.md#Example, locator_status='exact', correct full New.md text.” Preserve the verified current locator through source-section, search index, global fallback and context verification. Never reassign a source or widen a workspace.
- “UPDATE compiler_generations SET status='staged' (or UPDATE knowledge_units SET generation_id='GEN-pending-peer'). Rebuild publishes 1 report, generate_report_prose succeeds, audit [], and materializer indexes graph_relation + community_report while omitting the staged unit. Same outcome if the unit is also explicitly failed and generation pending.” Keep incomplete peer evidence distinct from evidence disproved by an authoritative record. Avoid premature permanent rejection of pending claims.
- Two-peer partial sync without claim_supports caused the receiving rebuild to advance a stale revision. Importing the missing evidence could not recover that row and a reverse sync propagated the invalidation to the healthy source.
- “Put 390 chars of prose ending with $$gradient = alpha + beta$$ inside a text fence, separated by blank lines. Seed its old heading_section hash + preview (matching unchanged full source).” An exact text match cannot promote a code sample to a live formula. Carry the verified heading or cite file only.
- A mocked accelerated float32 vector at the overflow boundary passed the batched norm operation and failed the one-dimensional writer check, skipping the CPU retry.


P4 review extension. Independent peer simulations establish that incomplete
evidence must be deferred locally without a new stale revision. Exclude
pending evidence from local eligibility in every consumer, retain valid
siblings and resume after complete sync. Disprove only explicit mismatches.
The production rehearsal found no missing claims without a contradicting
membership. Recheck all counts. Keep the text and verified locator coupled
across hydration, indexing and context. Match prose only outside fenced
regions and code only inside its type. Avoid an exact heading claim on a
recovered block without verified structure. Use the actual packing norm
for accelerator preflight. Cover every case in a separate regression and
check all affected consumers. No schema change.

### Plan 18 eligibility follow-up
- “Additional missing table graph_relation_supports yields no proof rows, yet active imported relation/report survive pre-rebuild reads via legacy zero-proof fallback.”
- “Additional mixed case: imported report citing both a valid and pending sibling remains eligible before rebuild despite pending citation.”

P4b. Per schema §§21.5–6, preserve provisional diagnostic access while
admitting only supported extracted edges and L3 rows whose citations
are covered by their eligible relations. Exercise absent support tables,
a mixed complete and incomplete report before rebuild and eventual
recovery. Authentic fixtures must prove extracted edges. Keep authored
topology independent. No schema or permission changes.

### Plan 18 local audit
- “In tiny fixture one valid formula returns normally, then sqlite3 authorizer denying json* functions yields OperationalError 'not authorized to use function: json_extract' from literal.source_matches.”
- “Exact queries for methodology.md, 00_Project/methodology.md and decision_log.md all missed the named note in top 4.” Explicit project references rank below body mentions even in the active workspace.

P4c. Preserve support for SQLite without JSON functions per the preceding
portability review. Register a single Python predicate before ranking in
all three formula lookups, exercise with a SQLite authorizer denying JSON
and leave indexed provenance unchanged. Investigate workspace ordering
separately, without writing project files or embedding workspace drafts.

### Plan 18 citation review
- “Document correctly showed file-only location, but literal.source_matches('[[Example#Old title]]') still admitted a hit, including fenced content. In prose, '[[Example#Old title]] $$gradient = alpha + beta$$' was also promoted.”
- “The moved case also failed '[[Example#Current]]' in open scope despite materializer verifying destination, because literal.py:115 still compares old s.relpath. Preserve restrictive source policy.”

Use the projection to remove obsolete headings before the FTS cutoff and
on the final link. A changed path still requires fresh move proof, both
workspace permissions and exact text. Test reused paths and rejected scopes.

### P4d active workspace ranking

The local read-only audit found an explicit workspace file can miss every
slot because the body never mentions its own name. Distinct proposals from
the workspace and retrieval reviewers converge on promoting unambiguous
literal .md names in the question, then filling remaining slots with the
same body ranker. The alternative of adding names to indexed text changes
ordinary scoring and hands the model a synthetic line. Exclude it.

Counterexamples include duplicate names, even if one body cannot be
read, stale cache, a filename in selected text only, an unmatched foreign
path, a suffix of a path with spaces, a URL, an attachment or a separate
wiki reference. Keep the original question separate from the selection,
compare whole NFC paths, use only in-scope nonempty content, retain original
paths for display and preserve top-K, snippet and cache budgets. No graph
ingest, new syntax, fuzzy matching, task database or cross-project search.
Test a cold and warm build, explicit names and nested paths, Unicode,
stronger body mentions, ambiguity and exclusion. Check all project-index
paths on device without transmitting any file. This is a ranking correction.

### Plan 18 final review regressions
- Fixture line.md = 'draft '.repeat(2500)+'\n## Plücker\nPROOF', query `line.md Plucker`, HEAD snippet contains PROOF, initial draft omits it.
- With only local methodology.md body 'Protocol.', queries `01_Workspaces/Other Project/2026 (old) methodology.md` and `foreign/user's methodology.md` promote unrelated local methodology.md.
- “natural._supported returned [('Source equation — Old title','$$x = alpha + beta$$')] because natural.py:_FIELDS/_item read s.section_title directly.” A file-only definition was also associated by obsolete section.

P4e. Preserve the original body scorer's snippet on named matches, compare
the entire path across punctuation, retain lists of distinct names.
Suppress projected headings on claim labels. Reject section inference when
either side is file-only. Exercise both directions and a verified control.

### P5 Korean replay failures
- With provider derivation denied, three questions answered with a note but missed the exact equation. For two, a top-two entity cites exactly the desired display. A cross-script vocabulary mismatch prevents the current two-term overlap condition. The other has a verified equation among the same 40 reranked candidates, below the first page.
- “native_sections returns early on raw == working, meaning the provider-fallback recovery depends on arbitrary punctuation (the same question without '?' skips it).”

Separate blocked graph generation from the software release. First replay
under configured quota fallback had twelve resolved note citations and nine
exact equations. Keep the graph job pending until capacity or authorization.

Independent proposals. Both reviewers verified a unique explicit display
from one of the two best graph hits on the two failures. Their independent
counterexample for a weaker proposal was a top-two hit with two displays.
Do not treat a single title or a repeated English word as proof. The other
proposal votes for sections by English prefix. Reject that design. Arbitrary
stemming and a second source can reward an unrelated equation. An isolated
probe found a simpler alternative. The existing reranker already scores the
right verified claim on the next page and its owner matches the leading L1
paragraph. Keep candidate scoring, returned primary page and budgets.

For Korean provider fallback only, exclude explicit links, math, phrases
and negations. Preserve normal evidence first. When primary lookup has no
equations, allow one unambiguous singleton display explicitly referenced
by a leading current scoped entity. Otherwise inspect at most one additional
page from the same search, for exact verified equation support in the leading
current Markdown paragraph's source. Never serve second-page records directly.
Keep priority, proof, scope and code guards, distinguish a candidate from a
proven answer, and check no hidden extra call. Retest malformed and unrelated
claims, ambiguous entities, punctuation and same-source counterexamples.
Complete fresh confirmation on all 12, then restore the requested selector.

### P5 review
- “Fixture limit=1, rank one denied B.md (or stale report), rank two ordinary A.md paragraph: old _search_hits(reserve=None) returns []; P5 reserve=[] promotes rank two paragraph into ordinary evidence.”
- “In-memory eligible same-note claim plus valid first paragraph, update live KU source_span_ids to 'not-json' while ranked snapshot retains prior verified ids. Without reserve natural_equations returns no candidate, with reserve it throws JSONDecodeError.”

Both reviewers independently reproduced a post-filter boundary shift.
Split the raw engine page before any filtering. Keep evidence access checks
on both parts, count policy omissions on the primary part only. Expose no
secondary IDs or rejected reports. Use tolerant typed list decoding for
unusable live claims. Exercise the engine boundary instead of stubbing the
projection that owns filtering. No new user-facing parameters or behavior.

### P5 priority
- “Minimal limit=2 fixture [paragraph, indexed L1 $$a=b+c$$, same-note verified KU $$d=x-y$$] returns [paragraph, $$d=x-y$$, $$a=b+c$$].”
Keep the direct primary page in place when it already contains a display. Both reviewers independently reproduced this. Test the first-page ordering.

### P5 boundary and native failure
- “Using the Korean fixture 공간에서 직선과 평면의 관계를 알려줘 with working query equal to raw, primary [A plain paragraph, B $$ratio=n/d$$], and independent lexical C 공간 직선과 평면의 관계 + D $$x=y+z$$ in another section. In-memory build_evidence returned [A,B,…] for unset and [A,C,D,B,…] for fallback.”
- During a fresh live confirmation one worker died in ctypes Pointer_subscript. The installed binding uses the hidden embedding dimension for a pooled rank buffer whose contract is the classifier output dimension. Do not call the generic embedding path on a rank output.

P5b. Preserve primary ranked displays ahead of the Korean lexical
supplement. Extend the existing guard to that insertion point too.

Two independent native reviews inspected the installed binding, the
sequence batch API and the decoder. A generic generation eval call has
different KV semantics and token output flags. A global driver override
affects unrelated embeddings. Neither is appropriate. Use the binding's
one-sequence, all-token embedding decode flow with explicit rank pooling.
Check the actual pool, reject empty token batches, copy one scalar while
the output is live, clean up on all exits and preserve full-list failure
semantics. The crash trace is consistent with the bad width, not proof of
the precise call. Test with a scalar-only object rejecting all slicing,
absent output, decode failure, truncation and device selection. Validate
on the installed model over a complete set of fresh questions. No dependency
changes, parallel ranking, persisted schema or user-facing changes.

### Plan 18 P5c, PR #221, 2026-12-26
- “Add a verified primary-page KU (third hit) to the same no-punctuation fallback fixture. Its normal source display S1 makes direct nonempty. Unset returned [A,S1,B,K,…], fallback returned [A,S1,C,D,B,K,…].” A 1,613-char display is also clipped before that check.
- “Real HybridEngine on a temporary DB, stub only fusion.rrf_fuse = [FusedHit('removed-by-reindex',.8,1), FusedHit(valid_paragraph,.6,2)], limit=1, no models. Without reserve [] as expected. With reserve the ordinary rank-two paragraph becomes visible, while trace.fused only names missing rank one.”
- “A malformed projection in a hidden KU has provenance.source_span_ids = null or [{}].” Also test a primary display containing a blank line.

Two independent in-memory verifications including a definition pair
confirmed the union of promoted and as-yet unseen primary entries. Preserve
the existing 10-item group budget. Use the full uncropped body with a
single structural display guard. Shorter excerpt limits remain unchanged.
Reject malformed reserve provenance before computing the permitted set.
Partition using the post-rerank ordinal before hydration. Fused ordinals
would incorrectly use pre-rerank order. Keep this private to the engine,
record the structural D2 change without rerunning the consumed holdout.
No changes to scoring, trace payloads, or the persisted schema.
