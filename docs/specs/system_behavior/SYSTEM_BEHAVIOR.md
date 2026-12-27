# Incurator - System Behavior (v0.88.0)

The v0.87 Knowledge selector applies to automatic lookups. Off remains
independent of explicitly supplied material. Search runs local source
and section retrieval without English derivation, model startup, vectors
or semantic PDF suggestions. Research retains deeper translated retrieval.
When a Research intent is disallowed, prefer permitted local, then global,
then exploration with graph relations and exploration enabled. An unscoped
message cannot use a synthetic source section. Reject unavailable choices
and disallowed rollback targets before retrieving evidence.
Discovery requests scoped exploration. Both deeper modes prioritize primary
evidence alongside relevant project observations. Report missing conditions,
conflicting sources and gaps. A Discovery hypothesis requires evidence and
a falsifiable test. Never promote it or infer global novelty automatically.
The CLI profile is optional. Omission preserves the existing retrieval path.
No new storage schema or background indexing is involved.

For a novel hypothesis, distinguish the nearest documented attempt or
open proposal and compare different mechanisms before choosing one.
The control isolates one factor and the observable separates the
predictions. Permit a negative answer. Reuse verified passages and
batch independent missing facts without imposing a tool limit.
Within Discovery exploration, after reserved original passages and
layer representatives, prefer up to three distinct topical, supported
entity descriptions to repeated path labels for method questions.
Retain all expansion candidates and mark promoted descriptions derived.
Do not infer a causal direction from the traversal order.

The sidebar restricts source searches to relevant documents. Stored
conversations, runtime records and settings are excluded even when the
reader authorizes direct source lookup with automatic retrieval off. This
does not discard messages in the active thread. The native Codex launch
adds filesystem restrictions for private history independent of the model's
instructions. User-authorized collection notes remain searchable.
Use only supplied line ranges. Other providers and independently configured tool servers
have their own access controls.

In deep modes a verified `pdf_excerpt` supplies original text for its
displayed passage only. A reference label and indexed page suffice for a
plain citation. Use a supplied link when available. Use working-note paths
and line ranges for observations. Avoid a second lookup just to reconstruct
a link. Continue checking missing material, conflicts and prior hypotheses.

In a Korean question asking for the reason behind a method, requesting
page numbers for the answer does not select a page. A standalone trailing
page-number formatting phrase in the derived English terms may be ignored
for topic proof and scope when the original explicitly requests it. Keep
actual page constraints in both word orders, quoted phrases, exclusions and bibliographic
lookups on the ordinary path. Retain the complete query for retrieval.

For unconstrained Korean Search, recognize compound particles when finding
Markdown sections. If no ranked or recovered display is available, try at
most 18 additional source candidates using exact English terms from a small
local technical glossary. Require three distinct concepts, at least two
in the paragraph itself. A section heading may provide the third but cannot
increase the allowed size of a derivation. Count bilingual repetitions once.
Count whole English words in the prose and heading. An attached Korean
particle is allowed. Parts of identifiers such as `vector_count` and
`rotation2` cannot supply glossary concepts.
Require a unique best section and the usual current-source, policy, code
and group checks. Keep the first ranked result and record these additions in
`translated_section_items` while query derivation stays unset.

When Search independently finds a paragraph in a moved Markdown note,
check the move only on a mismatch between the span and source paths.
The workspace must permit both locations before reading the file.
Require the former file to be absent and the current registration,
file hash, passage content and section identity to match uniquely.
Use verified current locators on the recovered group. Keep the original
workspace filter and graph authorization unchanged.

During a graph refresh, a context fetch may retry its final SQLite trace write twice on a busy writer. Reuse the trace ID and assembled evidence. Never repeat model calls or drop a failed trace silently. Propagate other errors and exhausted retries.

**Repeated PDF hydration.** While a worker rematerializes search after each source, it may reuse up to eight PDF span indexes in memory. Resolve and check the current target and fingerprint its bytes before reuse. Verify the same target and contents after parsing. An unavailable or changed document cannot be hydrated from an earlier cache entry. Markdown stays uncached. Fresh sidebar processes can read one replaceable text map per PDF source in the vault’s machine-local PDF cache. Require the active reference, raw bytes, parser versions, map integrity and span hashes to match. Treat corrupt or unreadable files as misses. Write complete files atomically. This is disposable derived data.

**Long source compilation (v0.85.0).** Keep first-occurrence identity
when registering repeated spans. Batch SQLite work for registration and
stage validation. No provider runs under that write lock. On a final
malformed graph response with several units and separate valid evidence,
try one deterministic split. Reuse validated results by exact input hash,
scope relation endpoints to their producing batch, and publish only the
complete graph. Refusals, transport failures, invalid evidence and further
parse errors remain visible failures. A retry can reuse the valid child.
Only prior authoritative rows are eligible for stable reuse or omission
carry in a fresh staged compile. A missing span on an inactive discarded
unit remains a lint finding without blocking a sound generation. This
exception does not cover missing owners, retired claims, live claims or
other audit findings.
DB-only publication excludes discarded work and preserves resumable
extractions. Each extracted entity and relation needs its own citation.
A shared span does not transfer a relation to claims in another batch.
New Markdown parsing excludes fenced code from equation segmentation.
A future compile may therefore refresh an affected batch. Old indexes
retain a same-section code check. Never discard an answering paragraph
merely because its equation was also selected.

This document represents the most concrete layer (`spec`) of the documentation hierarchy (`philosophy` -> `guides` -> `spec`). It is the absolute behavior source of truth. It defines how the backend, plugin, MCP tools, and workspace agents interact. Schema details live in `docs/specs/curator_schema/SCHEMA.md`.

Popover bibliography recovery (v0.82.8): capture a document-bound reader from
the same content leaf as the selection before awaiting page retrieval. Native
PDF requests use the captured absolute file path and backend page count; a
partially rendered DOM does not define the document's end. Source evidence for
an immediately following bibliography question remains bound to that document.
Re-resolve from prior user intent, never treat a prior assistant answer as proof
of a fetched page. The prompt identifies actual received pages and scopes any
truncation marker to its source block. Retrieval is required before reporting
that requested reference content could not be obtained.

Obsidian CLI usage (v0.82.11). Streaming and completion read Gemini and Codex terminal usage once per invocation, falling back to progress only for missing fields. Explicit zero is authoritative. Track cache reads and thinking separately. No saved counter rewrite.

Obsidian input reuse (v0.82.11). A plain request to enumerate open documents
can be answered locally from included ready tabs and recorded as an ordinary
exchange. Include a ready hidden tab with an enabled whole pin by source and page identity, regardless of its title. This inventory does not expand automatic model context. Writing-status judgments, filters, explicit one-off attachments and
mixed asks use the regular path. Hiding a full pin suppresses its matching
automatic tab at capture. Reuse identical retained PDF and pinned evidence
only within the request. Preserve revision, source, page and clipping identity.
Historical long identical plain assistant replies can refer to an earlier
complete copy. Retain all user turns, edits and full saved replies. Popup
source resolution and recency follow the plugin specification.

Implementation plans under `.agents/plans/` are transient and strictly subordinate to this document. If a plan conflicts with this behavior contract, update the plan or bring the conflict back to review before coding.

Sections 1-22 below define the behavior contract. The system uses DB-native search, query expansion, chunk vectors, RRF, configured reranking, and durable query traces. Historical behavior definitions are tracked via git history.

The current path is the only supported behavior contract. It has no
prompt-function wrappers, legacy-query fallback path, `curate.yml`
persona-to-KRS auto-mapping, or external search runtime fallback.

## 1. System Goal

v0.2.2 changes Incurator from a blocking eager DAG compiler into a two-track
RAG/DAG system:

1. **Immediate reading path**: create or expose structural L1 context quickly so
   an agent can answer sidebar-style document questions right after a PDF or
   markdown file is opened or registered.
2. **Complete compilation path**: extract L2 Atoms, cluster L3 Concepts, and
   synthesize shared L4 Synthesis asynchronously so the long-running DAG compiler does
   not block the client UI.

The target user experience is comparable to an "Ask Gemini sidebar" reading a
PDF, while preserving Incurator's durable L1-L4 knowledge graph.

## 2. Authority Boundaries

### 2.1 Backend Authority

The Incurator backend owns:

- repo-cache `state.sqlite`
- source registration and content hashes
- Reference Mode source identity and provenance
- L1-L4 derived inspection projections under `.curator/Collections/`
- `dag_edges`
- background ingest job queue
- shared cloud model catalogue
- MCP tools that mutate or query durable Incurator state

### 2.2 Plugin Authority

The Obsidian plugin owns:

- viewer state
- transient PDF.js extraction for open documents
- chat UI
- human approval prompts for import, reference registration, rebind, and promotion
- rendering progress/status/trace returned by backend tools or backend-owned
  shared status snapshots

The plugin must not mutate repo-cache `state.sqlite` or `.curator/Collections/`
directly. The only v0.2.2 exception is `.cache/config/devices.json`, which the
plugin may refresh on startup as sync-friendly device metadata. All durable DAG,
source registry, ingest, and backpropagation writes must go through backend code.
For read-only dashboard synchronization, the preferred boundary is a backend-owned
local JSON snapshot under repo-cache `runtime/`: the backend is the only writer,
and the plugin is a read-only consumer.

### 2.3 Workspace Agent Authority

Workspace agents may:

- read MCP tool results
- call `check_source_status`, `fetch_document_section`, `curator_query`, and
  `get_available_models`
- request promotion of generated knowledge through explicit tools

Workspace agents must not silently edit `03_Notes/`, `04_Resources/`, or
`.curator/` by filesystem writes.

### 2.4 Transport Module Ownership

The CLI, MCP server, and same-device plugin command layer are transport
adapters over shared backend services. Refactoring their Python module layout
must preserve these public import and runtime surfaces:

- `curator.cli` remains the `wiki` entrypoint and owns the root Typer `app`.
  Extracted command-group modules may define isolated sub-apps, but the root
  facade wires the CLI tree top-down with `app.add_typer()`.
- `curator.mcp_server.build_server()` remains the MCP construction entrypoint.
  Extracted MCP modules register tools through `register_*_tools(mcp)` functions
  that receive the dynamic FastMCP instance created by `build_server()`.
- `curator.plugin_api` remains the backend-local function API used by hidden
  `wiki plugin ...` commands and selected MCP handlers. It is not an HTTP API
  contract.

This ownership rule is architecture-only. It must not change command names,
option names, hidden-command visibility, MCP tool names/schemas, or plugin JSON
payloads.

## 3. Source Status And Adaptive Routing

When local viewer context is sufficient, the same-device Obsidian plugin answers
without waiting for backend status. When backend PDF context is needed, or when
an Add/status action explicitly requests it, the plugin computes the available
source identity and calls `wiki plugin source status ... --json`. External
workspace agents use the equivalent MCP `check_source_status` tool.

### 3.1 Unregistered Source

Expected behavior:

1. Backend returns `registered=false`.
2. Plugin may build an ephemeral L1 from PDF.js or viewer text.
3. Agent answers from local PDF.js/viewer context first. If local context is
   unavailable, a read-only backend PDF parse may provide ephemeral page/outline
   context without creating durable state.
4. Plugin shows an explicit "Add to Incurator" action.
5. Durable backend source registration only happens after human approval or an
   explicit tool call. For external PDFs, the default action is Reference Mode:
   the backend creates a lightweight markdown stub under `04_Resources/`, keeps
   the PDF in its original location, stores the stub relpath in `sources.relpath`,
   and stores portable identity only. Zotero-backed PDFs persist the effective
   attachment key as `logical_source_id=zotero:<key>` and resolve through the
   current device's Zotero DB. Generic external PDFs persist
   `@<root_key>/<relative-path>` in `sources.external_ref`; the absolute root is
   read from repo-local `.cache/config/config.yml`.
   Generated stubs must not embed absolute `target_path` values by default,
   because `04_Resources/` may synchronize across devices whose external PDF
   libraries use different local paths. For Zotero-backed PDFs, the stub must
   include portable Zotero identity such as `reference_kind: zotero`,
   `zotero_attachment_key`, `logical_source_id: zotero:<key>`, and a
   `zotero://open-pdf/library/items/<key>` link.
   PDF lookup acceleration must keep the same boundary: portable identity may
   live in the `04_Resources` stub, while page text caches, page-label caches,
   and per-device absolute path hints stay in backend-owned state/cache keyed by
   content hash or logical source identity. Synced stubs must not become a cache
   dump for extracted page text or local filesystem paths.

The backend must not create a source row from passive viewing alone. Provider
context assembly must never call source import/register as a side effect.

### 3.2 Registered, L1 Complete, L2/L3 Pending

Expected behavior:

1. Backend returns `registered=true`, `l1_complete=true`, and pending L2/L3 state.
2. Missing-local-context and `toc_id` requests use the registered durable L1 CTX
   projection. The response identifies `context_source=durable_l1_projection`.
   If that derived projection is missing, stale, or contains previews rather
   than exact source text, the backend may visibly degrade to a read-only
   original-source parse without mutating durable state.
3. `curator_query` may report that the document is not fully compiled yet if it
   requires L3 Concepts.
4. Background worker, **Incurator Dashboard > Jobs > Run queued**, or
   `wiki jobs run` continues L2/L3 extraction.

This is the normal fast path after plugin Add Source, or after CLI `wiki add`
followed by `wiki build`.

PDF viewer questions and durable PDF knowledge refinement are separate user
flows. Viewer questions should answer from local PDF/page/selection/crop context
without requiring ingestion. Purple PDF chips and Add-to-Incurator actions start
durable refinement by registering the source, producing instant L1, and queueing
L2/L3 jobs; they must not block until L2/L3 or L4 completes.

Adaptive routing is priority-based rather than a forced backend round trip:
explicit/local viewer context → registered durable L1 projection → read-only
ephemeral parse fallback. `curator_query` is an L3/workspace operation and must
not be presented as concept-grounded for a PDF-focused turn whose relevant
source is unregistered or L3-incomplete.

### 3.3 Registered, L3 Complete

Expected behavior:

1. Backend returns `l3_complete=true`.
2. Agent may use `curator_query` for concept-grounded answers.
3. The response should include trace/provenance sufficient for the plugin to show
   "Sources & Trace".

### 3.4 Missing Or Drifted Source

If a registered Reference Mode source cannot be resolved from its Zotero key or
portable `external_ref`, backend status reports drift. It never falls back to a
persisted absolute path. Generic-source rebind requires human approval; Zotero
path movement is resolved by Zotero DB without rewriting source identity.

Normal commands, including `wiki status`, do not inspect or convert retired
absolute-path source schemas. There is no `wiki paths` command. A device-local
DB from before the portable-reference contract is unsupported and must be
rebuilt from current source/sync state before running this release.

## 4. `wiki add` Behavior

Default v0.2.2 behavior:

```text
wiki add
  -> discover/register changed sources
  -> parse source structure
  -> write instant L1 CTX without LLM (always structural)
  -> set sources.context_id and l1_status='done'
  -> return
```

`wiki add` is the **registration + instant L1** command. It never requires an LLM
client and completes within seconds even when the LLM backend is offline.

Rules:

- `wiki add` must not require an LLM to complete.
- `wiki add` does **not** queue or run L2/L3 extraction. Use `wiki build` for that.
- L1 completion and full DAG compilation are different states. Status output must
  show layer statuses separately.

## 4.1 `wiki build` Behavior

`wiki build` triggers L2 (Atoms) and L3 (Concepts) extraction for sources whose
L1 is complete but L2/L3 are still pending. The global L3 stage automatically
attempts shared L4 Synthesis after community reports settle; L4 is not a manual
post-build step.

**L4 is attempted whether or not every report succeeded (v0.69.6).** It
synthesises over the reports that HAVE prose, and `corpus_dependency_hash` covers
that set — so when a pending report is later written, the hash changes and the
layer re-runs. A partial L3 therefore yields a partial-but-honest L4 that
completes itself.

Until v0.69.6 synthesis ran only when **zero** reports had failed. `l3_errors`
takes one entry per failed report prose, so across 417 reports and a provider
that refuses on capacity that list was never empty: `synthesis_nodes` had **no
row in the vault's entire history**, while `retrieval/materializer.py`,
`retrieval/evidence.py` and `context_service.py` all read that table. `l4_status`
likewise reports L4's own outcome, no longer inheriting `l3_errors`.

```text
wiki build [path]
  -> find sources with l1_status='done' and l2_status='pending'
  -> enqueue L2/L3 jobs to the background worker
  -> return immediately (default) or block until done (--wait)
```

Rules:

- `wiki build` uses the configured LLM client for high-quality extraction. If
  the LLM fails during L2 batch extraction, the backend may create low-confidence
  deterministic fallback Atoms from L1 `Atom Candidates` so the build remains
  searchable and provenance-preserving instead of leaving the source completely
  unusable.
- `wiki build --wait` runs L2/L3 synchronously before returning.
- L2 is `done` only when at least one authoritative verified serving unit exists
  for the source; an exception-free extraction with no serving unit is
  terminal `skipped`.
- Without `--wait`, jobs are queued to the persistent `ingest_jobs` table and
  processed by the MCP server's IngestWorker or `wiki jobs run`.
- Recovering a job left `running` by a crashed worker resets both the job to
  `queued` and its source `l2_status` to `pending`; status surfaces must not show
  a permanently running source after recovery. Recovery **must preserve the
  post-publish projection marker** in `layer_error`. A worker can die after its
  compiler generation is published but before the markdown/search projection
  lands, and the marker is what makes the retry recover the published generation
  instead of recompiling it; clearing it during recovery silently re-runs the
  whole LLM extraction against work that was already committed. Any other
  `layer_error` value is stale human error text and is cleared as before.
- After global L3 completes, sources whose L2 is done must receive a terminal
  `l3_status`: `done` only when a live community report is grounded in that
  source's spans, `skipped` when no eligible L3 output exists, or `error` when
  community/report construction itself failed. Returning without an exception is
  not sufficient for L3 completion.
- **L3 and L4 failures are distinct and must not be conflated.** A synthesis
  (L4) failure does not make `l3_status` `error` — clustering and report
  construction may have succeeded completely. Only a failure in L3's own work
  sets `l3_status='error'`.
- **`skipped` never means "failed".** It means the source contributed nothing to
  that layer, which is an ordinary non-failing outcome. A layer that was
  attempted and raised is `error`. Recording an attempted-and-failed layer as
  `skipped` makes a broken build indistinguishable from an empty one.
- `layer_error` is a single column shared by all four layers, so a build that
  fails at more than one layer composes **one** layer-tagged message
  (`"l3: … ; l4: …"`) and writes it once. A per-layer status write must not
  overwrite a message another layer already recorded. The L4 text may claim
  synthesis was "not attempted" only when that is true — i.e. when L3 failed
  first and gated it.
- Community-report provenance lookups used by global L3 and projection re-emit
  must query span ids in batches of at most 900 parameters, remaining below
  SQLite's common 999-variable limit even for reports grounded in thousands of
  spans.
- Sources whose L2 is done must also receive a terminal `l4_status`: `done` only
  when current shared synthesis nodes are grounded in L3 reports that cite that
  source's spans, `skipped` when that source has no eligible L4 contribution, or
  `error` when report/synthesis generation fails. They must not remain
  indefinitely `pending` after a completed build.
- After processing, `wiki jobs run` (which `wiki build` spawns as a detached
  background daemon) **always refreshes the DB-native search index with
  embeddings** (`search.update_index(..., embed=True)`), **even when the queue was
  already empty**. This is required so a vault whose L2/L3 finished but whose
  vector embeddings never completed (interrupted daemon, or FTS-only `wiki add`)
  has an automatic path back to vector search instead of staying FTS5-only until
  a manual `wiki reindex --embed`. The embed refresh is idempotent: `update_index`
  fingerprints chunk input/dependency hashes, so already-current embeddings are
  not recomputed. The fast reuse path still validates that the currently
  configured embedding identity is available; otherwise it degrades explicitly to
  FTS5-only instead of reporting stale vectors as ready. `wiki build --wait`
  performs the same embed refresh inline.
- The `wiki build --wait` embed refresh runs **unconditionally** — it is no
  longer gated on `atoms_created or atoms_updated`. A `--wait` build that finds
  no pending sources (the global-L3 path) and a build that produces zero atom
  changes both still call the embedding-enabled native index refresh. Only the
  change-dependent side effects (persona reinforcement, sync-report
  invalidation) remain gated on real L2/L3 changes.

## 4.1.1 Vault File Moves And Deletes

A registered source's vault-relative path is denormalized into three places —
`sources.relpath`, the copy on every `source_spans` row, and
`search_documents.projection_path` — and all three move together or none do.

- **A move preserves everything except the location.** The file's content did
  not change, so relocation keeps `content_hash`, every layer status,
  `context_id`, `logical_source_id`, `is_reference`, and the entire derived
  L1–L4 closure. Nothing is recompiled and no knowledge is discarded.
- **`sync_key` is identity, not location, and never changes on a move.** It is
  minted once by the insert trigger and thereafter matched only by equality;
  nothing reverses it back into a path. Rewriting it would make a peer replica
  see a delete plus an insert instead of one moved row, manufacturing exactly
  the divergence sync convergence exists to prevent.
- **Reference-Mode stubs relocate freely.** `logical_source_id` (`zotero:KEY`)
  identifies the *document*; `relpath` is only where the vault-side stub sits.
  This is distinct from `rebind_source`, which re-points the EXTERNAL file and
  therefore refuses Zotero-managed sources — Zotero owns the PDF path, not the
  stub's folder.
- **A delete MARKS the source and preserves its knowledge.** Removing a file
  records `error_reason='file_missing'` and retires nothing. An accidental
  delete, or a file moved out of the vault and back, must not silently destroy
  extracted knowledge. `wiki source rm` remains the only path that retires a
  dependency closure, and it stays explicit and user-driven.
- **The mark must be observable.** `wiki lint` reports every registered source
  whose file is absent, whether or not the delete was recorded, and states the
  three available remedies (restore, re-register, retire). The finding is never
  auto-fixable: restore-versus-retire is the user's decision.
- **Path comparison is normalization-insensitive.** macOS stores filenames
  decomposed while the database stores them precomposed; a source is not
  "missing" because the two spellings differ byte-wise.

## 4.2 Source Management Commands

`wiki source rm <id>` removes backend tracking and generated derived records for
a source. It must keep the original source file by default. Deleting a file is a
separate destructive action that requires `--delete-file`, and even then only
vault raw/source directories may be unlinked.

`wiki source retry [id]` must consider both aggregate source failures
(`sources.status='error'`) and layer-scoped failures (`l1_status` through
`l4_status` or `layer_error`). L1-layer errors rerun L1 generation; L2/L3/L4
layer errors rerun the build path after resetting the failed downstream layer
state to pending.

## 4.3 `wiki update` Behavior

`wiki update` is the one-shot ingest pipeline. It runs the full sequence
**synchronously** so the vault is fully current when the command returns:

```text
wiki update [--force] [--no-sync]
  -> add  (discover + register + instant L1; no LLM)
  -> build --wait  (L2/L3 extraction + unconditional embed refresh)
  -> sync  (deductive verification + routing rebuild; skipped with --no-sync)
```

Rules:

- `wiki update` orchestrates the existing `add` / `build` / `sync` behaviors;
  it adds no new ingest logic. `add` and `build` run with verification deferred,
  and a single `sync` runs at the end (non-interactively).
- `--force` rebuilds existing L1/L2/L3; `--no-sync` skips the final verification.
- The granular `wiki add` / `wiki build` / `wiki reindex` / `wiki sync` commands
  remain for fine-grained control; `wiki update` is the recommended common path.
- The `jobs` command group (`wiki jobs run/list/cancel/rerun`) stays functional
  for the background worker and the Obsidian dashboard but is **hidden** from
  `wiki --help`, because the synchronous `update`/`build --wait` path drains the
  queue without a manual `jobs run`.

### MCP Tool Mapping

| CLI command | MCP tool |
|---|---|
| `wiki add` | `curator_register_source` |
| `wiki add` with no path | `curator_add_all` |
| `wiki build` | `curator_build_source` |
| `wiki build` for pending sources | `curator_build_all` |
| (legacy) | `curator_ingest_source` (deprecated — calls register + build internally) |

`curator_register_source` returns `warnings` on successful registration. If the
best-effort post-registration search refresh cannot run because the index or
database is temporarily unavailable, the MCP tool must keep the L1 registration
successful and report the skipped refresh in `warnings`; unexpected refresh
exceptions remain visible as tool failures.

For synchronous `curator_build_source`, an absent per-source ingest result is a
failure rather than a successful empty build. After a successful build, and
after `curator_add_knowledge` has durably written a Wiki page, a failed
best-effort search refresh is returned in `warnings` without rolling back the
completed primary operation.

## 5. Instant L1 Generation

The backend parser must generate a CTX with:

- source hash
- content hash
- ToC entries when available
- PDF page provenance when available
- stable section markers
- an English `## Source Guide` with section/page previews for immediate search
  and MCP recall
- `## 2. Atom Candidates` compatible with L2 extraction
- `## Source Sections` preserving text recall inline for small/medium sources,
  or preserving section markers/previews with on-demand raw-source fetch for
  large sources
- Generated CTX projections must not introduce lint-visible source-derived
  parser heading wikilinks such as `[[Paper#Section]]`. If a parser emits these
  links in generated CTX titles, previews, atom-candidate scaffolding, or source
  section projection text, the projection writer must convert them to plain text
  while leaving the original source file untouched.

Parser priority:

1. PDF: PyMuPDF outline/ToC when available, with page fallback.
2. Markdown/text: markdown heading structure.

When an L1 CTX has `source_text_policy: on_demand`, L2 extraction must hydrate
the extraction body from the original source file before calling the LLM. The
compact L1 previews are useful retrieval hints, but they are not enough evidence
for Atom extraction.
3. HTML: heading structure from parser output when available, otherwise text fallback.
4. Other supported formats: one document section if no better structure exists.

The backend must not use plugin ephemeral payloads to write durable CTX pages.
Durable CTX pages are generated from backend-accessible source files.

## 6. Background L2/L3 Orchestration

Heavy extraction is queued in `ingest_jobs`.

Workers:

- MCP server may run an embedded background worker.
- CLI users may run `wiki jobs run`.
- CLI users may cancel a queued job with `wiki jobs cancel <id>` before a worker
  claims it.
- CLI users may requeue a completed, failed, or cancelled job with
  `wiki jobs rerun <id>`. Running the same command for an already queued job is
  an idempotent success/no-op; running jobs remain non-rerunnable while a worker
  owns them.
- Both consume the same persistent queue.

Job behavior:

- Queued jobs must survive process restart.
- Claiming a job is an explicit `BEGIN IMMEDIATE` transition, so **a state DB
  connection must be handed to its caller outside any transaction**. Schema
  installation and the `schema_version` stamp are committed by the connection
  helper before the caller receives the connection, never left open across the
  handover. A connection opened mid-transaction makes the claim illegal
  (`cannot start a transaction within a transaction`), and because the raise
  also discards the uncommitted stamp, the next claim fails identically — the
  failure repeats forever rather than clearing. A claim must therefore succeed
  against a state DB that no other command has initialised.
- Running jobs should publish phase/progress in `ingest_jobs` and `job_events`.
- Failed jobs should mark the relevant layer status as `error` and record
  `layer_error`.
- Cancelled jobs stay terminal until explicitly requeued. A running job is not
  cancelled by the foreground command because a worker may already own it.
- Retrying must not duplicate already valid CTX pages unless source content changed
  or the user forces regeneration.

Sub-agent model:

- L1 sub-agent is structural and parser-first.
- L2 sub-agent extracts Atoms section-by-section or batch-by-batch. When a CTX
  exceeds one section-aware batch and the client can be cloned safely, batches may
  run in parallel with independent client instances. Batch size must respect the
  active LLM client's `optimal_chunk_chars` cap, whether the client exposes that
  budget as a property or as a method, bounded by the system maximum, so
  CLI-backed models are not given oversized extraction prompts. A client's
  reported budget is taken as given and is never raised to a floor — a small
  budget is a legitimate report from a small-context local model, and
  substituting a larger default would overflow the very context the cap exists
  to protect. **Every size derived from that budget by subtraction must instead
  floor its own arithmetic**: a span subdivided because it exceeds the budget is
  subdivided at a positive minimum chunk size, and a statement truncated to fit
  the budget is truncated at a positive minimum length. A non-positive chunk
  size is a programming error and must fail loudly at the chunker, never
  degrade into one chunk per character — that degradation turns a single bad
  configuration value into thousands of model calls, spending instead of
  failing. Codex CLI is
  clone-safe for independent batch calls and uses a conservative chunk budget so
  large PDFs do not enter one long `codex exec` request. If a large-source L2
  batch fails prompt validation after the prompt runner's repair retry, the L2
  extractor must retry that batch as smaller provenance-preserving sub-batches
  before marking the source L2 layer failed.
- L3 sub-agent clusters Atoms into Concepts. It should prefer the configured
  local embedding provider when available (for v0.3.2 search this defaults to
  llama-cpp Qwen3 embedding; Ollama and sentence-transformers/sklearn remain
  valid fallback profiles) and use the LLM clustering-plan call only as a fallback. Concept
  plans must be filtered to real L2 Atom files from the active build before
  Concept pages and `dag_edges` are written, preventing hallucinated or stale
  Atom IDs from entering evidence traversal.
- The orchestrator owns ordering, retries, progress, and downstream invalidation.

### 6.1 LLM Resiliency and Extraction Fallbacks

Batch Atom extraction (`_extract_atoms_from_chunk`) relies on the LLM adhering to a strict JSON array schema. To prevent silent failures when using lightweight or unreliable models:

1. **Self-Correction Loop**: If the LLM generates malformed JSON, the orchestrator catches the `JSONDecodeError` (via `LLMError`) and automatically resubmits the request to the LLM up to 2 times, appending the exact error message to prompt self-correction.
2. **Recursive Batch Narrowing**: If an L2 knowledge-unit batch still fails
   validation after the prompt runner's repair retry, the extractor retries it
   as smaller batches while preserving the original source-span ids. Multi-span
   batches split by approximate character weight; a single very large span may
   split into overlapping text slices that still cite the same source span.
   Successfully validated retry slices are persisted with their batch (item 3),
   not held in memory to the end of the source. If a top-level L2 batch returns
   an unrecoverable error,
   the extractor stops immediately instead of running later batches whose output
   cannot be published.
3. **No Partial L2 Publish**: no newly extracted unit becomes authoritative
   until every batch, including retry slices, validates and the generation is
   published. If any slice remains invalid, the source L2 layer is marked
   `error` with failed batch/span/trace context and nothing from that run is
   published. Retired generation-less rows remain audit history.

   **Persistence is per batch; publication is atomic (v0.62.0).** Extraction no
   longer holds every batch in memory until the end. Each batch's knowledge
   units and claim supports are written as the batch validates, with
   `generation_id` left NULL. NULL is what makes them non-authoritative — it is
   the same marker the compiler already used for in-flight rows, and
   `compile.py` stamps the staged `GEN-` onto the returned unit ids as its first
   act after extraction returns, before the publish gate, reconciliation, graph
   persistence, or the atomic flip. The publish contract above is therefore
   unchanged: a durable partial is *stored*, never *served*.

   Before v0.62.0 an interrupted extraction discarded every completed batch. The
   measured cost of that: a 673-page source completed all 277 batches twice and
   lost both at the publish step, ~86 minutes of provider work per attempt at a
   median batch latency of 18.6 s.

4. **Resumable L2 Extraction (v0.62.0)**: a re-run must not re-pay for batches a
   previous run already completed.

   **Batch identity is `prompt_runs.input_hash`** — the SHA-256 of the fully
   rendered system+user messages. It covers the batch text, the span ids cited
   in it, and the prompt template itself, so no separate configuration key
   exists or is needed: a template edit changes the hash by construction.

   **Skip predicate.** Before issuing a batch, the extractor renders it and
   looks for a prior run of the same source with `input_hash` equal,
   `prompt_id@prompt_version` equal to the active `PROMPT_CONTRACT_VERSION`,
   `curate_spec_hash` equal to the current spec hash, `validator_status` in
   (`ok`, `repaired`),
   and whose knowledge units are still present with `generation_id IS NULL AND
   retired_at IS NULL`. On a match the LLM call is skipped and those unit ids are
   adopted. The predicate is evaluated at **every** recursion level of batch
   narrowing, not only at the top-level batch, so a batch that previously
   succeeded only as split sub-batches is also not re-paid.

   **Return value.** A resumed extraction returns the union of adopted and newly
   persisted unit ids, accumulated in the extraction loop. It must never derive
   its result by querying "the staged units for this source": that set filters
   `generation_id IS NULL` and is empty after a successful publish, so a resumed
   run would attribute zero units to a fresh generation and retire the source's
   entire authoritative unit set under §26.3.

   **Discard is conditional, not unconditional.** A fresh extraction still
   removes generation-less rows left by older runs — those were never
   authoritative and must not reach the new publish gate — but it keeps exactly
   the rows the skip predicate can adopt. Rows whose prompt run does not match
   the active contract or `curate_spec_hash`, and rows citing spans that no
   longer exist, are deleted; claim supports are deleted before their units.

   **A failed staged compile releases its extraction instead of deleting it.**
   Until v0.62.0 any staged-compile failure ran a copy-on-stage discard that
   DELETED the generation's `knowledge_units` and their `claim_supports`. That
   is what made per-batch persistence worthless in the case it exists for:
   measured live, a 673-page source completed all 277 extraction batches
   (81.5 minutes, every prompt run `ok`), the staged compile hit a 429, and the
   handler removed every row the extraction had just written.

   The handler now sets `generation_id = NULL` on those rows and leaves their
   claim supports attached. Nothing becomes servable — NULL is not an
   authoritative generation — and the rows are exactly what the skip predicate
   adopts on the next run. The rows it touches are only that run's extraction
   output: the post-extraction stamp is the sole writer of the staged
   `generation_id` outside the publish transaction, and `reconcile_source`'s
   carry-forward runs inside that transaction and rolls back first, so a
   previously authoritative unit can never be un-published here.

   Released rows do not accumulate: the next extraction for the source either
   adopts them or deletes them by conditional discard, and any that survive to
   the next successful publish are retired by the prior-generation retirement,
   which already covers `generation_id IS NULL`.

   **Resume is bounded by span identity.** The rendered prompt carries span ids,
   so an L1 re-run that mints new ids invalidates every batch, and a source whose
   spans changed re-runs in full. This is all-or-nothing against L1 by design:
   measured on a real source, 99.7% span overlap still shared only 21.7% of
   batch hashes, because one changed span shifts the packer and invalidates every
   batch after it. An already-published source is likewise never resumed — its
   units carry a `generation_id` and fail the predicate.

   **Resumable graph extraction (v0.63.0).** The same defect one layer up.
   Graph extraction batches a source's knowledge units and **every batch must
   succeed** for the generation to publish, yet results were held in memory until
   the publish gate — so any capacity deferral discarded the whole run. Measured
   on the reference vault, the largest source completes **at most ~3 usable
   batches per capacity window**; it could never converge.

   **Staged, not upserted.** Each validated batch is written to
   `graph_batch_results` (SCHEMA §11.13), keyed `(source_id, input_hash)` on the
   same rendered-prompt digest L2 uses. Rows are replayed through
   `persist_graph_data` inside the publish transaction and deleted in that same
   transaction. **Copy-on-stage is unchanged**: nothing reaches `graph_entities`
   or `graph_relations` before the gate. Staging into those tables is not an
   option — `graph_entities` is globally deduplicated under
   `UNIQUE(canonical_name, entity_type)`, so a staged entity whose name already
   exists would have to UPDATE a row another source published.

   **Transaction rules are asymmetric, deliberately.** The staging write takes no
   caller connection: joining the compile's transaction would roll the row back
   with the failure it exists to survive. The delete does take one, and must —
   semantically it has to disappear exactly when the generation becomes
   authoritative, and mechanically the publish transaction holds the write lock.

   **Only validated results are cacheable.** A refusal or a validation failure is
   never staged, so a poisoned batch cannot be replayed forever by construction.
   For the narrower case of a batch that validates but extracts nonsense,
   `wiki source clear-graph-cache <id>` drops a source's staged batches;
   re-ingesting does not, because `--force` re-adopts the same unit rows and the
   hashes are unchanged.

   **A cache miss is correct; a silent one is the defect.** Batch boundaries are
   cut at the client's `optimal_chunk_chars`, so a provider failover resizes every
   batch and misses every key — a legitimate full re-pay that looks exactly like
   a run with no cache. Every run therefore logs `reused N/M, extracted K`, and a
   run that matches nothing while staged rows exist says so explicitly.

   **Unit order must be deterministic.** `list_generation_units` orders by
   `(created_at, id)`. `created_at` has one-second granularity and L2 inserts a
   whole batch inside one second — measured, **all 5,358 units of the reference
   source sit in tie groups**. Without the tiebreaker, tied rows are ordered by
   SQLite's sorter rather than by the query; a reorder moves every batch boundary
   and misses every cached batch from the first divergence onward.
5. **Closed Prompt Traces on Provider Exceptions**: Once a prompt run row is
   opened, any provider exception, timeout, capacity error, or repair-call
   exception must close that `PTR-` as `validator_status='failed'` with the
   exception class/message in `validator_errors`. L2 must not leave active
   `pending` prompt traces for failed provider calls.
6. **Deterministic L1-Candidate Fallback**: If batch extraction ultimately
   fails with an `LLMError`, the orchestrator may create low-confidence L2 Atoms
   directly from the English L1 `Atom Candidates` and `Source Guide` provenance.
   These fallback Atoms must include the closest section id/page when available
   and must use low confidence so later LLM-backed retries or human review can
   supersede them.
7. **Deterministic L3 Fallback Concepts**: If L3 clustering or L3 Concept
   drafting fails after L2 Atoms exist, the build may create low-confidence
   deterministic fallback Concepts that group related Atoms by source context.
   This keeps L3 coverage and provenance available while clearly marking the
   Concept as needing later LLM or human review.
8. **Legacy Sequential Fallback**: Older extraction paths may still attempt
   candidate-by-candidate LLM calls, but they must not be the only resilience
   mechanism for provider failures because they multiply the same failing LLM
   dependency.

L2 knowledge-unit extraction has an additional language contract: generated
fields (`canonical_name`, `statement`, and the ATM projection title/body derived
from them) must be English. Raw source spans may remain Korean or any other
source language. Non-English generated L2 output fails validation and triggers
the prompt runner's capped repair retry and recursive batch narrowing where
applicable; repeated failure marks the source L2 layer as `error` and publishes
no new ATM projection.

## 7. Section-Aware Extraction

L2 extraction should split CTX body by `<!-- section:... -->` markers.

Rules:

- Split at section boundaries when possible.
- Do not split unmarked text arbitrarily unless the implementation has a
  provenance-preserving fallback.
- Each extracted Atom should include `source_section_id`, `source_section_title`,
  and `source_page` when available.
- Extraction should preserve recall first, then deduplicate exact or near-exact
  Atoms at controlled stages.

## 7.1 Embedding-Based L3 Clustering

v0.2.2 includes embedding-first L3 clustering.

Rules:

- If embeddings are available, L3 clustering should not call an LLM to decide
  Atom group membership.
- The configured local embedding provider is preferred; Ollama local embeddings
  remain a valid fallback profile when an Ollama host is active.
- `sentence-transformers`/`scikit-learn` may be used as local CPU fallback.
- If no embedding path is available, the legacy LLM clustering planner remains
  valid.
- Concept page drafting may still use an LLM after clusters have been chosen.

## 8. Incremental Sync And Backprop

Default `wiki sync` behavior is incremental:

```text
wiki sync
  -> scan generated page hashes
  -> identify changed nodes
  -> expand downstream through dag_edges
  -> invalidate affected caches/jobs
  -> rebuild routing tables/report
```

Rules:

- `wiki sync --full` performs full structural/logical verification.
- `wiki sync --backward` is disabled; reviewed corrections use
  `curator_propose_correction` and a separate approved follow-up workflow.
- Hash-only incremental sync must be fast on unchanged DAGs.
- Human-verified `02_Wiki/` promotions are protected from automatic destructive rewrite.
- `dag_edges` is the preferred downstream expansion index.
- MCP `curator_update_node` is disabled and must never overwrite a generated
  node. It returns a non-mutating error directing clients to
  `curator_propose_correction` or an explicit promotion tool.
- `curator_propose_correction` classifies the proposal, identifies affected
  generated nodes, and returns a recommended action. It does not directly patch
  generated nodes or source truth. Ambiguous or derived changes remain
  reviewable candidates until an explicit follow-up action is approved.

## 9. Sessionless Query Behavior (frozen Exhibitions removed)

`curator_query(question, workspace_path)` is the MCP entry point for sidebar-style
answers; `curator_fetch_context(question, workspace_path)` is the evidence-only
surface for reasoning agents; `wiki query` is the CLI surface. All are
**sessionless**: they return an answer (or evidence pack) plus a `QTR-` trace and
write **no** vault file. The v0.2.x query-generated/ephemeral Exhibition and its
answer-cache are removed (§15, SCHEMA §5/§15).

Expected behavior:

1. Resolve `workspace_id` from the active workspace basename when a workspace path
   is available, else `default`. A plain chat turn whose active note is **not**
   inside a workspace folder (no ancestor `curate.yml`) MUST resolve to `default`;
   the plugin must not bind an arbitrary workspace (e.g. the first `curate.yml`
   found in the vault) to a conversational chat.
2. If L3 Concepts do not exist yet, return `ok=true`, `fallback="l3_incomplete"`,
   `answer=""`, raw fallback hits when available, and `trace.l3_complete=false`.
3. Run the QueryOrchestrator: choose a route (local/global/explore/source-section),
   build the curated evidence pack (the dynamic Curation lens over L1–L4 incl. the
   shared Synthesis layer), and — for `curator_query`/`wiki query` — synthesize an
   answer. `curator_fetch_context` returns the evidence pack without synthesis.
4. Return answer/evidence plus trace. No Exhibition is created or cached.
5. If synthesis raises an expected provider `LLMError`, return a failed query
   result using the existing `error` field. Preserve the root `QTR-`, every
   recoverable linked `PTR-`, the selected evidence/provenance, and warnings;
   append a `synthesis_status=failed` child action to the QTR. Do not convert
   unexpected runtime or database exceptions into provider failures.

Non-streaming provider success requires a zero process/HTTP result and non-blank
text. A blank primary response or any `LLMError` uses the configured fallback;
if every configured provider fails, the terminal error must retain the bounded,
provider-labelled attempt order and chain the final cause. A non-zero Codex CLI
process is always a failure even when it leaves a valid-looking output file.

Surface behavior uses that same failed result without adding a new public error
schema: `wiki query` prints a concise message without a traceback and exits 1;
MCP and `wiki plugin query` return the existing-field query envelope; the hidden
plugin command prints exactly one JSON object and then exits 1. Successful CLI
queries print the synthesized answer and exit 0.

Synthesized answers must cite the **original source documents outside `.curator/`**,
not only the hidden DAG node. For each retrieved hit, the synthesis prompt resolves
the forward provenance trace `hit.source_span_ids → source_spans.source_id →
sources.relpath` (via `db.sources_for_spans`) and surfaces every distinct source
document as a resolvable wikilink (`[[04_Resources/…]]`, `.md` suffix stripped,
other extensions kept). High-level abstraction hits (concepts, synthesis nodes,
community reports) aggregate spans from one or MORE sources, so the trace returns
ALL distinct origin documents — not just the first. The model is instructed to
cite that source-document link alongside the curator-node link wherever a claim
derives from a hit that lists `Source document(s)`. When a hit has no resolvable
source span, the answer falls back to the curator-node citation only.

The Obsidian sidechat uses `wiki plugin context fetch` (JSON) for ordinary
workspace/domain questions; it must not wait for an external MCP server. The
provider is grounded with the returned evidence pack, not a backend synthesized
answer. `wiki plugin query` remains available only for explicit backend
synthesis. If the latest turn is centered on selected Markdown, a line-range
edit, a PDF page reference, or a selected PDF/image crop, sidechat treats that
selected context as primary.

For explicit whole Markdown analysis, read the entire requested included
snapshot in one call or in ordered sections followed by synthesis. The
sidebar keeps fitting history intact. If replay overflows, analyze the
older dialogue in order for that question while keeping recent turns as
space permits. Never delete older messages to make the prompt fit.
Intermediate evidence is temporary. Show progress, respect cancellation
and surface incomplete reads. Multiple passes can increase provider cost.

On an ordinary reading turn, long Markdown files share the remaining sidebar input
allowance. The plugin finds passages in the captured text using the question
and selection, including when automatic Knowledge is off. This requires no
vault indexing. Omissions are marked in the provider copy. Stored dialogue,
editable ranges and explicit heading resolution retain their original sources.
For reading context only, a short unique quote that moved by one line in
the same buffer can still locate the surrounding passage.
On a short referential follow-up, a matching Markdown source can use the
preceding user question to locate evidence. A fresh subject or selection
takes priority. Query-matched search excerpts retain their original source
identifiers. Historical attachments never trigger a lookup in another
document. Quick Query keeps its selection, workspace and source together.


Every Obsidian sidechat provider shares one grounded vault-link contract. When
the prompt already contains the exact vault-relative path of an existing target
from included open/pinned context, a usable ContextService locator, or a
provider tool result, the final answer should cite it as an Obsidian wikilink.
Markdown targets omit `.md`; other suffixes remain intact; a known heading or
block anchor is preserved, with an explicit block id taking precedence. The
provider must never guess a vault path or convert uncertain plain-text page
names into links. The plugin does not inject a whole-vault filename inventory
and does not post-process arbitrary answer prose into links. Included
vault-relative Markdown/PDF context and usable ContextService locators expose a
completed `vault_link_target` literal for providers to copy; absolute, external,
unsupported, degraded, or source-kind/suffix-mismatched paths do not.

For PDF-focused turns, either a selected phrase or the latest user request may
itself be a pointer (`Section A4.2`, `p580`, `Figure 19.1`, `Eq. (19.6)`,
`수식 (10)`, etc.). That pointer changes the target of the turn: the system
should resolve the referenced section/page/object from the PDF outline and local
page/window text, inject the resolved target context ahead of generic page
background, and answer about the referenced target. When an exact equation
label from the latest request is just outside the loaded window, sidechat may
fetch only a small ordered set of adjacent pages through the existing read-only
PDF context boundary (`page_num=<candidate>`, `radius=0`), checking the next page
first and stopping at the first exact label match. Exhausting that bounded scan
without an exact label MUST leave the pointer unresolved; a loose same-number
BM25 hit MUST NOT be serialized as resolved evidence. Automatic resolution of a
latest-request pointer MUST be scoped to the active PDF document or an explicit
primary PDF context reference whose canonical document identity matches the
candidate tab. Visibility, pinning as background, or prompt inclusion alone does
not make a PDF the focus of a Markdown turn. This targeted fetch must not
register the PDF or grant the provider native access to an external PDF path. If
the pointer is detected but cannot be resolved, the answer must say so instead
of silently explaining the visible page or inventing external knowledge.
Printed page references should use the PDF's native PageLabels map when
available instead of assuming printed page `N` equals physical page `N`.

Trace must include:

- matched concept IDs and `synthesis_node_ids` / `community_report_ids`
- source IDs or paths; section/page provenance when available
- `trace_id` (`QTR-`) and `route`
- latency or timing fields when practical

Durable human artifacts come only from an explicit promotion of an **insight
candidate** to `02_Wiki/` (`curator_promote_insight`), after user approval.

Rules:

- Generated answers/insights are not automatically human truth.
- Promotion writes only `02_Wiki/`; it must not edit `03_Notes/`/`04_Resources/`.
- When promotion is given the answer's `source_span_ids` (from the query trace),
  the written `02_Wiki/` page appends a deterministic `## Sources` section listing
  the distinct original source documents (`[[04_Resources/…]]`, resolved via
  `db.sources_for_spans`). Because the `02_Wiki/` note is a visible vault file,
  these links make the sources appear in Obsidian's native Graph view and
  Backlinks pane — the hidden `.curator/` DAG cannot contribute such edges, so this
  visible-promotion path is the only place native source graph/backlinks exist
  (the c3 hybrid). Promotions without provenance still write the answer verbatim
  (any inline source citations it already carries remain).

## 10. MCP Tools

The Incurator MCP server exposes over 40 tools. The following list highlights the *newly introduced tools specific to v0.2.2 behavior*. For a complete and exhaustive list of all MCP tools and their descriptions, please see [MCP_USER_GUIDE.md](../../guides/MCP_USER_GUIDE.md).

v0.2.2 introduces these new core MCP tools:

- `check_source_status`
- `fetch_document_section`
- `curator_query` (sessionless: answer + trace, no Exhibition file)
- `curator_fetch_context` (curated evidence pack, no synthesis)
- `get_available_models`
- `curator_get_version` (Returns the backend version string to detect cross-platform mismatches)

Implemented tools may be released incrementally, but docs and UI must not present
an unimplemented mutating tool as fully available without a clear status note.

## 11. Model Provider Behavior

Antigravity replaces Gemini CLI as the canonical Gemini-family CLI provider.

Rules:

- New config and docs use `antigravity-cli`.
- Legacy `gemini-cli` aliases and environment variables have been completely removed.
- The executable command for Antigravity is `agy`.
- Backend model choices come from the shared model catalogue.
- Plugin UI must use the backend model catalogue without duplicating cloud model
  lists. For the Obsidian plugin, this catalogue is bundled from
  `backend/src/curator/data/models.json` at plugin build time so model controls
  do not depend on MCP startup.

### 11.0 Structured Output — asking a CLI for a value, not for prose

An agentic CLI given a prompt that wants JSON may **compute** the answer rather
than write it. Measured: asked to emit knowledge units, `agy` wrote a
`python3 -c` program to build the object, and on another job a second one to
validate it against `jsonschema`. The permission layer denied `python3`, the CLI
exited 1, and two of the vault's three largest sources became un-ingestable —
non-deterministically, since 34 of 36 jobs in the same batch never took that
route.

The fix is not a wider sandbox. A model that needs no tool must not be asked a
question that invites one.

**Capability.** A client declares `supports_structured_output`. It is False by
default and set True only for a client whose native structured-output mode has
been measured. `agy` has one; `claude` and `codex` are not assumed to.

**Contract.** `chat()` accepts an optional `json_schema`. `PromptContract`
already owns the schema — `output_model` is a pydantic model, and
`supports_json_mode` already reports whether one exists — so the runner passes
`output_model.model_json_schema()` and computes nothing new.

**The schema MUST be flattened before it reaches the CLI.** `$defs` / `$ref`
must be inlined. This is not a formatting preference. Measured on the real
`curator.knowledge_unit_extract` schema, with the schema as the only variable:

| schema | status | turns | units returned |
|---|---|---|---|
| as emitted (`$defs` + `$ref`) | SUCCESS | 2 | **0** |
| flattened | SUCCESS | **1** | **2** |

The referenced schema does not fail. It **succeeds and returns nothing**,
leaving the real answer in the response text under field names the contract
never declared. Sending an unflattened schema therefore ingests a source to
nothing while reporting success — a worse outcome than the crash this replaces.

**Turn count is diagnostic, not a permission guarantee.** A current live graph
extraction completed successfully in two turns. Conversely, agy 1.2.0 returned
a denied command with `num_turns: 1`. Neither schema mode nor turn count proves
that a model cannot request a tool. Multi-turn calls remain logged for diagnosis.

**Precedence when reading the result.**

1. `structured_output` present and non-empty → use it. It is already validated
   against the schema, and the contract's own model validates it unmodified.
2. `structured_output` **empty after one turn** → use it. An empty result is a
   legitimate answer: a references list, a title page, or boilerplate contains
   nothing extractable, and the model says so in prose out of habit while
   returning an honestly empty structure. The present structure is an answer candidate;
   the registered contract validates it.
3. `structured_output` empty **after more than one turn, or with no turn count**,
   while the response text is non-empty → fall back to parsing the response text
   and log the degradation. This is the measured defect shape: the model went
   and did something, returned nothing structured, and left the real answer in
   the text under field names the contract never declared.
4. Never report an empty structure as a *failure* when the model answered
   directly, and never report prose as a *result* when it did not. Returning
   prose where a caller expects JSON fails the parse, burns the one-shot repair
   retry, and can fail the batch.

**Result errors take precedence over process success.** Structured output can
return exit zero and `status: SUCCESS` even when a command was denied. When
`denied_actions` is nonempty, `response` is blank and `structured_output` is
absent/null, the backend raises a provider permission error before parsing. The
existing graph batch retry then repeats the original batch, rather than spending
a JSON-repair turn on a provider refusal. A supplied structured result, including
a legitimate empty extraction, or recovered response text still reaches normal
contract validation. Denial metadata alone must not discard recovered answers.
An explicit `status: ERROR` or nonempty envelope `error` fails even with exit
zero or a populated payload. Error reasons feed the existing capacity check;
a no-answer permission denial itself does not start a quota cooldown.

Validated graph batches remain durable and reusable after later failures. A
failed batch cannot publish a partial generation. No tool permission, retry
budget, extraction schema or provider selection changes with this handling.

### 11.1 Model Catalogue and Reasoning Effort

The shared catalogue (`backend/src/curator/data/models.json`, the single source of
truth) is `schema_version: 2`. It must only list models the corresponding CLI
actually exposes — phantom entries (models the installed `agy`/`claude`/`codex`
or the configured API provider does not offer) are a defect. Each cloud/API model may declare a reasoning/effort
dimension:

- `efforts`: ordered list of effort levels the CLI accepts for that model
  (empty/absent = no effort dimension).
- `default_effort`: the level used when none is explicitly selected.

`curator.models` and external-agent `get_available_models` must surface
`efforts` and `default_effort` so clients render an effort picker without
hardcoding levels. The Obsidian plugin reads the same fields from the bundled
backend `models.json` artifact.

Effort is stored per failover slot in `llm.primary_effort` / `llm.fallback_effort`
(empty = the CLI's own default). The clients map a non-empty effort to the
provider-native control:

- `claude-code` → `claude --effort <level>` (`low|medium|high|xhigh|max`).
- `codex-cli` → `codex -c model_reasoning_effort=<level>`
  (`low|medium|high|xhigh|max|ultra`; availability is model-specific). Codex
  `ultra` is not merely a deeper scalar level: the CLI may automatically
  delegate tasks while it is selected.
- `antigravity-cli` → `agy --model <base-slug> --effort <level>`. Supported
  levels are model-specific, including `xhigh` on Neon and Hydrogen.
  Normal chat and ingest calls use their explicit or catalogue-default effort.
  Interactive Convert-to-LaTeX is a task-scoped exception: an explicit
  `latex_extract_model` or `vision_model` fallback uses `low` when supported,
  otherwise omits the flag. Its final main-model fallback retains the
  user-selected effort. Fixed-thinking variants encode thinking in their model
  slug and expose no selectable effort. Backend calls pass the full request
  as the value of `agy --print` because plain stdin is ignored in print mode.
  The Obsidian plugin instead sends one newline-delimited JSON user message
  on stdin with both formats set to `stream-json` (PLUGIN_SCHEMA §13.6).
- `deepseek-api` → OpenAI-compatible `https://api.deepseek.com/chat/completions`
  with `DEEPSEEK_API_KEY`, `llm.deepseek-api.api_key_secret`, or the legacy
  plaintext `llm.deepseek-api.api_key`. Environment variables take precedence.
  `api_key_secret` points to a local encrypted secret outside the shared vault;
  shared/project config must not contain newly stored plaintext API keys.
  The Obsidian plugin stores its provider key through `wiki plugin secret set`
  with `--value -` and sends the actual value over the child process's stdin;
  provider credentials MUST NOT be placed in backend command argv or logs.
  The encrypted secret store distinguishes missing from corrupt/unreadable JSON,
  and it also distinguishes both from **stored but undecryptable**. The Fernet
  key is machine-local and is never synced, so a config that arrived through
  cross-device sync (§13) names secrets whose ciphertext this machine's key
  cannot open. Reading such a name raises `SecretDecryptionError` (a
  `DurableStateError`) naming the secret and the remedy — re-enter it here with
  `wiki config provider --api-key` — instead of returning an empty string that
  a provider would report as an unconfigured API key. `wiki config secret list`
  must not fail because one entry is undecryptable; it renders that row as
  `<undecryptable>` rather than as an empty value.
  A corrupt/unreadable existing store is preserved and every mutation fails
  closed rather than treating it as `{}`. Secret read/merge/write mutations are
  process-locked and replace a flushed temporary sibling atomically. Secret
  temporary files are created with mode `0600` from their first byte rather
  than being tightened only after credential data is written, so
  concurrent writers cannot lose unrelated credentials and interrupted writes
  leave the prior store intact.
  Current models are vision-capable `deepseek-flash` for chat and text-only
  `deepseek-v4-pro`. Both support 1M tokens and `low`, `high` or `max` effort
  (default `high`). Former V4 Flash and Flash Vision Experimental IDs alias Flash.

The interactive `wiki config provider` wizard and the plugin dashboard LLM card
must offer only the efforts a chosen model declares, and changing the model must
reset its effort to that model's `default_effort`.

The 2026-12-16 inventory uses the following effective context budgets. The
Antigravity limits are conservative when the account supplies no window size.
The first entry per provider is the default. CLI access depends on plan and version.

| Provider | Model | Context | Efforts | Default |
| --- | --- | ---: | --- | --- |
| Antigravity | `gemini-4-hydrogen`, `gemini-4-neon` | 512,000 | low, medium, high, xhigh | medium |
| Antigravity | `gemini-4-carbon` | 512,000 | low, medium, high | medium |
| Antigravity | `claude-sonnet-5-5`, `claude-opus-5-5` | 200,000 | low, medium, high | medium |
| Claude Code | `claude-opus-5-5`, `claude-sonnet-5-5`, `claude-haiku-5-5`, `claude-fable-5-2` | 1,000,000 | low, medium, high, xhigh, max | medium |
| Claude Code | `claude-opus-5`, `claude-sonnet-5`, `claude-fable-5-1`, `claude-fable-5`, `claude-opus-4-8` | 1,000,000 | low, medium, high, xhigh, max | high |
| Claude Code | `claude-sonnet-4-6` | 1,000,000 | low, medium, high, max | high |
| Claude Code | `claude-haiku-4-5` | 200,000 | none | none |
| Codex CLI | `gpt-6.2-sol`, `gpt-6.1-sol`, `gpt-6.1-terra` | 500,000 | low, medium, high, xhigh, max, ultra | low |
| Codex CLI | `gpt-6.3-astra`, `gpt-6-astra`, `gpt-6-sol` | 272,000 | low, medium, high, xhigh, max, ultra | medium |
| Codex CLI | `gpt-6.2-astra` | 272,000 | low, medium, high, xhigh, max, ultra | low |
| Codex CLI | `gpt-6-luna`, `gpt-5.6-luna` | 272,000 | low, medium, high, xhigh, max | medium |
| Codex CLI (legacy) | `gpt-5.6-sol`, `gpt-5.6-terra` | 272,000 | low, medium, high, xhigh, max, ultra | low (Sol), medium (Terra) |

Only provider-scoped `replacements` in the bundled catalogue resolve obsolete
presets. The backend resolves these before client creation and extraction effort
lookup without rewriting stored provider strings. Custom identifiers, including
fixed-effort variants, pass through. On macOS, include the ChatGPT app CLI before
Node manager paths in GUI discovery. Codex requests set `project_doc_max_bytes=0`
to avoid loading the Incurator development rules into generated prompts.

These Codex context values are the installed CLI's effective window, not the
larger public API limit. A deliberate model change resets to the target model's
default. Loading existing settings preserves a still-supported effort, falls
back to the model default when invalid, and clears the stored effort for a model
with no effort dimension. Clients MUST omit the provider effort argument when
the normalized value is empty.

`wiki config provider` must be **non-interactive-safe** so callers like the
dashboard (which run it as a subprocess with no TTY) can persist a change:
1. The provider change is written to the project config **before** the optional
   tool/model install offer, so a skipped/failed offer never loses the change.
2. The install offer (`typer.confirm`) is **skipped entirely when stdin is not a
   TTY**, so the command never blocks on, or aborts at, a prompt.
The dashboard writes Primary via `config provider` and Fallback via
`config set --local`; both must target the **same project-scoped config**.
`config set` defaults to `--global`, and the project `llm` block shadows global
keys on load — so writing the fallback globally silently masked it. Mixing config
scopes for related `llm` keys is a defect.

Global and project config mutations MUST hold a per-target process/file lock
across read/merge/write and replace a flushed sibling temporary file atomically.
Concurrent `config set`, provider, model-setup, or API mutations must preserve
unrelated keys. An existing corrupt, unreadable, or non-mapping YAML file must
be preserved and the mutation must fail closed; it must not be overwritten with
defaults or a partial update.

`save_config()` may receive an effective project snapshot loaded before a sync
peer edits `.curator/settings.yml`. Its locked updater MUST start from the
mapping freshly read under the target lock, remove every machine-local top-level
block, and recursively merge the requested vault-scoped values into that
current mapping. Unrelated current top-level and nested keys survive. Requested
same-key values are local-wins; omission from a full snapshot is not a deletion
instruction. A deliberate deletion uses a targeted locked updater instead.

Atomic replacement preserves an existing ordinary config file's POSIX
permission bits. A new ordinary config uses normal kernel umask semantics from
a requested creation mode of `0666`; an explicitly private secret/key target is
created and committed as `0600`. Interrupted replacement preserves both the old
bytes and old mode and removes the temporary sibling. This contract covers mode
bits only, not ownership, ACLs, extended attributes, or hard-link identity.

After `wiki config provider` and project-scoped `wiki config set --local`, the
CLI must make a best-effort attempt to refresh repo-cache `runtime/*.json` so the
plugin dashboard can reflect the change immediately. Because the config write has
already succeeded (and was confirmed to the user), expected local refresh
failures must not crash the command — not only file-system errors but also a
plugin-locked `state.sqlite` (the snapshot reads the job queue) or, for
`config set --local`, a malformed merged config. Every such failure must be
reported as a CLI warning rather than swallowed silently.

Language handling is per request. Each query detects the latest user input
language, uses English as the internal/search working language, and then writes
the final answer in the detected latest input language unless that latest
request explicitly asks for another output language. Previous chat turns, saved
EXH metadata, Korean Markdown context, or workspace defaults must not force the
output language of a later English/Chinese/Korean question.

Input-language detection is a deterministic, logic-level step, not merely a
prompt instruction. The plugin classifies the latest request by Unicode script
ranges (Hangul → Korean; Han without Kana → Chinese; Hiragana/Katakana →
Japanese; Cyrillic → Russian; Arabic, Devanagari, Thai, Greek, Hebrew, …;
default Latin → English). Detection runs fresh on every request and a single
canonical detector is shared by both the curator-query path and the plain-chat
path so language behavior is identical everywhere. The detected language drives
the final answer language directly: the answering model generates in the
detected language rather than producing English and then translating in a
separate round-trip.

The three language fields (`input_language`, `english_query`,
`final_output_language`) are **response/trace-only**. They are returned in the
`wiki plugin query` JSON so the bridge is auditable, but they MUST NOT be
persisted as a generated query artifact or reused as a session-level language
preference. Each query derives them from the latest request and active
chat/workspace context.

### 11.2 Plugin Dashboard Runtime Snapshots

The Obsidian plugin dashboard reads backend status through backend-owned local
snapshot files rather than MCP tool discovery or a plugin-specific IPC process.
These files are generated caches for the current machine. They are not shared
truth and must not be synchronized across devices.

Canonical runtime snapshots live under:

```text
<repo>/.cache/vaults/<vault-key>/runtime/
```

Recommended files:

- `runtime/status.json` — vault health, source layer counts, active job
  counts, DB-native search readiness (`fts_ready`, embedded chunk counts,
  vector readiness, provider/model, degraded reason), backend version, and
  generated timestamp.
- `runtime/sources.json` — read-only source rows needed for dashboard
  and source chips.
- `runtime/jobs.json` — active/recent background jobs and errors.

Rules:

- Backend code is the single writer for repo-cache `runtime/*.json`.
- **Every job state transition re-derives `runtime/jobs.json`, terminal ones
  included** (v0.52.1). A snapshot written only while a job runs becomes a
  permanent lie the moment that job ends: `run_next_job` writes it from a
  `finally` block so `done`, `failed`, `requeued`, and an unexpected exception
  are all covered, and `IngestWorker.run` writes one after `recover_stale_jobs`
  clears jobs a crashed process left marked `running`. Passive plugin surfaces
  poll this file and nothing else, so a stale `running` entry is a progress
  indicator that never stops while `wiki jobs list` — which queries the DB —
  correctly reports nothing. Snapshot writes are best-effort and must never
  fail a job whose DB state is already committed.
- The plugin may read these files directly through the Obsidian vault adapter
  only after giving the local backend a chance to refresh them.
- The plugin must treat missing or stale snapshots as "unknown/waiting", not as
  proof that backend state is empty.
- Runtime snapshots must be derived from backend-owned state (`state.sqlite`,
  internal search metadata, job queue, config) and must not become a second
  source of truth.
- Runtime snapshots recursively omit credential-bearing keys at every mapping
  depth, including values nested in provider blocks, arrays, and accepted legacy
  config. Provider/model selection may remain, but plaintext API keys, tokens,
  passwords, secrets, and credential objects must never be serialized.
- Runtime snapshot refresh is cache maintenance. If a mutating CLI command hits
  an expected local refresh failure (file-system error, a locked `state.sqlite`,
  or a malformed config during `config set --local`), the command should still
  complete and report a warning.
- Runtime snapshots and the live `wiki status --json` payload must not export
  local absolute paths. They use vault-relative/portable identifiers and blank
  machine-path fields; backend commands resolve machine-local paths only when a
  requested operation needs them.
- Mutating actions such as import, rebind, reset, query generation, and
  promotion must not be implemented by editing shared JSON files.
- Dashboard buttons that change backend state must invoke backend code. The
  plugin may launch an explicit backend command after a user action, but the
  backend command performs the write.
- Status bars and dashboard widgets should read runtime snapshots. They must not
  poll Incurator MCP tools for ordinary local status.
- Zotero plugin flows should call hidden backend plugin commands
  (`wiki plugin zotero ...`) that return JSON, rather than using MCP tools for
  local Zotero DB/path operations or exposing Zotero plumbing as normal human
  CLI commands.
- Backend Zotero commands must include status/init diagnostics so missing
  Zotero installs, moved data directories, and unreadable databases produce
  structured states instead of empty search results.
- Backend Zotero PDF resolution must distinguish missing database
  (`db_missing`), missing attachment key (`attachment_key_missing`), missing
  attachment file (`attachment_file_missing`), and an attachment file that is
  present but **not readable by this process** (`attachment_file_denied`) — see
  §12.3, which is normative for how the last one is determined. Reporting a
  denied file as missing is a defect: it sends the user to look for a file that
  is sitting on disk. It must resolve Zotero `storage:`
  paths under the active data directory and `attachments:` linked-file paths
  against configured linked attachment roots without mutating the Zotero DB.
  Linked attachment root discovery may use Zotero profile `prefs.js`
  `extensions.zotero.baseAttachmentPath` and ZotMoov
  `extensions.zotmoov.dst_dir` values as read-only candidates.
- PDF context commands should accept the richest available identity, not only a
  raw path: local file path, source id, vault relpath, file hash, or Zotero
  attachment key. For Reference Mode stubs, backend resolves the current
  device's real file path from the Zotero attachment key or portable
  `sources.external_ref`.
- Source import commands used by the plugin may also accept Zotero attachment
  keys. Backend resolves the key, imports the resolved PDF as a Reference Mode
  source, and stores a stable logical source id such as
  `zotero:<attachmentKey>` in the local source registry.
- When source import receives both a resolved local path and a Zotero attachment
  key, the key remains authoritative for portable identity and the path is only
  a current-device read hint. This Zotero flow must not fall through to generic
  `external.path_roots` encoding; generic external references without an
  integration identity remain subject to that allowlist.
- Dashboard source summaries for Zotero-backed references should expose the
  portable `zotero://open-pdf/library/items/<attachmentKey>` identity for
  display/opening. The local absolute PDF path remains a device-local
  transient resolved path and must not treat it as a portable source id or
  serialize it into DB/plugin state.
- Snapshot writes should be atomic: write a temporary file in the same
  repo-cache runtime directory and replace the target path.
- `wiki plugin version` MUST be vault-independent (it powers the update check
  before any vault is selected) and MUST report `repo_path`: the backend's own
  repo root when running from an editable/source checkout (both `setup.sh` and
  `plugin/manifest.json` present at the inferred root), or `null` for a regular
  site-packages install with no repo to update from. The plugin uses this so the
  user never has to configure a "Repository path" manually. The plugin's repo
  path precedence is: explicit `incuratorRepoPath` override → backend-reported
  `repo_path` → none. When none, the plugin hides the update banner instead of
  showing a dead button. `repo_path` is a machine-local value and must only be
  carried in vault-independent JSON / the device-local `devices.json`, never in a
  synced artifact. The command also always returns `build.backend_version`,
  `build.plugin_version`, `build.git_commit`, and `build.schema`; if the packaged
  `build_manifest.json` is absent, these fields fall back to the installed
  backend version and current schema constants rather than an empty object.
- The plugin update action copies the freshly built `main.js`, `manifest.json`,
  and `styles.css` from `<repo>/plugin/` into the currently open vault's plugin
  directory only. It must not run `git pull` or `setup.sh`; building is the
  user's explicit `setup.sh` step. Other vaults update when next opened. Only a
  complete copy may transition the UI to a renderer reload action. The running
  plugin compares its bundled build identity with the installed active-vault
  bundle before an AI provider starts. A mismatch is a reload-required state and
  fails before credential/provider startup; the plugin must not continue with
  stale in-memory code merely because the new manifest is present on disk.

### 11.2.1 Backend Entry Point And Build Identity (v0.42.0)

`setup.sh` provisions the `wiki` shell alias rather than leaving users to
hand-roll one:

- The alias target is derived from the setup script's own repository root and
  points at `<repo>/.venv/bin/wiki`. A hardcoded or foreign-home path is a
  defect — an alias written on one platform and carried to another (for example
  a `/home/<user>/…` path on macOS) silently degrades `wiki` to whatever else is
  on PATH.
- Provisioning is idempotent and self-healing: re-running REPLACES the previous
  Incurator block, including the legacy undelimited `# Added by Incurator`
  form, instead of appending a duplicate. Unrelated blocks written by other
  tools are preserved, and the rc file is replaced atomically with its mode
  intact.
- Both `~/.zshrc` and `~/.bashrc` are handled when present.
- If a different `wiki` resolves earlier on the user's PATH, setup reports it
  explicitly with both paths. It is scanned against the PATH captured BEFORE
  setup prepends its own venv, which would otherwise mask the conflict.
- `INCURATOR_SKIP_ALIAS=1` skips provisioning; the run still reports the
  absolute launcher path.

Build identity is read from the packaged build manifest, never from installed
package metadata. `wiki plugin version` returns both, and they can legitimately
disagree: an editable install freezes `importlib.metadata` at the version it was
first installed at while continuing to execute current repository code. Clients
comparing versions MUST gate on `build.backend_version` and MUST NOT consult the
top-level `version` at all — not as a gate and not as a fallback. The backend
seeds `build.backend_version` unconditionally before overlaying the manifest, so
the field is always populated by any backend that reports `build`; an absent
value therefore means the backend is too old to state its identity, which is
itself what must be reported rather than papered over with metadata. A mismatch
message MUST name the backend launcher that answered, so "this install is out of
date" is distinguishable from "you are talking to a different install entirely".
When the client's own bundled manifest states no expectation, no mismatch is
claimed.

The plugin resolves its backend launcher explicitly and MUST NOT fall back to
the bare name `wiki`: it would be resolved against the Obsidian process PATH,
which is not the user's shell PATH, so an unrelated install can win silently.
Resolution order is the configured command, then the device registry's cached
launcher, then `<repo>/.venv/bin/wiki`; when none resolves, backend calls fail
with an explicit unresolved-launcher error instead of spawning a bare name.

### 11.3 Agent Access Scenarios

There are two distinct agent scenarios in v0.2.2:

1. **Obsidian agent on the same device as the backend.**
   - Uses shared runtime snapshots for read-only status.
   - Uses hidden `wiki plugin ...` JSON commands for source, PDF, query,
     promotion, Zotero, and backend mutations.
   - Does not auto-start `wiki mcp`.
   - Does not require Incurator MCP tool discovery for model lists, dashboard
     status, source badges, Zotero, PDF context, or query/promotion.

2. **External workspace agents such as Claude Code, Claude Desktop, Antigravity,
   or other MCP-capable clients.**
   - Use `wiki mcp ...`.
   - Use MCP tools such as `curator_query`, `search_curator`,
     `fetch_document_section`, and workspace initialization/check tools.
   - May run with `VAULT_ROOT` or `WORKSPACE_PATH` to scope the server.

Do not mix the two paths. New same-device Obsidian plugin behavior belongs under
`wiki plugin ...` or runtime snapshots. New external-agent behavior belongs in
the MCP server and MCP guides.

Provider account ownership:

- CLI-backed providers (`antigravity-cli`, `claude-code`, `codex-cli`) use the
  account currently logged into the provider CLI on the backend machine. In a
  multi-account setup, users switch accounts through the CLI itself.
- API-key providers (`deepseek-api`) use the configured key. Account selection
  follows the key, not a browser-login CLI session.
- Quota/capacity/rate-limit errors must be surfaced as provider errors, not
  swallowed as empty LLM output; frontend sidechat should render them directly.

### 11.4 CLI Surface Policy

The normal human-facing `wiki --help` command surface should stay focused on the
daily workflow:

```text
init, status, add, build, query, sync, lint, reindex,
source, jobs, config, workspace, version
```

Advanced or integration-only command groups remain directly callable but should
be hidden from the default help listing:

- `wiki plugin ...` — JSON backend API for the local Obsidian plugin.
- `wiki mcp ...` — external workspace-agent server and installer.
  - **A bare `wiki mcp` MUST start the stdio server** (v0.53.0). Every client
    config launches it as `{"command": "wiki", "args": ["mcp"]}`, so any Typer
    setting that intercepts a no-subcommand invocation — `no_args_is_help`, or a
    callback lacking `invoke_without_command` — makes the server unstartable by
    every client. Both were introduced by the v0.34.0 CLI decomposition and the
    break went undetected because no test spawns the CLI entry point; the
    surviving MCP tests all call `build_server()` in process. An interactive TTY
    still gets an orientation block and exit 0 from the callback's own guard.
  - **`wiki mcp install <target>` prints for `claude` / `antigravity` / `all`
    and WRITES for `obsidian`** (v0.53.0). The Obsidian plugin's `data.json` is
    owned by Obsidian rather than hand-edited, and the plugin gates its curator
    tools on an enabled `mcpServers` entry whose name contains `incurator`
    (PLUGIN_SCHEMA §"Settings"), so without one the chat cannot reach the
    knowledge base at all. The write MUST be idempotent — a stale, differently
    cased, or disabled Incurator entry is repaired in place, never duplicated —
    MUST preserve every unrelated setting, and MUST refuse rather than overwrite
    a `data.json` that is unparseable or not a JSON object, because that file
    holds provider credentials and Zotero profiles. It registers the repo-root
    venv's absolute `wiki` path when present, since a GUI app does not reliably
    inherit the shell `PATH`. The caller is told to reload Obsidian, which
    otherwise rewrites the file from memory on its next settings save.
- `wiki testbed ...` — development validation fixtures.
- `wiki devices ...` — synced-device/backend launcher diagnostics. Running
  `wiki devices` without a subcommand is equivalent to `wiki devices status`.

The frozen-staging command family is **removed** in v0.3.1: the L4 layer is the shared
Synthesis layer (built automatically by `wiki build`) and curation is a dynamic
query-time lens (`wiki query`). `wiki update` is not part of the public CLI.

Tracked source listing belongs to the source namespace: `wiki source ls`.
The legacy top-level `wiki ls` shorthand is not part of the v0.2.2 public
surface.

Plugin-local JSON commands must be added under `wiki plugin ...` rather than as
new top-level public command groups.

During `wiki init`, local MCP client configuration sync for known Gemini,
Antigravity, and vault-local Claude settings is best-effort. Expected
file-system, decoding, malformed-JSON, and wrong-shaped-config failures (e.g. a
non-object top-level document or a non-object `mcpServers` value) for one target
must not abort vault initialization or prevent other targets from being updated,
but each skipped target must be surfaced as a CLI warning.

### 11.5 Persona Interview Behavior

The Curator persona interview used by `wiki init` and `wiki persona update`
must ask the first real question immediately after the opener; users must not
need to type a throwaway acknowledgement such as `yes` to begin. Each question
must label whether it accepts a single selection or multiple selections. The
vault verification-source question and artifact-type question accept
comma-separated numeric answers. When the LLM returns final `done=true` persona
JSON, the CLI must parse common JSON wrappers, save the persona, and terminate
the interview without accepting further chat turns.

## 12. Observability

Status surfaces:

- `wiki status` shows per-layer source status and active background jobs.
- `wiki jobs list` shows queued/running jobs.
- `wiki jobs run` drains queued jobs in foreground.
- `wiki jobs cancel <id>` cancels a queued job.
- `wiki jobs rerun <id>` requeues a completed, failed, or cancelled job and is
  a success/no-op for an already queued job.
- `wiki jobs events <id>` lists that job's `job_events` rows oldest-first
  (`seq`, `kind`, `data`, `at`). `ingest_jobs` carries only the latest phase, so
  a stalled job and a working one present the same row indefinitely; the event
  history is the only surface that distinguishes them. Recording an event must
  never fail the job it describes — a write error degrades to "no event
  recorded".
- Repo-cache `dashboard.md` may summarize job and DAG state for local diagnostics.

### 12.1 The job progress contract

A job's progress is carried by four fields, and each answers a different
question. A surface that reads only one of them is answering only that one.

| field | meaning | who renders it |
|---|---|---|
| `progress` (float 0.0–1.0) | coarse position in the job's phase sequence | `wiki jobs list` — **the only field that table shows** |
| `progress_current` / `progress_total` | units of work finished / expected, within the current phase | plugin dashboard and `dashboard.md`, **for running jobs only** |
| `job_events` rows | the append-only history: what happened and when | `wiki jobs events <id>` |

**Phase → `progress` mapping.** This is a fixed convention, not a per-call
choice. Any code writing `progress` must use it:

| phase | range |
|---|---|
| job claimed, L2 not yet started | `0.1` |
| L2 extraction in progress | `0.1 → 0.5`, linear in batches completed |
| L2 complete | `0.5` |
| L3 clustering in progress | `0.75 → 0.9` |
| job done | `1.0` |

The L3 range describes the intended shape, not a guarantee that the value is
monotonic today. The legacy `WorkerCallbacks` path — still used for L3, both
standalone and when an L2 job triggers clustering inline — sets `0.75` on entry
and then walks `0.25 → 0.5 → 0.75 → 0.9` through its own callbacks, so the
number can move backwards during L3. That is pre-existing and out of scope here;
it is recorded so the table is not read as describing behavior the code does not
have. Only the L2 range is enforced by v0.59.0.

**`progress_current` / `progress_total` during L2 mean batches**, not atoms. The
count of atoms a job produced is `pages_created`, written by `mark_job_done`;
that is where a reader takes it from. `progress_total` is not rewritten at the
end of L2 — a finished job's fraction is not rendered by any surface, so
repurposing the column at the last moment would only make the two fields
disagree during the run.

**Events must be emitted from the path that runs.** L2 is compiled by
`compile_source_l2`, which accepts an optional progress sink; the L2 batch loop
emits one event per BATCH — not per LLM call, since a batch failing validation
is split and retried recursively, so one batch can cost several calls and go
quiet within itself. Attaching progress reporting to a callback object that the
executing path does not use is not observability — v0.58.0 did exactly that and
produced an empty history for every job.

The L3 phase has no per-step heartbeat. `run_l3_from_existing_atoms` accepts a
callbacks factory and never invokes it, so `WorkerCallbacks` — the class v0.58.0
attached its writer to — does not execute at all. L3's terminal event still
carries the job's drop count, but nothing is emitted between its start and its
end. Recorded here rather than left to be rediscovered; closing it is separate
work.

**A dropped event must be reported.** Recording an event never fails the job,
but a writer that silently loses rows is indistinguishable from a job that did
nothing — the defect this surface exists to remove. The event writer therefore
reports whether the row was written; the job counts what it lost, carries the
count on its terminal event as `events_dropped`, and logs it at WARNING. When
the count is non-zero, `wiki jobs events` states that the history is incomplete.

**A retry must record what it discarded.** Requeueing a job for a transient
error throws away everything the attempt had done — L2 extraction is
all-or-nothing — and `requeue_job_for_retry` overwrites the job row's error, so
the reason survives nowhere unless the history keeps it. The retry event carries
the attempt number, the reason, and how far the discarded attempt reached.
Measured: a 673-page book got to batch 263 of 277, was requeued, and left only a
batch counter silently restarting at 1.

**Emitting an event is not committing a checkpoint.** L2 extraction is
all-or-nothing: staged units accumulate in memory and are bulk-persisted only on
full success, so an interrupted run re-processes every batch. Progress events
observe that loop; they must never be read as, or grow into, resume points. A
prior checkpoint mechanism in this function was removed in v0.52.0 because it
could never run, and its resume path returned the staged-unit list — empty after
a successful publish — which would have retired a source's entire authoritative
unit set. Resumable L2 is tracked separately.

Status rules:

- "Sources summarized (L1)" means `sources.l1_status='done'`.
- It must not be derived from `sources.status='curated'`.
- L1 complete does not imply L2/L3 complete.
- Source health must be derived from per-layer statuses. Any `error` layer must
  be surfaced as unhealthy even if another layer is complete.
- Dashboard L1-L4 density counts come from authoritative serving DB records, not
  disposable files under `.curator/Collections/`.
- User-facing source state names are progressive and layer-explicit:
  `l1_ready`, `l2_ready`, `l3_ready` for Concept readiness, and `l4_ready`
  only when shared L4 Synthesis status is done.

## 12.0 Provider capacity refusals

A provider 429 is a **burst limit, not exhaustion**: measured, a trivial call
succeeded within a minute of one that failed a compile. The correct response is
therefore to wait, and the wait must outlive the client that was refused —
`run_next_job` builds a fresh client per job, so per-client state cannot govern
the retry it exists for.

- A capacity refusal sets a block that is **per provider** and process-wide —
  not per-client state, and not persisted. Per-client cannot govern the retry it
  exists for (a fresh client is built per job); persisted would outlive the
  condition it describes.
- **The block must never be global.** `antigravity-cli` defaults to a failover
  with an Ollama fallback, and the capacity error is already in the failover
  set, so a 429 there is absorbed. A global block would stop work a healthy
  fallback can do, and would stop it even in a vault configured with no
  Antigravity at all. A failover reports itself blocked only while **every**
  delegate is.
- The worker asks **the client that would run the job**, before claiming it, so
  a deferred job stays queued and claimable rather than being consumed into a
  failure. Asking a global flag instead would defer work the configured provider
  could do.
- A deferral must be distinguishable from an empty queue at every surface.
  Both stop a drain and they mean opposite things; reporting a clean finish over
  a full queue is how a stalled ingest looks like a completed one.

- **A deferral must leave the worker able to resume by itself.** The
  MCP-hosted `IngestWorker` treats "no job" as idle and polls again after
  `poll_seconds`, so a block simply delays it and it picks the work up when the
  block expires. That is the intended behaviour, not an accident of the loop:
  nothing should have to notice the block lifting and restart anything.

Why this is load-bearing rather than a nicety: an extraction large enough to
exhaust the window spends the budget the publish step then needs. Restarting it
re-spends that budget before reaching the step that failed. Measured on a
673-page book, twice: 277/277 batches completed, refused at publish, restarted,
and ~90 minutes discarded each time with zero units published.

## 12.1 Reset Behavior

`wiki reset` preserves `.curator/settings.yml`, sessions, Zotero profiles,
overview, correction ledger, and source folders, but clears
generated and device-local Curator state that can make a fresh vault run appear
stale:

- repo-cache `state.sqlite*`
- generated L1-L4 Collections
- generated index plus repo-cache dashboard/log/sync report
- repo-cache staging/runtime
- root-level legacy `build_trace_*.canvas` files
- `.cache/config/devices.json`
- internal DB-native search index rows stored in `state.sqlite`

Build trace canvases are diagnostics and must not be written at `.curator/`
root during normal background builds. If generated, they live under repo-cache
`staging/canvas/` so reset can treat them as transient state.

## 12.2 Search Index Degradation

Search has internal stages:

1. FTS5/BM25 lexical retrieval over authoritative DB records. This is always
   available for a valid SQLite build with FTS5 support.
2. Chunked vector retrieval over `search_chunks` / `search_embeddings`.
3. Typed query expansion (`lex`, `vec`, `hyde`) from deterministic rules and,
   when configured, a search/query-expansion model. Tier-2 LLM/HyDE expansion is
   recovery-only by default: it engages when lexical recall is thin or raw vector
   confidence is below the configured floor, so expansion can add recall without
   perturbing already-confident rankings.
4. RRF fusion with traceable per-list contributions.
5. Configured reranking over best chunks for answer-producing routes.

If embeddings are missing or stale, Incurator must not treat search as failed.
It degrades to FTS5-only retrieval with `vector_unavailable` in the query trace
and runtime status. If a configured query embedder raises or returns the wrong
cardinality, an empty vector, a non-finite component, or a dimension that is
incompatible with the ready index, hybrid retrieval keeps its lexical candidates
and records `fallback_mode=lex` plus `vector_failed`. Vector-only mode records
the same degradation but returns no invented lexical candidates. Later vector
expansions are skipped after that failure. If the configured query expander is
unavailable, deterministic expansion still runs and `query_expander_unavailable`
is recorded. If the configured reranker is unavailable or does not return
exactly one finite numeric score per fused candidate for `local` or `global`
routes, retrieval proceeds with the complete RRF order and `reranker_failed` is
recorded. These are degraded modes, not the parity target.

`wiki reindex` rebuilds DB-native search state: `search_documents`,
`search_chunks`, FTS5 rows, and missing/stale chunk embeddings. Rebuilding the
derived corpus MUST preserve ready embeddings for chunks that rematerialize with
the same chunk id and input hash, so unchanged vaults do not pay a full
re-embedding cost. Every requested chunk must receive exactly one non-empty
finite numeric vector, and all ready rows for one provider/model must share one
dimension. A short, long, empty, non-numeric, non-finite, or mixed-dimension
provider response invalidates the whole batch: no prefix is persisted and every
requested chunk in that batch counts as failed. Reindex reports counts for FTS
rows, chunks, embedded chunks, skipped unchanged chunks, failures,
provider/model, and degraded state. It does not shell out to an external search
binary.

## 12.3 Reachability — telling a missing file from a forbidden one

A file the process may not read is not a missing file, and the difference has to
survive all the way to the user. Reporting the first as the second is what sends
someone hunting for a corrupt PDF that opens fine in Finder.

**Reachability has three outcomes, never a boolean**: `ok`, `missing`, `denied`.
A boolean is what made the previous resolution helper unable to say anything
useful — it picked a file it could not read, reported success, and left the
parser to fail citing an unrelated cause.

**Determining it requires opening the file.** This is normative, not an
implementation preference:

- `Path.exists()` / `is_file()` succeed for a file that cannot be read.
- **`os.access(path, R_OK)` also succeeds for such a file.** Measured on
  macOS 15: `exists() True`, `os.access R_OK True`, `open()` raises
  `PermissionError errno=1`. `access()` consults POSIX permission bits, and
  macOS TCC denies below them.

So any check cheaper than an actual `open()` reports a readable file and defers
the failure to a caller that will describe it wrongly. The probe opens the file
and reads one byte — one rather than zero, because an empty read can succeed
where the first byte does not.

**A denial must name the folder to grant, and that folder is found by probing.**
Reporting the file alone is useless: a user cannot grant access to one PDF. The
grant target is the **shallowest ancestor that is itself denied**, discovered by
walking upward and probing — never by matching a list of known macOS locations.
A hardcoded list is wrong in both directions: it cannot know a location the OS
adds later, and it names folders that do not need a grant on a given machine
(`~/Library/CloudStorage` was readable where `~/Library/Mobile Documents` was
not), sending the user to change a setting that was never the problem.

**Cost is bounded and was measured**, because the probe does real I/O: `ok`
0.016 ms, `missing` 0.001 ms, `denied` **0.722 ms** — the denial is two orders
of magnitude dearer than a `stat`. That is acceptable only because the candidate
list is short; if resolution ever walks many roots, this is the first thing to
re-measure.

**Where a denial is reported.** A per-job ingest error is the worst place to
learn a folder needs granting, because it recurs and says nothing actionable.
Status surfaces enumerate sources; a source whose file probes `denied` is named
there with its grant folder.

**What this does NOT cover.** Nothing here requests a permission, and nothing
changes what a spawned process is allowed to read. macOS has no API to ask for a
folder grant; a background process receives a silent denial rather than a
prompt. This contract governs only whether the system can *say* what happened.

### 12.3.1 Reachability has a fourth outcome: `not_downloaded`

A cloud file whose bytes have been evicted is neither missing nor forbidden. The
directory entry is there, no permission was revoked, and the read fails with
`ENODATA` / `EDEADLK` / `ETIMEDOUT` while the provider tries to fetch it. Calling
that `denied` sends the user to change a permission that was never the problem,
and calling it `missing` sends them looking for a file they can see in Finder.

A `not_downloaded` verdict therefore names **no folder to grant**. There is
nothing to grant; the fix is to download the file.

### 12.3.2 Surfacing reachability: `wiki plugin access` and the Access tab

§12.3 says the system must be able to *say* what happened. Until v0.80.0 nothing
asked it: a `grep` of the plugin for `probe` or `grant_root` returned zero hits,
so a vault whose PDFs moved into a cloud folder failed with the answer sitting
unread in the backend.

**`wiki plugin access` reports one row per root worth telling the user about.**
Each row carries `label`, `path`, `state` (the four reachability outcomes),
`grant_folder`, and `detail` — one actionable sentence from `file_access.describe`.

The enumerated roots are the vault, `04_Resources`, every configured
`external.path_roots` entry, and **every Zotero root discovered from Zotero's own
prefs**. The last is not redundant: Zotero's attachment directory is discovered,
not configured, and on a real machine it was the iCloud folder that was denied
while the configured data directory was fine. Listing only `path_roots` reports
the healthy one and omits the broken one.

**A root that is absent is omitted, not reported as missing.** A tab that lists
folders the user never set up as problems is a tab of noise, and noise is what
stops someone reading the one row that matters. The vault is the exception: if
*that* is missing, the user needs to know.

**Probing a directory needs one disambiguation.** `probe` opens a path as a file,
so a perfectly readable directory comes back `missing`. A denial is unaffected —
opening a directory you may not read raises `PermissionError` exactly as a file
does — so only the `ok` case needs it.

**The Access tab renders these rows and decides nothing.** A second
implementation of "what is a root" or "is it readable" in TypeScript is a second
thing to drift, and this repo has paid for that shape before.

**Only a denial offers a folder to grant.** Opening a folder cannot download an
evicted file and cannot conjure a missing one, so those states get an explanation
and no button.

**Verification is a separate, user-driven step — never automatic.** Opening the
folder returns immediately while the macOS prompt is still on screen; a re-probe
fired straight afterwards races the user and reports "still denied" before they
have answered. The flow is therefore *open the folder*, then a **Re-check** button
the user presses when they are done.

**The advice is chosen by the BACKEND's platform, never the plugin's.** A denial
is the same verdict everywhere and the fix is not. On macOS it is usually TCC,
granted per responsible process through a system dialog. On Linux the identical
`PermissionError` is filesystem permissions: there is no grant dialog, opening
the folder in a file manager grants nothing, and "allow it when macOS asks"
sends the user waiting for a prompt that will never arrive. So the report
carries the backend's `sys.platform`, `file_access.describe` words the sentence
from it, and the tab labels the button **Grant access…** only where a grant
exists — **Open folder…** otherwise. The backend chooses because the backend is
the process holding the permission.

**The re-probe asks the backend, because the backend holds the grant.** macOS
attributes file access to the responsible process, so the answer differs by who
is asking — measured on one machine in one session: `~/Library/Cookies` reads
`denied` from a terminal and `ok` from the plugin's backend, and the iCloud Zotero
root flipped between the two. A grant the user makes may land on Obsidian rather
than on the backend; re-probing turns that silent outcome into a visible one, and
the message says so rather than claiming the grant failed.

## 13. Syncthing Device Registry

When a vault is synchronized by Syncthing, Incurator may use the local
Syncthing `config.xml` as device discovery input. This discovery is limited to
facts Syncthing actually knows: device ids, device names, shared folder ids,
folder labels, and folder paths on the current machine.

Backend launch paths are not Syncthing facts. Incurator records those as
per-device declarations in `.cache/config/devices.json`. The Obsidian plugin performs
a best-effort refresh on startup by reading local Syncthing config files and the
current plugin MCP launcher settings. Running `wiki devices sync` remains a
manual repair/debug command, but normal plugin use should not require it.
Running `wiki devices` must inspect the current registry and list devices that
only have Syncthing metadata, even when no backend launcher hint has been
recorded yet.
The Obsidian dashboard follows the same rule: it must not hide a shared
Syncthing device merely because that device has no local backend command or
platform block. Device names come from Syncthing or registry metadata first.
Platform labels are shown only when explicit platform metadata exists; otherwise
the UI labels the platform as unknown instead of inferring unrelated text.
Existing entries for devices still present in the current Syncthing folder are
preserved, including backend launcher hints. Entries absent from the current
shared-folder snapshot are pruned so stale devices do not inflate the registry
or dashboard count. If the local device cannot be identified from Syncthing's
REST status or the configured device names, Incurator must not create a
synthetic `local` device when Syncthing already reports real shared devices.

The Obsidian plugin should keep `data.json` local when backend paths differ by
machine. Shared state, such as chat `sessions.json` and `.cache/config/devices.json`,
can synchronize independently from per-device plugin settings.

## 13.1 Syncthing Auto-Sync (One-Writer-Per-File)

Incurator supports P2P synchronization between repo-cache `state.sqlite`
replicas without a central server. SQLite never enters the vault; knowledge
crosses devices through synchronized JSONL snapshot files.

**Topology — one writer per file.** Each device exports only its own snapshot to
`.curator/sync/dev-<device_id>.jsonl` and imports every *other* device's file.
Because no two devices ever write the same file, Syncthing produces no
write-write conflicts under normal operation. `device_id` is generated once and
stored with peer high-water marks in the backend-local cache (see §13.3), never
inside the synchronized vault. The exported file is a **full snapshot** (not a
delta) so a late-joining peer always receives the complete view that device
holds.

**Conflict resolution — portable identity + LWW + tombstones.** `sources.id` is
replica-local. Source import resolves `sources.sync_key`, preserves the local
integer id, remaps child `source_id` values, then applies row-level LWW and
tombstones. There is **no whole-file replace**, so concurrent reads and edits to
disjoint source records remain safe.
If the same logical row is edited on both devices, the row with the newer
timestamp wins; a delete wins when its `deleted_at` is newer than or equal to
the competing edit. Import preserves the source row's timestamp and never
stamps `now()`.

**An import never reports a row it did not store (v0.50.0).** Peer rows are
written with `INSERT OR IGNORE`, but NOT because devices race: callers look the
row up by transport key first, so an identical row never reaches the INSERT
twice. What it absorbs is a UNIQUE constraint the key lookup cannot see —
`graph_entities(canonical_name, entity_type)`, `source_spans(source_id,
content_hash)`, `sources.relpath` — which is what two devices that
independently produce the same thing under different surrogate ids collide on.
That is convergence and MUST NOT be reported as loss: the ids never reconcile,
so a warning there would repeat on every sync forever and teach the user to
ignore the counter.

An import must therefore separate three outcomes — stored, already present
under another identity, and refused — and MUST NOT count a refused row as
`inserted`. Classification asks the schema which UNIQUE index the row collides
with, and must mirror SQLite's own semantics: NULLs are DISTINCT in a unique
index, and a partial index constrains only rows matching its predicate. Where
that cannot be decided, report the row as refused — over-reporting a loss is
recoverable, under-reporting one is the silence this rule exists to prevent.
Refused rows are counted as `rejected` and surfaced to the user, naming the
peer export as the likely cause; claiming a clean import over a silent loss is
worse than the loss, because it removes the only signal that anything is wrong.
A refused row does not abort the pass: the remaining rows in that file still
import, so one bad row cannot wedge a device's sync. This binds every table —
including `sources`, whose merge runs first and remaps every child row's
`source_id`. Raising there is worse than mis-reporting: nothing catches per row,
so the transaction rolls back every well-formed row already applied and the
peer's checkpoint is never recorded, leaving the same file to fail again on
every retry. A refused source yields no local id, so its child rows cannot be attached to
anything and are counted as refused too — never as skipped. Reporting one
rejected source while silently dropping its five hundred spans understates the
loss by five hundred.

Every surface that reports an import must report refusals, including the
hands-off ones. `wiki db autosync` and the plugin's background pass are where a
silent loss does the most damage, because nobody is watching the output; a green
result with rejected rows behind it is the failure this rule exists to prevent.

**Device sync state is a serialized read-modify-write (v0.50.2).** The local
bookkeeping file — device identity, `last_export_ts`, per-peer checkpoints — is
mutated only inside a lock on that file, with the state re-read after the lock
is held and written once on a clean exit. Reading and writing it unlocked let
two passes interleave in two ways that a user cannot diagnose from the outside:
a device could mint two identities and export under the one it did not keep,
leaving every peer to import a phantom device that never exports again; and two
sections could each write a key over the other's, forgetting a peer checkpoint
(so that peer's whole snapshot re-imports) or the export stamp (so the gate
re-fires). A failed pass leaves the file exactly as it was.

Locking is re-entrant: a nested acquisition on the same file must neither block
against itself (`flock` is per descriptor, so a second one deadlocks the
process) nor start a competing copy of the state — a nested transaction shares
the outer's, and only the outermost commits. Both are reachable, because
identity minting is itself a transaction and runs inside the peer-import pass.

On platforms without `fcntl` the lock degrades to a thread lock, so separate
processes are not serialized there. That gap is recorded rather than assumed
away; it is strictly narrower than the unlocked behavior it replaces.

**`last_export_ts` describes when the snapshot was READ (v0.49.3).** Anything
older than that stamp is treated as already exported, so stamping after the
export completes silently swallows every row mutated while the export was
running — a window that widens with the vault. The stamp is taken before the
snapshot is read and recorded only after the export succeeds, so a failed
export never claims to have shipped anything.

Schema v13 gives every synchronized composite-primary-key row one portable
tombstone identity. Scalar keys keep their raw token; composite keys use the
validated compact form `{"key":{...},"v":1}` from SCHEMA §11.17.
`source_pages` and `source_pdf_pages` carry `source_sync_key` rather than a
replica-local integer. The codec accepts only the exact registered fields and
string/integer types; table and column names never come from JSONL input.
Malformed, unsupported-version, or pre-v13 raw composite tokens stop the file
transaction with the table and token identified. They are not guessed, dropped,
or rewritten.

Delete/update convergence is symmetric. Import checks an exact tombstone before
each row upsert: an equal/newer tombstone skips the row, while a strictly newer
mutable row removes its older tombstone and continues through LWW. Immutable
rows cannot supersede an existing tombstone. Applying a tombstone validates the
full key, rejects an older delete when the local row is newer, and otherwise
performs the target delete plus tombstone record atomically. A source tombstone
first performs the same non-cascading dependent cleanup as local source removal.
Dry-run calculates the same decisions without deleting rows or changing
tombstones.

The JSONL header remains an exact schema gate. v12 and v13 peer files are not
partially imported; after upgrading all devices, each device must publish a new
v13 snapshot.

`sources.updated_at` is the source-row LWW clock. Every local source mutation,
including layer-status-only changes, advances it. `last_ingested` remains ingest
metadata and is never used as an import revision fallback. v0.33.0 accepts only
current-schema source rows: every imported `sources` row must carry a non-empty
`sync_key` and a valid `updated_at`; malformed source rows are rejected rather
than stamped with `now()`. Export-gate timestamp comparison is chronological
rather than a raw mixed-format string comparison, and non-string values are
treated as invalid rather than raising. Source and compiler-generation revision
triggers always advance beyond the previous row revision even if the current
device wall clock is behind.

**Snapshot identity and loop prevention are structural.** Every export header
has a fresh `export_id`; peer high-water state records that id, so a replaced
snapshot with the same mtime is imported. There is no whole-snapshot content-hash
guard. (An earlier `sync_meta.json` `last_exported_hash`/`last_imported_hash`
design was removed: it silently skipped legitimate imports and reported 0
changes.) Import resolves the actual SQLite primary-key columns, including every
column of a composite key. A row with the same key and equal/older LWW revision is
`skipped`, not rewritten or counted as updated. Immutable rows without a revision
clock compare full row content; equal content is skipped, while a malformed
same-key disagreement uses a deterministic canonical-payload tie-break so both
peers converge instead of alternating. Current-schema rows that omit a primary-key
column are rejected rather than blindly replaced. Loops cannot form because:
(a) row import is content-idempotent; (b) a device never imports its own file;
and (c) `wiki db autosync` exports this device's file only when something actually
changed (`local_has_unexported_changes()` compares the DB's newest timestamp
against the recorded `last_export_ts`). Receiving a fresh `export_id` for an
equivalent full snapshot is therefore not a reason to re-export.

**Triggers.** The Obsidian plugin runs `wiki db autosync` (a) once when the
vault loads, (b) when a `fs.watch` on `.curator/sync/` observes a peer file (once
the backend reports this device's exported filename, the watcher filters that
self snapshot; a debounced/coalesced scheduler collapses Syncthing's chunked
delivery into one pass and prevents overlapping runs), (c) on a 60-second fallback poll for
platforms where `fs.watch` is unavailable or misses events, and (d) from a manual
"Sync Knowledge DB" ribbon action. The plugin never triggers export on
`Vault.on('modify')` (a markdown-note save is not a DB mutation). Note that
`incuratorEnabled: false` turns off ALL plugin-side triggers on that device —
CLI-primary devices are covered by the CLI export hook below. All heavy JSONL
work runs in the backend subprocess, never on the Obsidian UI thread.

**CLI export hook (default-on since v0.30.0).** `auto_sync.enabled` defaults to
`true`; every mutating CLI command — `wiki add`, `wiki build`, `wiki sync`
(including the default incremental path, not just `--full`), and `wiki update`
— writes this device's snapshot at the end of the command via the best-effort
`_maybe_auto_export` hook (an export failure is printed but never breaks the
host command). Setting `auto_sync.enabled: false` in `.curator/settings.yml`
disables the hook; the explicit `wiki db autosync` command works regardless of
the flag. Without Syncthing the export is a harmless device-local file.
Rationale (v0.30.0 incident): the hook used to be opt-in and wired only into
`wiki update`, so a CLI-primary device with the plugin disabled silently never
exported — peers converged on a stale snapshot (the "Dashboard shows 5 sources
instead of 31" failure). A sync transport whose every trigger is opt-in fails
silently; the flag is now opt-out.

**Export gate semantics.** The hook is gated by
`local_has_unexported_changes()`: the newest LWW timestamp across all
`SYNC_TABLES` — **including `deleted_records`**, so a delete-only change (a
tombstone) still publishes — compared against `last_export_ts` with `>=`, not
strict `>`. Timestamps have second precision, so a mutation stamped in the same
second as the last export is indistinguishable from one already exported; `>=`
errs toward one redundant re-export (idempotent under row-level LWW, and
self-terminating because the extra export stamps a later `last_export_ts`)
instead of stranding the mutation until an unrelated later change.

**Dry-run observability.** `wiki db autosync --dry-run` honors recorded peer
`last_export_id` high-water marks, reports the changes a real pass would apply,
including source-scoped composite rows whose parent source is not yet local,
and reports whether an export would run (`would_export`) so a stale-snapshot
condition is visible without mutating anything.

**Syncthing conflict files.** If a `*.sync-conflict-*` file appears in
`.curator/sync/` (e.g. a duplicated `device_id`), `wiki db autosync` imports it
as an ordinary LWW peer — which is always data-safe — then moves it out of the
synced tree into repo-cache `runtime/sync_conflicts/` and surfaces a UI notice.
The conflict is reported as successfully merged only after both import and
archive complete. A peer import or archive failure makes the autosync pass fail
visibly and leaves the conflict file available for retry; it must never be
counted or displayed as merged. Earlier peer files may already have committed
before a later file fails because imports are transactional per file. Retrying
the pass is safe and content-idempotent.

## 13.3 Device-Local Sync State (Backend Cache)

The device id, `last_export_ts`, and per-peer `last_export_id` high-water
marks live at:

```text
.cache/config/sync_state/<vault-root-hash>.json
```

The hash namespaces multiple vaults without exposing their absolute paths in a
filename. This state is structurally outside the synchronized vault, so
correctness does not depend on every existing `.stignore` having received a
new pattern. A vault-local `.curator/sync_state.json` is unsupported and is not
read. The `.curator/sync/` directory remains synchronized because its JSONL
files are the transport.

Only an absent device-local sync-state file is an initialization case. If the
file exists but cannot be read, decoded, or validated as an object with correctly
shaped identity/high-water fields, autosync fails without rewriting it. In
particular, an existing state object with a missing, null, empty, or non-string
`device_id` is invalid. Corruption must never be converted to `{}` and must never
generate a replacement identity or discard peer high-water marks.

## 13.4 Machine-Local Configuration

Machine-local runtime configuration lives in the project cache config:

```text
.cache/config/config.yml
```

The machine-local config blocks are:

- `llm`
- `search`
- `external`

These blocks may contain provider choices, model cache paths, Ollama/DeepSeek
connection settings, embedding/reranker model paths, external roots, and Zotero
data/attachment roots. They must not be persisted as shared vault truth in
`.curator/settings.yml` because each device can have different local paths and
model availability.

`.curator/settings.yml` remains vault-scoped and portable. It may hold values such
as `version`, `paths`, `persona`, `sync`, `auto_sync`, and `curate`.

When a backend loads a vault config that still contains `llm`, `search`, or
`external`, it must migrate those blocks into `.cache/config/config.yml` and
remove them from the vault config while preserving the effective merged values.

All device-local runtime/temp/cache byproducts stay under
`<incurator-repo>/.cache/`; there is no vault fallback. Portable settings, JSONL
snapshots, sessions, profiles, and Collections projections remain under
`.curator/`. Backend and plugin CLI subprocesses set `TMPDIR`/`TEMP`/`TMP` under
the repo cache.

`wiki reset` resets the local DB/cache and generated projections but must not
delete shared `.curator/sessions.json` or `.curator/zotero_profiles.json`.

## 13.2 Chat Query Language And Trace

Plugin chat must use a structured English working-language bridge for every
user question. The plugin derives and passes `input_language`,
`english_query` when already known, and `final_output_language` to
`wiki plugin query`. Backend query code may compute `english_query` when the
plugin cannot, but it must return the resolved field in JSON. Search, intent
classification, MCP/tool arguments, and synthesis context use `english_query`
as the internal working query; the final answer targets
`final_output_language`.

The latest user request decides `final_output_language`; previous turns must not
create a persistent language preference. English latest requests receive English
final answers unless they explicitly ask for another language. `curator_query`
must expose `input_language`, `english_query`, and `final_output_language` in
its plugin JSON response so the language bridge is auditable rather than only a
prompt instruction. These fields are response/trace-only and are never written
into a generated query artifact. Queries do not reuse answer caches, so each
request must produce an answer in its freshly resolved `final_output_language`.

The plugin may compact visible MCP tool output before rendering it into the chat
transcript, but it must preserve parseable `trace` fields so the Sources & Trace
panel can link the evidence used by the sessionless answer.

## 14. Testbed Validation

Any v0.2.2 behavior change must be validated with:

```bash
wiki testbed init <active_scenario> --force
VAULT_ROOT=testbed wiki status
VAULT_ROOT=testbed wiki add
VAULT_ROOT=testbed wiki sync
VAULT_ROOT=testbed wiki lint
```

If LLM, embedding, query-expansion, or reranker dependencies are unavailable,
lower-level deterministic tests must still run and the blocker must be reported.

For instant L1 work, validation must show that `wiki add` can create CTX without
printing or requiring LLM readiness when `llm.instant_l1=true`.
Large-source validation must also show that L1 does not duplicate the full raw
document text while `fetch_document_section` can still return exact evidence
from the original source by `toc_id` or page range.

---

# Curation-Native Behavior

The sections below define the curation-native behavior. Schema records referenced here are defined in
`docs/specs/curator_schema/SCHEMA.md`.

The Curator is a curation-native graph/memory compiler. It
reads a workspace's `curate.yml`, compiles a curation plan, chooses a retrieval
route, builds an evidence pack from source spans / graph / community reports /
memory paths, runs registered and traced prompts, returns a sessionless answer, and
accepts human/agent feedback as a backprop signal.

## 15. Prompt Registry And Tracing

v0.3.1 makes prompts a versioned, contract-driven, traceable subsystem. Prompt
behavior is no longer scattered across `prompts.py`, `query.py`, `lint.py`, and
provisioning code.

### 15.1 Prompt Registry

- Every prompt is a `PromptContract` registered in a `PromptRegistry` with a
  unique `prompt_id`, a `version`, a `family`, a `role`, an input model, an
  optional output model (required for JSON families), system/user templates,
  declared validators, and a retry policy.
- Prompt versions must match `v<integer>(.<integer>)*`. Registration rejects a
  malformed version, and both latest-version lookup and registry listing compare
  parsed integer tuples so `v10` follows `v9`.
- Prompt ids are unique. Backend startup (or a registry self-check) asserts
  uniqueness; a duplicate prompt id is a defect.
- The minimum v0.3.1 prompt families and ids are:
  `curator.source_map`, `curator.knowledge_unit_extract`,
  `curator.entity_relation_extract`, `curator.community_report_write`,
  `curator.synthesis_write`,
  `curator.curation_plan`,
  `curator.query_local_answer`, `curator.query_global_reduce`,
  `curator.query_explore_expand`, `curator.backprop_classify`,
  `curator.backprop_patch_plan`, and `curator.note_context_pack`.
- The clean-rebuild stance applies: prompt text currently in `prompts.py` and
  `query.py` moves into `backend/src/curator/prompting/families/*` and callers
  import the registered contracts directly. No compatibility wrapper functions are
  kept in `prompts.py`.

### 15.2 Prompt Trace

- Every prompt invocation records a `prompt_runs` row (`PTR-…`) with prompt id/
  version/family/role, model provider/name, input/output hashes, validator status
  and errors, retry count, source ids/spans, `curate_spec_hash`, and the owning
  query trace id when applicable.
- `model_provider` and `model_name` are finalized from an immutable
  response-bound provider snapshot for the response whose output hash is stored.
  A successful fallback therefore replaces the failed primary's start-time
  attribution even if primary recovery occurs before validation finishes. If
  every provider raises, the trace remains attributed to its start-time provider
  and is closed as failed without masking the original exception.
- A generated artifact (knowledge unit, entity, relation, report, synthesis node)
  must record the `PTR-` that produced it. An artifact that cannot name its prompt
  run is a defect.
- Prompt traces are inspectable through `wiki prompt trace TRACE_ID`, the MCP
  `curator_get_prompt_trace` tool, and the plugin trace panel.

### 15.3 Prompt Validators

Prompt outputs are validated before they are persisted. Required validator
behaviors:

- valid JSON parsed into the declared output model for JSON families;
- only real Curator/source ids (invented `SPAN-`/`ENT-`/node ids are rejected);
- no invented wikilinks to non-existent targets;
- confidence values within `[0.0, 1.0]`;
- source-truth vs derived-insight separation respected;
- no instruction that mutates `03_Notes/`/`04_Resources/`;
- Obsidian-compatible math delimiters preserved.

On a JSON-schema failure, the declared retry policy (default
`json_repair_once`) re-prompts once with the validator error appended; a second
failure marks the run `failed` and must not write a partial artifact.

## 16. `curate.yml` Compilation And Curation Plan

### 16.0 Workspace Provisioning Contract

- `wiki workspace init` and MCP `curator_workspace_init` create a workspace
  `curate.yml` with a `vault_root` that anchors the vault-relative
  `sources.include` and `sources.exclude` patterns.
- **`vault_root` is device-portable.** `curate.yml` is a synced workspace
  artifact, so `vault_root` is written **relative to the workspace directory**
  (e.g. `../..` for a workspace under `01_Workspaces/<proj>/`) via
  `os.path.relpath`, falling back to an absolute path only when no relative path
  exists (e.g. a different Windows drive). A workspace **outside** the vault gets
  the corresponding `../…` hop. This keeps the file valid across devices whose
  vault is mounted at different absolute paths.
- **Resolution precedence (unchanged authority, portable fallback).** The
  `VAULT_ROOT` env var the MCP server is started with is authoritative and always
  wins. `curate.yml.vault_root` is consulted only when `VAULT_ROOT` is absent
  (standalone tool calls); a relative value is resolved against the workspace
  directory that holds the `curate.yml`, never the process CWD. An absolute
  `vault_root` is still honoured.
- **Healing is non-destructive.** Re-running provisioning over an existing
  `curate.yml` rewrites `vault_root` to the portable relative form only when the
  current value does not resolve to the active vault; a value (relative or
  absolute) that already resolves to this vault is preserved untouched.
- Provisioning installs Curator-owned runtime files under `.agents/curator/` and
  one selected top-level agent rule file: `CLAUDE.md` for `claude-code`, or
  `AGENTS.md` for `codex` / `antigravity-cli`. Codex uses the workspace-agent
  slug `codex`; the LLM provider slug `codex-cli` is only an accepted alias.
- The managed top-level block is limited to Curator navigation, workspace check,
  query fallback, and session-closeout rules. It must not reference Incurator
  repository development workflow files such as `.agents/USER_REPORT.md`,
  `.agents/ROADMAP.md`, `.agents/drafts/`, release plans, or changelog/version
  procedures.

### 16.1 Compilation

- `curate.yml` is parsed into a `CurateSpec` and compiled into a
  `CurationPolicy`: `source_include`/`source_exclude`, `allowed_routes`,
  `default_route`, `prompt_profile`, `require_source_spans`,
  `allow_general_knowledge`, `contradiction_policy`, `backprop_enabled`, and
  `max_explore_followups`.
- `curate_spec_hash` is a stable hash of the workspace's `curate.yml` content. It
  is recorded on curation plans and prompt runs so staleness is detectable.
- `curator_validate_curate_spec(workspace_path)` returns the parsed spec summary,
  the compiled policy, the spec hash, and any validation errors. Invalid specs
  (unknown route, contradictory policy) surface errors instead of silently using
  defaults.
- Empty workspace context, or an explicit workspace directory with no
  `curate.yml`, uses the documented `default` policy. If `curate.yml` exists,
  read/parse/root-shape/source-scope-shape/semantic/hash failures are fatal to
  policy resolution and occur before retrieval, trace creation, or synthesis.
  This boundary applies equally to human `wiki query --workspace`, MCP
  `curator_query`, and hidden plugin query calls; no surface may discard the
  selected workspace path or warn-and-continue with unrestricted defaults.
  In particular,
  `sources` must be a mapping and its `include`/`exclude` values must be a string
  or list of strings. Each explicit pattern must remain non-empty after trimming;
  malformed or whitespace-only values cannot become an empty unrestricted scope.

### 16.2 Curation Plan Flow

Before a workspace curation run, the backend generates a `curation_plans` row
(`PLAN-…`):

1. Load and compile `curate.yml` into a `CurationPolicy`.
2. Inventory available sources, entities, concepts, and community reports.
3. Select in-scope sources (respecting `include`/`exclude` and Reference Mode)
   and record excluded sources with reasons.
4. Choose the retrieval mode mix, required community-report levels, target
   concepts/entities, output shape, verification policy, and prompt profile.
5. Record known gaps.

`wiki plugin curate plan --workspace-path PATH` and MCP
`curator_plan_workspace(workspace_path)` record and return the plan. They do not
write a frozen Exhibition.
Both surfaces validate the existing KRS before calling
`record_curation_plan()`. Missing or invalid input returns failure, the hidden
plugin command exits non-zero, and `curation_plans` remains unchanged. The
validation-only tool may return errors and a non-persisted policy preview.

## 17. Query Routing: local / global / explore / source-section

`wiki query` and `curator_query` route through a single `QueryOrchestrator`.
Routing is **deterministic, full stop. There is no LLM router.**

> **Resolved 2026-08-23 (v0.66.0), and worth reading before proposing one
> again.** From v0.3.1 to v0.65.0 this section promised that "an LLM router
> (`curator.query_router`) is used only when deterministic signals are
> ambiguous". The contract was registered and listed in §15 for five months and
> **was never called once**. The evidence that it never ran is in the prompt
> itself: `ROUTER_SYSTEM` listed `source-section` twice with two different
> descriptions, and the `allowed_routes_block` / `graph_status_block` strings its
> input model required existed nowhere else in the repository — nothing had ever
> built them.
>
> It was deleted rather than implemented because the job it was invented for is
> now done in a call that already happens. `curator.query_search_terms@v2`
> states the message's **intent** from the step that reads the user's own words;
> an LLM router would read the question a second time and return a route that
> `choose_route` must still re-gate against `allowed_routes` and `GraphStatus`
> in Python. Its two unique outputs, `confidence` and `fallback_route`, were
> consumed by nothing, and the `source-section` route it could name is
> unreachable anyway because no production path sets `QueryRequest.source_key`.
>
> The Arena record is in the v0.66.0 commit history under
> `.agents/plans/router_contract_arena/`.

### Where the derivation happens, and when it is skipped (v0.69.0)

The English search query and the routing intent are derived **once, inside
`ContextService.context_fetch`** — the single point every surface reaches
(`choose_route` is called once there, `build_evidence` once).

It was previously derived at one boundary (`plugin_api/context.py`) and four
sibling surfaces never caught up: `wiki query`, `curator_query`,
`curator_fetch_context`, and `curator_explore` all routed without an intent, and
the one boundary that *was* filled in was filled in wrong until v0.68.0. That is
measured history, not a hypothetical, and it is why this lives at the funnel.

**It is skipped when the question is already predominantly ASCII**
(`query.is_probably_english`, >85% — the same threshold `translate_to_english`
uses, extracted so the two cannot drift):

| | |
|---|---|
| derivation costs | **12-50 s**, measured |
| what it buys on search terms | **nothing** — the deterministic fallback returned 1,508 hits across the same 28 sources with the same top results, against the LLM's 1,500 |
| what it uniquely buys | `intent` |

And when `english_query` is empty, `working_query` is **the user's own words**.
For an English question the route signals therefore read what the user actually
typed — better than a derived paraphrase, which came out eight different ways for
one question and flipped the route 6-in-8. For a non-English question the
English-only signals cannot match at all, so the route is `local` by
construction; that is the case worth paying for.

The plugin boundary still derives before calling in, because it also decides
whether the message is a knowledge question at all — a judgment about what the
user's *message* is, which the retrieval layer should not make on behalf of four
other callers. A request that arrives already `"derived"` is not derived again.

**Codex launch for query derivation (v0.85.6).** Extracting terms and intent
uses only the supplied message. For `curator.query_search_terms@v2`, the
Codex CLI runs with `--ephemeral` and disables `apps`, `plugins`, `shell_tool`
and `shell_snapshot` for that invocation. The same scope covers a JSON repair
and a failover to Codex. The `incurator` profile, read-only sandbox, configured
model and effort, prompt text, validation and provider attribution stay intact.
No MCP configuration is edited. Concurrent requests and subsequent answers,
query expansion and graph generation keep their normal launch settings.

If an older CLI rejects one of these extra options before execution and
produces no output, the backend retries the original command once without
the extra options. A missing executable, timeout, capacity refusal, partial
answer or other provider failure follows the existing failure and failover
policy. This change introduces no cache of terms or evidence.

The pack returns `english_query`: the funnel derives onto a local copy, so
callers that echo the query (`QueryOrchestrator`) must read it from the response
or they report a query the system never ran.

**Routing reads a derived INTENT, not keywords in a paraphrase (v0.65.0).**

The deterministic signals used to match `_EXPLORE_SIGNALS` / `_GLOBAL_SIGNALS`
against `working_query` — which is the boundary's *English paraphrase* of the
question, not the user's words. Measured before this changed: asking
"내 볼트 전체의 주제를 정리해줘" eight times produced eight different paraphrases,
and the route followed whichever synonym was sampled — `themes` and `summary` are
in `_GLOBAL_SIGNALS`, `overview` is not — so the **same question reached `global`
6 times and `local` 2 times**. Same input, different corpus, no way to tell from
the outside.

`curator.query_search_terms@v2` therefore states the message's **intent**
alongside the search query. `QueryRequest.intent` ∈ `QUERY_INTENTS`
(`lookup` | `synthesis` | `discovery`), or `""` when no derivation ran.

| intent | route, when its precondition holds |
|---|---|
| `discovery` | `explore` — needs `exploration_enabled` and `has_relations` |
| `synthesis` | `global` — needs `has_reports` |
| `lookup` | `local` |
| `""` or unknown | falls through to the existing signals |

**Intent is not route.** A route is the intent PLUS `policy.allowed_routes` PLUS
`GraphStatus`, and the model can see neither of the latter two. Emitting routes
from the prompt would hand the model a policy decision; emitting an intent keeps
the model proposing and the deterministic layer disposing. Every existing gate
still runs, and a precondition that is not met **falls through to today's path**
rather than erroring.

An unknown intent string matches no branch and is therefore inert — a rogue value
degrades to the previous behaviour instead of misrouting.

### What every query trace records about the derivation (v0.67.0, extended v0.71.0)

`retrieval_trace.context_service.derivation` states, per query:

| field | values | meaning |
|---|---|---|
| `status` | `"derived"` \| `"fallback"` \| `"unset"` | whether a derivation ran, and whether it succeeded |
| `search_query_empty` | bool | whether it produced no search terms |
| `routing_intent` | `""` \| `lookup` \| `synthesis` \| `discovery` | the intent it stated |
| `is_knowledge_question` | `true` \| `false` \| `null` | whether a classification judged the message to ask for stored knowledge — `null` means **nobody classified it** (v0.81.0) (v0.71.0) |

**`is_knowledge_question` has three values, and the third is not decoration.**
It was a `bool` defaulting to `true`, so a message nobody had classified
*asserted* that retrieval was wanted. Two consequences, both measured:

- The funnel classifies only when the question is not already English (the cost
  gate above `derive_search_query`), so an English message is never classified
  on any path — the trace claimed `true` for a verdict that was never sought.
- `plugin_api/context.py` classifies unconditionally and refuses retrieval on a
  `false`; the funnel did not. The same message therefore got two different
  answers depending on which surface asked.

From v0.81.0 the field is `true` / `false` / `null`, defaults to `null`, and the
funnel **refuses retrieval only on an explicit `false`** — never on `null`,
which would break every ordinary English question on the CLI and MCP paths.
Because `null` is falsy in Python, the branch is written `is False` and a test
walks the source tree to keep it that way.

**A verdict is adopted only from `status == "derived"`.** On the provider-failure
path `derive_search_query` returns `bool(terms)` from scraped fallback terms —
a guess, not a classification — and `_fallback_search_terms` drops single
characters, so a maths-heavy message scrapes to `""` and the guess becomes
`false`. Measured: `L^T M(Q)L = 0` and `A B C` both scrape to `""`. Gating on
that would turn a provider outage into "not a knowledge question" and return an
empty pack naming the wrong cause. A fallback verdict is recorded as `null`.

**Every boundary that classifies applies the same rule.** `plugin_api/context.py`
serves the popover and sidechat, and it read the verdict with **no `status`
check at all** — so a provider outage on a terse or symbolic message returned an
empty pack for a real question on the two surfaces a reader actually uses. A
boundary refuses retrieval only on a verdict from `status == "derived"`, and
declares `is_knowledge_question` on the request only when one ran. The rule is
normative for any future boundary: the funnel cannot re-derive what a boundary
already discarded.

**Known gap.** An English `translate this: <body>` sent through `wiki query`,
the two MCP tools, or `plugin query` is still never classified, because no
boundary on those paths classifies and the funnel's gate is scoped to non-English
input for cost reasons. The popover and sidechat go through
`plugin_api/context.py`, which classifies every message regardless of language,
so the surfaces a reader touches are covered — for every message a
classification actually reached. When the provider fails there, nothing is
classified and retrieval proceeds, which is the correct behaviour and not a gap.

**Why `status` exists as a separate field.** *"A derivation ran and legitimately
found no search terms"* and *"no derivation ran at all"* both store
`english_query == ""`. Those are different facts, and confusing them has a cost
on record: two single-run observations of one question showed an empty derived
query, and a routing design was built on the premise that empty was a stable,
deliberate signal. Eight runs of the same question gave **0/8 empty** and a
**6-in-8 route flip** instead — an entirely different bug. One sample was
mistaken for a property, twice, because nothing stored enough to check. `status`
is what makes it checkable; `question_hash` groups the repeated runs.

**`"fallback"` is a third value, added in v0.68.0 after it cost a silent
failure.** When the provider fails, `derive_search_query` degrades to
`_fallback_search_terms`, which keeps the letters and digits of **any** script —
so a Korean question comes back as Korean, with `is_knowledge_question=True`. The
plugin boundary then set `english_query_status = "derived"` unconditionally, and
the entity-seeding warning was scoped to `"unset"`, so it was **suppressed**:
English-only seeding matched nothing and said nothing.

A status that can only say *derived* or *nobody derived* cannot express *somebody
tried and failed*, which forced the caller to pick one — and it picked the one
that disabled the alarm. `"fallback"` warns exactly as `"unset"` does.

**It is `routing_intent`, not `intent`, on purpose.** `retrieval_trace["intent"]`
already exists in the same document and is `ExpandedQuery.intent`
(`definition` | `comparison` | `procedure` | `default`) — the keyword-cue
detector that steers query *expansion*. Different mechanism, different
vocabulary, and the two must not collide on one key.

`wiki inspect answer <QTR-…>` prints the route reason and this block; `--json`
carries the full structure.

v1 of the contract stays registered so historical `prompt_runs` rows resolve; the
registry returns the highest version for a bare lookup, so no call site changed.

Routes and selection rules:

- **source-section** — a question scoped to a known source/section id. Answers
  from source spans of that source.
- **local** — entity/fact questions. Resolve query entities (lexical + vector +
  graph), expand to related claims/concepts/spans, build a bounded context pack,
  answer with `curator.query_local_answer`.
- **global** — broad workspace/vault synthesis. Lead with the shared **L4
  Synthesis** nodes (the highest-level standing evidence; SCHEMA §11.11), back them
  with the community reports they distil, run map/reduce with rated intermediate
  points, backfill with source spans, answer with `curator.query_global_reduce`.
  This is the dynamic **Curation lens** in action: it selects/recombines L3+L4
  nodes per query and is never stored.
- **explore** — insight discovery ("what else", "find connections", "new
  insight"). Build a primer from L4 synthesis nodes + community reports, generate
  follow-up questions (`curator.query_explore_expand`), run local searches per
  follow-up, build a memory-path-backed exploration tree, return ranked **insight
  candidates** as provisional (not truth).
Rules:

- An explicit `--mode` wins when the policy allows it; a disallowed mode returns a
  clear error rather than silently downgrading.
- When the graph is incomplete (no entities/relations/reports yet), the
  orchestrator falls back to DB-native retrieval and records a warning in the
  trace. The fallback is FTS5 + available chunk vectors + RRF over authoritative
  DB records, not an external binary.
- Every query produces a `QTR-` query trace carrying `route`, `route_reason`,
  evidence (`source_span_ids`, `community_report_ids`, `synthesis_node_ids`,
  `memory_path_ids`), `prompt_trace_ids`, `insight_candidate_ids`, latency, and
  warnings. The trace is persisted in `query_traces` for every
  `QueryOrchestrator` run, including CLI, MCP, plugin query, plugin quick-query,
  and explore surfaces. These fields are returned in the query JSON (CLI
  `--trace`, plugin, MCP).
- For ContextService-backed answer routes, plugin and MCP query JSON also
  return the selected `pack_id`, `snapshot`, and `budget` used for synthesis;
  degraded routes that have not migrated to ContextService return `null` or omit
  those fields instead of fabricating empty placeholders.
- The `fetch_context` surfaces (MCP `curator_fetch_context` and hidden
  `wiki plugin context fetch`) return the same curated evidence pack — including
  `synthesis` items and `synthesis_node_ids` — WITHOUT a synthesized answer, for
  reasoning agents and the Obsidian provider path that have their own LLM.
- For Obsidian sidechat, the fetched pack is retained on the local trace payload
  as `context_pack`. Sources & Trace renders this exact pack's route, pack id,
  snapshot id, budget, coverage/degraded state, evidence item summaries,
  locators, expansion handles, verification handles, and omitted `next[]`
  handles instead of reconstructing provenance from ids alone.
- Sources & Trace locator rows are actionable: vault locators open the target
  `relpath` plus heading or block anchor when present, and external locators open
  `external_uri`. Desktop clients open local external files through the system
  handler (Electron `shell.openPath`) rather than browser `window.open`.
  Expansion and verification buttons call hidden plugin JSON operations
  (`wiki plugin context expand` / `wiki plugin context verify`) with the
  displayed pack id and snapshot id. Successful verification replaces the
  matching displayed item in the retained context pack before re-render.
  Snapshot conflicts remain visible as degraded/refetch-required state. The
  plugin preserves the conflict metadata, offers a refetch action, and replaces
  the displayed pack with a fresh
  `context_fetch` result for the original question; it must not merge evidence
  from different snapshots.
- The v0.2.2 language bridge (§11 inherited) is unchanged: detect latest-input
  language, reason in English, answer in the detected language; bridge fields stay
  response/trace-only and are never persisted.

## 18. Backprop Classification And Insight Lifecycle

v0.3.1 routes feedback through an explicit classifier before any patch.

### 18.1 Classification

`curator.backprop_classify` classifies each feedback/change event into exactly
one of:

- `correction` — a generated artifact misread its evidence. Patch the generated
  knowledge unit/entity/relation/report/synthesis node, invalidate dependents,
  preserve source text.
- `contradiction` — two sources/artifacts conflict. Record it, flag both sides,
  surface it in query, inspection, and audit outputs, and require review before any merge that would erase the
  disagreement.
- `derived_insight` — a later interpretation not stated by the source. Create an
  `insight_candidates` row; never write it into the originating source's L1.
- `style_only` — presentation change, no claim change. Update the artifact if
  allowed; do not trigger graph rebuild.
- `promotion_request` — the human wants an artifact to become durable knowledge.
  Requires explicit approval; writes only `02_Wiki/`.
- `ambiguous` — set `status='needs_review'`; do not patch.

### 18.2 Proposal Classification And Review

- `curator_propose_correction(node_id, correction, workspace_path)` runs the
  classifier and returns the classification, recommended action, affected
  generated node ids, review requirement, trace id, and any provisional insight
  candidate.
- A proposal never overwrites source truth or generated nodes automatically.
  Any patching action requires a separate reviewed workflow.

### 18.3 Promotion

- Promotion writes only to `02_Wiki/` and sets `is_verified_by_human=true` for the
  promoted artifact only, never for every cited node.
- `insight_candidates.status='promoted'` is set only by an explicit promotion.

## 19. Source Truth Protection (Behavior-Level)

Enforced across every v0.3.1 flow (extraction, query, explore, backprop,
promotion):

- The Curator never edits `03_Notes/`, `04_Resources/`, or `06_Archives/`.
- A derived insight is never backfilled into the originating source's L1 context
  or into a `source_supported` knowledge unit. It lives as a `derived_insight`
  unit and an `insight_candidate` until explicitly promoted.
- Community-report confidence and memory-path scores are retrieval aids, not human
  verification.
- If a derived insight needs a durable source, it must come from a promoted
  `02_Wiki/` note, a conversation artifact, or an explicit human-created source —
  never from rewriting an existing source map.

## 20. CLI / MCP / Plugin Surface (v0.3.1)

The same backend service functions power CLI, MCP, and plugin JSON. MCP is the
external-agent interface; the plugin uses local `wiki plugin …` JSON commands and
runtime snapshots for same-device flows (the v0.2.2 separation in §11.3 is
retained).

New human CLI commands:

```text
wiki prompt list | show PROMPT_ID | trace TRACE_ID | eval
wiki query "..." --route auto|local|global|explore|source-section [--trace]
wiki inspect synthesis SYN-... [--json]
wiki inspect report REP-... [--json]
wiki inspect answer QTR-... [--json]
wiki insight list --workspace PATH | show INSIGHT_ID | promote INSIGHT_ID
```

New hidden plugin commands:

```text
wiki plugin curate plan --workspace-path PATH --json
wiki plugin prompt trace --trace-id ID --json
wiki plugin insight list --workspace-path PATH --json
wiki plugin insight promote --insight-id ID --workspace-path PATH --json
wiki plugin synthesis list --workspace-path PATH --limit N --json
wiki plugin synthesis show --synthesis-id SYN-... --workspace-path PATH --json
```

New/updated MCP tools (external-agent safe; they call shared services, not
duplicated logic):

```text
curator_plan_workspace(workspace_path)
curator_explore(query, workspace_path="")
curator_get_prompt_trace(trace_id, workspace_path="")
curator_list_insight_candidates(workspace_path="", status="pending")
curator_promote_insight(insight_id, workspace_path="")
curator_validate_curate_spec(workspace_path)
curator_propose_correction(node_id, correction, workspace_path="")
```

`curator_propose_correction` runs the backprop classification lifecycle and
returns a recommended action, affected node ids, and any provisional insight
candidate. `curator_update_node` is disabled and non-mutating. Neither endpoint
directly edits read-only source truth.

`curator_query` returns the v0.3.1 trace fields additively: `route`, `trace_id`,
`prompt_trace_ids`, `source_span_ids`, `community_report_ids`, `memory_path_ids`,
`insight_candidate_ids`, and the existing `answer`/`trace`. Under the Plan F
ContextService contract, L3-complete synthesized answers also expose the exact
ContextService `pack_id`, `snapshot`, and `budget` used for synthesis inside the
returned trace, while the root `QTR-*` stores the same pack/snapshot and a
`synthesis` child action. As of v0.20.0 every served route — including `explore`
(§31.8) — grounds on the ContextService pack path, so `pack_id`, `snapshot`, and
`budget` are always populated; the `null`-metadata path for un-migrated routes is
retired.
For successful synthesized answers, result-level and query-trace
`source_span_ids` are the spans the validated prompt output reports as cited by
the answer. The full retrieved ContextService pack remains available under
`retrieval_trace.context_service` and, for plugin-backed calls, `context_pack`.

If answer synthesis fails validation after a ContextService pack is selected, the
result-level and root query-trace **retrieval provenance arrays are preserved**
(the evidence was retrieved and packed), exactly as the `explore` route preserves
them on its own synthesis failure. Only the answer itself is absent. The failure
is recorded on the `synthesis` child action as `synthesis_status=failed` with
empty `cited_source_span_ids` (the answer cited nothing), so evaluation can
distinguish a synthesis failure from a recall=0 retrieval failure without the
retrieval provenance being erased.

### 20.1 Synthesis Audit Reports

A synthesis audit report is a deterministic inspection payload for proving how a
generated L4 synthesis node, L3 community report, or query answer is grounded.
It is an export/inspection surface only: building an audit report must not call an
LLM, mutate repo-cache `state.sqlite`, rewrite projection markdown, or mark any
artifact as human verified.

Audit reports hydrate the evidence chain that already exists in the DB:

- L4 `synthesis_nodes` (`SYN-`) with title, statement, confidence,
  `prompt_run_id`, `community_report_ids`, and `source_span_ids`;
- L3 `community_reports` (`REP-`) with findings, entity ids, relation ids,
  prompt trace, dependency hash, and cited source spans;
- L3 graph entities and relations named by those reports;
- L2 `knowledge_units` (`KNU-`) whose `source_span_ids` intersect the audited
  source spans or whose ids are reachable from the audited entities;
- L1 `source_spans` (`SPAN-`) with source path, page/section metadata,
  `content_hash`, and text preview;
- prompt traces (`PTR-`) for synthesis/report/unit generation when present;
- query trace (`QTR-`) evidence when inspecting an answer.

The payload must include `warnings` instead of crashing when references are
missing or stale. Required warnings include missing synthesis/report/span rows,
missing prompt traces, unresolved graph endpoints, stale dependency hashes, and
weak grounding when a generated artifact has no cited source spans. Staleness is
computed from `artifact_dependencies.dependency_hash` where dependency rows
exist, and from `dependency_hash` fields on reports/synthesis nodes when the
audit cannot resolve a finer dependency edge.

Report selection remains conservative in this milestone. Global query answers
may continue to use the existing community-report set, but the persisted
`QTR-` must record the selected synthesis/report ids and any excluded stale
reports. Algorithmic upgrades such as modular community detection or DRIFT-like
exploration trees are deferred until audit/export surfaces prove the existing
pipeline.

## 21. Testbed Validation (v0.3.1)

The default scenario is `tests/scenarios/complex_math_backprop` (ResNet / Neural ODE).
Beyond the v0.2.2 smoke (§14), v0.3.1 validation must show:

- original ResNet source claims remain `source_supported` only;
- the later Neural ODE interpretation becomes a `derived_insight` / insight
  candidate, not a rewrite of the original ResNet L1;
- a global query uses a community report;
- an explore query returns a memory path between residual learning and Euler
  discretization;
- backprop classification does not rewrite the original L1;
- prompt traces are visible for generated artifacts.

If LLM, embedding, query-expansion, or reranker dependencies are unavailable,
deterministic tests, prompt validators, and the `local_slm_simulator` role still
run, and the exact blocker is documented; the scenario is not reported as passed.

## 22. Compile Model: DB Source Of Truth, Derived Markdown Projection

v0.3.1 makes the Curator a compiler whose intermediate representation is the DB
and whose L1–L3 markdown pages are a derived, disposable search corpus. This is
grounded in `docs/philosophy/ABOUT.md` (".curator/ = Database for search and
reasoning"; Curator = Knowledge Compiler; Forward/Backward pass).

### 22.1 Forward Compile Flow

```
Raw source
  └─ parse (deterministic, NO LLM, instant)
       → DB: source_spans                          (L1)
       → emit .curator/Collections/01_Contexts/CTX-*.md   (derived projection)
  └─ LLM refine (local SLM / non-reasoning model)
       → DB: knowledge_units                        (L2)
       → emit .curator/Collections/02_Atoms/ATM-*.md      (derived projection)
  └─ LLM + embeddings
       → DB: graph_entities, graph_relations, community_reports   (L3)
       → emit .curator/Collections/03_Concepts/CON-*.md   (derived projection)
  └─ LLM synthesize (cross-community, source-grounded)
       → DB: synthesis_nodes                        (L4 Synthesis, shared)
       → emit .curator/Collections/04_Synthesis/SYN-*.md (derived projection)
  └─ DB-native search index update
       → search_documents/search_chunks, FTS5, chunk embeddings
  └─ query/curate: typed expansion + FTS5 + chunk vectors + RRF + configured rerank
       plus DB graph traversal (HippoRAG)
       → dynamic Curation lens over L3/L4 (per workspace/query, never stored)
```

Rules:

- The DB is the single source of truth. L1–L4 markdown is emitted FROM the DB and
  is never edited as truth, so there is no DB↔file drift.
- **L4 Synthesis** (`synthesis_nodes` / `SYN-`) is a shared, workspace-INDEPENDENT
  layer distilled from all community reports (the "synthesis"/permanent-note tier
  of other LLM wiki repos). It is generated wholesale and content-addressed by the
  report-corpus hash, so it is skipped when nothing changed and regenerated
  entirely when any report changes (`compile_global_l3` → `generate_synthesis`).
  The skip requires a complete, current layer. Earlier versions cleared the
  layer and wrote each node in its own commit, so an interrupted run could
  leave survivors that all carried the current corpus hash and would otherwise
  be read as finished forever. The stored hash therefore records
  the layer's intended cardinality (SCHEMA §20.4b), and a node count that does
  not match forces regeneration. Rows written before that rule carry no
  cardinality, which reads as unknown rather than current, so a vault frozen by
  the earlier behavior regenerates exactly once.
  Since v0.85.2 the writer replaces the layer in one transaction (§27.5).
  Each ready report in the synthesis input lists its own supporting span IDs
  alongside its title, summary and prose. The full list of allowed IDs still
  bounds the response. With ready reports, the writer accepts between one
  and the requested maximum number of insights. Each needs a nonblank title
  and statement and at least one explicit citation. Every cited ID must be
  nonblank and belong to the ready reports. A single violation rejects the
  replacement before any layer or page is removed. Rebuilding from existing
  atoms keeps the previous SYN pages on a skipped or failed refresh. Current
  evidence checks still exclude a stale layer. With no ready reports the
  writer clears the obsolete synthesis without calling the model.
  The per-workspace **Curation lens** sits ABOVE this layer: it selects and
  recombines L3/L4 nodes at query time and is never persisted (see SCHEMA §11.11).
- L1 (source_spans / CTX) is deterministic structure preservation, not
  refinement. It must not require an LLM (the v0.2.2 instant-L1 guarantee holds).
  Knowledge refinement happens at L2/L3 via the LLM prompt families.
- The emitted markdown is an Obsidian convenience projection, not the search
  corpus. Search reads DB-native `search_documents`, `search_chunks`, FTS5 rows,
  and chunk embeddings.
- Query expansion and reranking are v0.3.2 quality requirements. If a configured
  query-expansion model or reranker is unavailable, the query may proceed through
  deterministic expansion and RRF-only order, but the trace must explicitly record
  the degraded stage.

### 22.2 Backprop Re-emission (Loss Signal → Backward Pass)

- `curator_propose_correction` lets external agents submit correction proposals.
  It classifies each proposal (§18), returns the recommended action and affected
  node ids, and may create a provisional insight candidate. It does not patch
  generated nodes automatically; ambiguous changes require review.
- `curator_update_node` is disabled and non-mutating.
- Backprop is **correction-driven and independent of query artifacts**. Any
  approved follow-up patch must protect source truth and human-verified
  `02_Wiki/` promotions.

### 22.3 Directory Roles (Two-Track)

- `.curator/` — AI-Only Space: the derived `Collections/` Obsidian projection,
  `settings.yml`, the routing/ledger/log markdown, the cross-device sync journal,
  and `runtime/` snapshots. Hidden; not a user concern.

  **`state.sqlite` is NOT here**, despite this section having said so until
  v0.70.0 while every other section in this document said "repo-cache
  `state.sqlite`". It is machine-local, at
  `<repo>/.cache/vaults/<sha256(resolved_vault_root)[:16]>/state.sqlite`
  (`config.py::WikiPaths.state_db`), and it is deliberately outside the vault so
  Syncthing never has to reconcile two devices writing one SQLite file.

  The contradiction was not harmless: a 0-byte legacy stub can sit at
  `<vault>/.curator/state.sqlite`, so following this section finds a file, opens
  it, reads zero rows, and concludes the vault was never ingested.
- `02_Wiki/` — Human-Only Space: explicitly promoted human knowledge only.
- `wiki reset` may delete the entire derived `Collections/` projection because it
  is rebuildable from the DB (and the DB from source truth).

## 23. v0.3.2 DB-Native Search Providers, Traces, And Dashboard Actions

### 23.1 Provider Contracts

v0.3.2 introduces backend-owned providers for:

- **embeddings**: `embed(texts) -> list[float32_vector]`
- **query expansion**: plain question + route/context -> typed `lex` / `vec` /
  `hyde` expansions
- **reranking**: query + best candidate chunks -> relevance scores/order

The active provider, model, dimension, and degraded state must be recorded in
runtime status and query traces. Generic chat-model reranking is a degraded
fallback only; the parity target is a search reranker/cross-encoder or validated
search-fine-tuned local model. Query expansion and reranking are quality
requirements: when unavailable, the trace must say exactly what was skipped and
which deterministic fallback ran.

The default v0.3.2 search model profile is local-first and llama-cpp based:
`llama-cpp::qwen3-embedding-0.6b` for chunk embeddings and
`llama-cpp::qwen3-reranker-0.6b` for answer-path reranking. Implementations must
validate installed GGUFs with a live smoke check before using them for parity
claims; if validation fails, search degrades to FTS5/RRF with explicit warnings.
The optional local query-expansion GGUF provider uses structured
lines (`lex:`, `vec:`, `hyde:`) and must remain fail-safe; if it is absent or too
slow, the chat-client expander or deterministic Tier-1 expansion remains valid.
Before loading llama-cpp search GGUFs, Incurator should issue a best-effort
Ollama `keep_alive=0` unload request for configured Incurator Ollama LLM models
to reduce VRAM contention. It must not unload arbitrary Ollama models belonging
to other applications by default.

### 23.2 Retrieval Trace Contents

Every `QTR-` trace must persist enough retrieval metadata for debugging and
dashboard display:

- deterministic and model-generated expansions
- rejected malformed expansions
- FTS candidate ids and ranks
- vector candidate chunk ids and scores
- RRF contribution list (`source`, `query_type`, rank, weight, contribution)
- reranker provider/model, best chunks, scores, and degraded reason if skipped
- selected evidence ids used by synthesis

Raw prompt bodies are not required in `query_traces`; prompt-level hashes and
validator status remain in `prompt_runs`.

### 23.3 Plugin Dashboard Click-To-Use Commands

The hidden same-device plugin command namespace gains:

```text
wiki plugin trace list --workspace-path PATH --limit N --json
wiki plugin trace show --trace-id QTR-... --workspace-path PATH --json
wiki plugin synthesis list --workspace-path PATH --limit N --json
wiki plugin synthesis show --synthesis-id SYN-... --workspace-path PATH --json
wiki plugin insight show --insight-id INS-... --workspace-path PATH --json
wiki plugin insight reject --insight-id INS-... --workspace-path PATH --reason TEXT --json
wiki plugin correction propose --node-id ID --correction TEXT --previous TEXT --workspace-path PATH --json
```

Dashboard trace/insight actions must call backend commands. The plugin must not
edit repo-cache `state.sqlite`, `.curator/Collections/`, `03_Notes/`,
`04_Resources/`, `06_Archives/`, or runtime snapshots directly. Insight promotion
requires explicit confirmation and writes only to `02_Wiki/`.

Dashboard synthesis actions are read-only. The Synthesis/Graph view lists recent
L4 `SYN-` nodes and opens `wiki plugin synthesis show` details so the user can
inspect the L4→L1 evidence chain without manual SQLite access.

## 24. Git Integration (v0.5.3)

### 24.1 Local Git Only — No `gh` Dependency
The system uses the local `git` binary only. It has **no** GitHub CLI (`gh`)
dependency: `setup.sh` does not install `gh`, the plugin has no GitHub
sign-in/out UI, and `git_manager.status()` exposes no GitHub-account fields.
Authentication for pushing over HTTPS, if used, is handled by the user's normal
git credential helper, outside Incurator. The plugin **must not** store OAuth
tokens internally.

### 24.2 Status, History, And Push Workflow
The plugin UI **will not** expose manual `Commit` or `Push` buttons. Git
operations are mediated through sidechat and hidden backend JSON commands
implemented by `git_manager.py`.

The default workflow assumes the vault may already have scheduled commit jobs.
Therefore sidechat requests such as `push해줘` must push existing commits rather
than creating a new commit first. Explicit commit requests may call a guarded
commit primitive, but commit creation is not the default sync path.

The backend exposes:

```text
wiki plugin git status --json
wiki plugin git log --limit N --json
wiki plugin git diff --stat --json
wiki plugin git history --file-path PATH --query TEXT --limit N --json
wiki plugin git push --json
wiki plugin git commit --message TEXT --json
```

`git history` is used for Markdown selected-text/file history questions. It
searches the active file's history for the selected text or a normalized excerpt,
then returns matching commits and capped patch snippets. Paths outside the vault
root are rejected.

`git push` refuses unsafe states: no repository, no upstream, conflicted working
tree, branch behind/diverged from upstream, or missing `git`. It must not merge,
rebase, or commit implicitly.

### 24.3 State Exclusions
Git's own ignore rules are authoritative. Backend Git operations must stage or
inspect files according to `.gitignore`; ignored files are not added. The
`.curator/` directory and local SQLite/vector/search indexes should be excluded
from Git tracking. If `.curator/` is not ignored, status returns a warning rather
than silently editing `.gitignore`.

## 25. Failure Atlas Diagnostic Contract (v0.6.0)

v0.6.0 is a diagnostics-only release: it changes **no** runtime behavior,
schema, or API. It freezes the Program-1 truth contract for the RAG & Knowledge
Quality Stabilization program as a versioned Failure Atlas.

- The atlas contract, case records (F1–F13), evaluation baseline, frozen
  fixture corpus, and qrels live in `docs/specs/failure_atlas/`
  (`FAILURE_ATLAS.md` is the contract; `cases/F*.yml` are the authoritative
  machine-readable records).
- Every known end-to-end quality failure is classified
  (`reproduced`/`disproven`/`accepted`/`assigned`) with a minimal deterministic
  fixture, exact code boundary, capture-before-repair evidence, and a
  downstream owner (Plan D2, Program 2, or Program 3).
- Reproduction tests in `backend/tests/test_failure_atlas_repro.py` encode the
  contract mechanically: `*_baseline_*` tests assert the current defective
  behavior (they pass today and pin it), `*_oracle_*` tests assert the desired
  contract as strict xfail. Fixing a failure makes its oracle XPASS and fails
  CI until the fixer deliberately removes the marker and updates the atlas
  record in the same change — downstream programs cannot silently redefine an
  oracle.
- The deterministic retrieval baseline (lexical mode, frozen synthetic corpus)
  and the no-tuning holdout discipline are specified in
  `docs/specs/failure_atlas/EVALUATION_BASELINE.md` and enforced by
  `backend/tests/test_failure_atlas_eval.py`. Proposed thresholds in that
  document are not binding until user approval.

### 25.1 D2 Minimum Quality Observatory (v0.7.0)

- Search-hit evidence preserves the hydrated `source_span_ids` supplied by the
  DB-native engine.
- A query executed through `QueryOrchestrator` persists exactly one
  authoritative `QTR-`; the engine retrieval trace is embedded in that row
  rather than persisted as a disconnected second trace.
- Fine-grained retrieval evaluation reports Recall@k, MRR, top-1 citation
  correctness, citation completeness, provenance resolution, hard-negative
  outranks, indexed-character cost, and latency separately per query family.
- The frozen Failure Atlas holdout has one final valid no-tuning result after
  two transparently audit-invalidated methodology runs. CI validates the
  committed result and never reruns it.
- The tracked testbed template is the current-architecture F13 oracle and
  covers truth, DB-native retrieval, agent reuse, and incremental correctness.

## 26. Evidence Compiler Integrity (Plan B, v0.8.0)

v0.8.0 is the first Evidence Compiler Integrity release. It makes Markdown/PDF
source truth compile into stable, minimal, claim-level grounded L2 knowledge
without formula loss, unsupported broad-span grounding, duplicate
accumulation, stale records, or partial authoritative publishes. The frozen
schema names live in SCHEMA.md §20; this section freezes the behavior.
Owned failure-atlas cases: F6, F7, F10. F8 graph resolution stays with Plan C;
canonical F9 authored-note topology is specified in §27.3.1/§27.8;
F3/F4/F5/F11/F12 stay with Program 3.

### 26.1 Claim-Level Minimal Support Lifecycle

- Extraction (the versioned knowledge-unit prompt contract) must declare, per
  claim, the minimal span set that entails it, with roles
  `primary | contextual | formula`. The compiler persists these as
  `claim_supports` rows in the `unchecked` state.
- Support validation runs a deterministic STRUCTURAL gate first, then a
  calibrated model only to adjudicate what the gate leaves uncertain. The gate
  operates on the cited span's full source text (hydrated — never the 200-char
  `text_preview`), so it generalizes to any production claim. It is NOT a lookup
  against the labeled gold fixtures: `plan_b_compiler_gold.yml` is the test-time
  release oracle that scores the gate's accuracy, never a runtime table (a
  fixture lookup would overfit CI and leave real vaults unprotected). The gate
  yields one of three verdicts per claim:
  1. `verified` — the cited span structurally supports the claim. For
     formula-bearing claims, every claim formula is structurally present in the
     span (formula rule below). For text claims, the claim's salient
     content/entity terms intersect the span above the support threshold.
  2. `failed` — no cited span structurally supports the claim: zero/low entity
     intersection (the F6 wrong-real-span case) OR a formula that is absent from
     or altered relative to the span. Recorded with a reason and excluded from
     serving.
  3. `uncertain` — structurally plausible but ambiguous (heavy paraphrase or
     logical deduction). Escalated to secondary calibrated model validation,
     recorded with a `PTR-` validator trace; left `unchecked` when no model is
     available rather than promoted.
  A valid span id alone NEVER proves support (the F6 anti-pattern), and a
  semantic-similarity/NLI score alone NEVER verifies a formula.
- Formula structural rule (deterministic, no CAS): a claim's LaTeX formula —
  unescaped inline `$...$` or display `$$...$$` — is "present" in a span iff,
  after normalization (strip whitespace and spacing macros such as
  `\,`/`\!`/`\;`, while preserving grouping braces and non-alphabetic
  backslash escapes), its ordered token sequence is an exact contiguous
  subsequence of some formula in the span. This admits a faithful extracted
  sub-formula (`M` from `M = \int \rho dV`) while preserving operation
  direction, binding, and escaped-token distinctions: `a^b` ≠ `b^a`, `a-b` ≠
  `b-a`, `\frac{a}{b}` ≠ `\frac{b}{a}`, and `\{x\}` ≠ `{x}`. No commutative
  reordering is inferred without an AST/CAS. A central formula present in no cited span is
  `formula_status='missing'`; a structurally altered one is a `failed` support,
  never silently accepted. For a formula-only atomic unit with no prose terms,
  an ordered structural match is sufficient support; prose overlap is not
  required when there is no prose to score. If its formula is absent or altered,
  it routes to `uncertain` for P5 selective recovery rather than failing the
  prose-overlap gate. A claim with neither salient prose nor a formula fails as
  invalid/empty. Escaped currency/literal dollars (`\$`) are never formula
  delimiters. When multiple spans are cited, the verified `primary` support is
  the span with the highest `(matched claim formulas, prose term coverage)`
  score; this prevents a formula-only claim from binding to an arbitrary
  non-formula span. Textual support thresholds are evaluated independently
  against the maximum prose term coverage of every cited span, so a formula
  primary does not hide valid prose support in a contextual span. Claim support
  and formula preservation are independent status axes: an F6
  textual-grounding failure may still carry `formula_status='preserved_in_text'`
  when the cited span structurally contains the formula. Such a formula must not
  be mislabeled `missing` or routed to P5 recovery.
- A claim whose cited spans fail minimal-support validation is marked
  `support_status='failed'` with a reason; it is excluded from downstream
  compile stages and flagged by the compiler audit. Wrong-real-span citations
  remain audit telemetry and gold-fixture quality gates, but they do not create
  user-facing sync review items when the failed claim is already excluded from
  the served DAG.
- Evidence freshness: every audit pass re-compares `claim_supports.evidence_hash`
  against the cited span's current `content_hash`; a mismatch marks the
  support row and unit `stale`. Stale units leave downstream surfaces until
  re-validated against current source truth.
- Broad-fallback removal: no Plan-B-owned source-pair/L2 or non-graph
  generated-claim path may substitute an all-upstream-span set for missing
  claim-level support. Downstream compiler prompts receive claim-scoped
  evidence only. Graph/community-report fallback occurrences are measured,
  reported by the audit, and handed to Plan C explicitly.

### 26.2 Formula Lifecycle And Selective Recovery

- Formula-preserving distillation (adopted Plan E contract): every
  distillation stage carries an explicit preservation check — the formula set
  present in authoritative extraction must be a subset of
  distillation-visible evidence, or an explicit recorded exception
  (`omitted_incidental` with reason code) exists. Silent formula drops are a
  release-blocking defect. Visual recovery is NOT a substitute for this check.
- Central formulas survive in one of two valid forms (Arena decision 7):
  intact in the concise claim text (`formula_status='preserved_in_text'`), or
  exactly referenced formula evidence (`linked_evidence` + a `formula`
  support row). Destructive central-formula truncation in graph input and
  search materialization is removed. In particular, graph prompt batching may
  truncate oversized prose-only units, but never a formula-bearing statement.
- Community-report synthesis and query-answer prompts MUST preserve central
  equations, formulas, and code expressions exactly when they are needed for a
  finding, explanation, or answer; they may abstract prose, but not silently
  rewrite or drop the mathematical/code expression that carries the claim.
- Selective recovery runs only after a measured loss verdict
  (`fragmented | image_only | parser_omitted`) where parser output, raw text,
  and current extraction all either miss the region OR yield a
  structurally-invalid (garbled) rendering of it — `fragmented` is the
  present-but-corrupt case (e.g. a parser that drops `\nabla`/superscripts or
  splits a `$$` block), distinct from total absence. A P4
  `formula_status='uncertain'` verdict on a central formula (a claim-vs-span
  ordered-token mismatch on a lossy source, §26.1) is the upstream signal that
  routes a region into this classification; validated recovery then re-validates
  the owning claim (`uncertain` → `verified` against the recovered evidence, or
  `missing` if unrecoverable), never a silent flip to verified. Whole-corpus/
  every-page VLM processing is rejected **as an automatic recovery action**: the
  selective-recovery mechanism MUST NOT escalate to blanket page-VLM; it recovers
  only measured-loss regions. This constraint scopes the *recovery* path and does
  NOT govern a user-elected `vision_model` L1 extractor, which is a separate,
  upstream, opt-in extraction choice (§26.2a). Recovery output is additive
  (`source_spans.metadata.formula_recovery`, SCHEMA §20.4), labeled with full
  lineage, and lifecycle-gated (`candidate | reviewed | rejected`) — parseable
  LaTeX alone verifies nothing. The provider-free classifier emits no loss
  verdict from an expected formula alone: it requires measured corruption,
  parser/raw-text omission, or a rendered formula-region signal.
- The default recovery acceptance threshold is `0.80`. Below-threshold
  confidence, a missing validator trace, or a recovered formula that does not
  exactly match an owning-claim formula keeps the claim's
  `formula_status='uncertain'` and out of served formulas. An accepted reviewed
  candidate must re-run claim support against hydrated full raw-span text for
  every cited span plus additive recovered evidence before it can create linked
  formula evidence. Every hydrated text must match its cited span's content
  hash; stored previews are insufficient. A changed page hash invalidates
  exactly that page's candidates.

### 26.2a User-Elected Vision Extraction — `vision_model` / `latex_extract_model` (v0.23.0)

This is an **upstream, opt-in L1 extraction** path, distinct from §26.2's downstream
measured-loss recovery. It exists because pymupdf4llm text-layer extraction cannot
reliably reconstruct LaTeX for math; a user may elect a vision model to read the
rendered page instead.

- **Two optional config slots** (`llm`, `provider::model`, empty = disabled):
  - `vision_model` — heavy, layout-aware full-page model. Used by `add source` PDF
    ingest and standalone/markdown-linked image description.
  - `latex_extract_model` — light region-OCR model for the plugin's right-click
    **Convert-to-LaTeX** action. Resolution is
    `latex_extract_model → vision_model → (main chat model if vision-capable)`.
    (v0.28.0: the Cmd+Shift+X **chat snip** no longer routes here when the main
    chat model is vision-capable — see Interactive routing below.)
  - Both empty = pre-v0.22.0 behavior (pymupdf4llm ingest, main-model snip vision).
- **PDF dependencies.** The runtime requires both PyMuPDF and PyMuPDF4LLM below 2 for `fitz.open` and `pymupdf4llm.to_markdown`.
- **No implicit host OCR.** pymupdf4llm calls set `use_ocr=false`; missing
  Tesseract language data must not fail a text-layer PDF. OCR/vision work runs
  only through the explicitly configured slots above.
- **Interactive routing (v0.28.0).** The split depends on the surface:
  - **Right-click Convert-to-LaTeX** MUST call the backend `plugin pdf transcribe`
    resolver (it wants a clean LaTeX artifact, not a chat answer). The interactive
    transcribe prompt asks for exactly one `<transcription>...</transcription>`
    block; the backend normalizes the result by extracting that block when present
    and stripping common explanatory prose, labels, and fences before returning
    JSON to the plugin. **The block's contents are authoritative (v0.52.1):** the
    agentic-CLI banner filter — which drops standalone `codex`/`tokens used`/
    digits-only lines — applies only OUTSIDE the block, because a banner cannot
    occur inside one. Applying it within deleted real content: a lone equation
    number, a table cell, or a page number vanished from a faithful transcription,
    and an all-numeric selection normalized to nothing at all. When the model
    emits no block, the whole text stays subject to the filter, since a banner may
    then appear anywhere.
  - **A U+0000 in a PDF selection is an unmapped glyph, and the region carrying
    it MUST be read as an image (v0.52.3).** pdf.js emits U+0000 for a glyph
    whose embedded font has no usable `/ToUnicode` map — routine in LaTeX
    papers, whose Computer Modern subsets (CMMI/CMSY/MSBM) frequently ship
    without one. Measured on `3D Line Mapping Revisited` page 4, whose
    `AAAAAH+CMMI10` subset has no ToUnicode: the text layer for equation (3)
    contains **10 U+0000 and zero U+03BB** — every one of those is a lambda.
    The character is therefore not in the text layer at all; it exists only in
    the rendered pixels, and no text processing can recover it. When a selection
    carries any unmapped glyph, the plugin crops that region from the rendered
    page and transcribes the **image**, naming the count so the different route
    is visible. If the crop cannot be captured it reports that and stops: it
    MUST NOT fall back to the text, which is known to be missing those symbols.
  - **Deleting an unmapped glyph is forbidden.** v0.52.1 stripped control
    characters so `spawn` would stop rejecting the argv entry, which replaced a
    loud `TypeError` with silent corruption — the model transcribed an equation
    with every lambda deleted and a confidently wrong result reached the
    clipboard. Sanitization is now limited to **U+0000 only**, the single code
    point `spawn` rejects, and applies solely to paths that need prose rather
    than fidelity. Other C0 characters, DEL, and C1 are preserved: none of them
    break the process boundary, and removing a character the boundary would have
    accepted is data loss with nothing to justify it.
  - **The selection's geometry is measured while the selection is live.** The
    crop rect is captured at the same moment as the text — at menu-build time
    for the context menu, synchronously in the handler for the shortcut —
    because a menu interaction can collapse the DOM selection. Reading the rect
    when the menu item is clicked would let the routing decision and the
    captured pixels describe two different moments. Only the line rects whose
    vertical midpoint falls inside the anchored page are unioned, so a selection
    running onto the next page does not crop every unselected line down to the
    page edge.
  - **Failure reporting MUST name the actual cause.** Reporting a transcription
    that came back empty, or a refused clipboard write, as an LLM-provider
    misconfiguration sends the user to fix working config. The four outcomes —
    backend/provider failure, empty transcription, refused clipboard write,
    success — each get their own message. **A shared transcription helper must
    not impose one caller's wording on another (v0.52.3):** the crop helper's
    default failure text ends with "Attached crop fallback", which is true for
    the chat snip — the image really does stay attached to the message — and
    false for Convert-to-LaTeX, which attaches nothing and copies to the
    clipboard. Each caller supplies its own failure wording. For an explicit extraction slot, the backend selects
    `low` only when the resolved model declares it and otherwise omits effort;
    the final main-model fallback keeps its user-selected effort. For
    Antigravity, it passes the full prompt directly as the `agy --print` value,
    applies the exact resolved `--model`, and never substitutes provider
    scratch-workspace narration for selected prose plus LaTeX.
  - **Cmd+Shift+X "Snip PDF Region to Chat"** routes by the *main chat model's*
    vision capability (`modelSupportsVision`):
    - **Vision-capable main model** (antigravity / claude / codex CLI, or a vision
      Ollama model): the crop image is passed DIRECTLY to that same model through
      the chat CLI's scoped-Read image channel (see PLUGIN_SCHEMA "Interactive chat
      image channel") — there is NO separate `plugin pdf transcribe` round-trip.
      Rationale: in the default config the resolver's `main-if-vision` tail is the
      same provider CLI the chat already uses, so transcribing first is the same
      model invoked twice. The pymupdf text-layer `regionText` rides along as a
      caption so a weak/non-vision turn still has text. This intentionally reverses
      the pre-v0.28.0 rule that forbade attaching the crop image to the main chat
      model.
    - **Non-vision main model** (e.g. text-only Ollama): falls back to the
      `plugin pdf transcribe` resolver; the transcription text enters the chat
      context (image dropped), exactly as before v0.28.0.
  - The deferred transcription/image work runs AFTER the chat's "Thinking…"
    indicator is rendered, never blocking the Send action (fixes the v0.27.9
    residual freeze where the VLM `await` ran before any UI feedback).
- **Chat image channel & scoped Read (v0.28.0).** When a chat turn carries an image
  (Cmd+Shift+X crop, pasted image, or PDF-page capture) and the provider runs via
  CLI (`shouldUseCli`: antigravity/claude/codex), the image is written to
  `<repo>/.cache/cli/chat_images/<run-id>/` when a repo path is configured, or
  and the operation fails when the repo path is unavailable; the CLI is invoked with `Read`
  removed from its denylist plus `--add-dir <that dir>`, so the same model reads it —
  mirroring the backend transcribe path (`ClaudeCodeClient._run_with_image_path`).
  This grants the model scoped `Read` over the existing add-dir set (vault + Zotero +
  image dir) **for image-bearing turns ONLY**; text-only turns keep the hardened
  no-`Read` denylist verbatim. DB-scoped MCP curator tools remain available (denylist
  mode, not `--allowedTools`). Codex uses its native sandbox directly; other
  CLIs retain the OS wrapper (§13.6 in PLUGIN_SCHEMA). Nested Codex/OS sandbox
  initialization can fail before a vault read starts, so the plugin must not
  add that second layer. Codex write roots exclude external Zotero references. Temp PNGs are removed in a `finally`
  (guaranteed on success, error, and abort); stale `chat_images/*` dirs are swept on
  startup. No temp image survives a completed send.
- **Always-on when configured (per source).** When `vision_model` is set, each
  `add source` PDF page is rendered (PyMuPDF `get_pixmap`, bounded `vision_render_dpi`
  default 170 + `vision_max_image_px` default 1600 longest-edge with downscale) and
  transcribed to Markdown+LaTeX by the vision model; that becomes L1, recorded with
  `parser_used="vlm"` (SCHEMA). This is NOT a heuristic gate and NOT the §26.2
  recovery mechanism. Ingest uses `vision_model` ONLY — never `latex_extract_model`.
- **Resolver discipline (fallback only on empty, raise on failure).** The resolution
  chain advances ONLY when a slot is empty/unconfigured. A *configured* slot whose
  model is non-vision / unreachable / auth-failing **RAISES and HALTS** — it MUST NOT
  silently fall through to a heavier model (which would spike latency/cost and mask
  broken config). A configured-but-broken `vision_model` raises upfront and halts the
  `add` run (the user fixes config); it does not silently degrade the whole document
  to pymupdf4llm.
- **VLM L1 is not unconditional ground truth.** Per page, the pymupdf4llm text is
  retained as `parser_text` for audit, and a *transient* per-page VLM failure/timeout
  falls back to that page's parser text (logged + provenance-visible, never silent).
  The formula token cross-check (§26.1) still applies to VLM-authored L1; a VLM-only
  formula is never auto-promoted to `verified` outside the §26.2 evidence gate.
- **Cloud vision uses CLI subscription auth — NO provider API keys.** DeepSeek
  Flash accepts images in plugin chat only. The backend has no DeepSeek image
  extractor, so the Dashboard excludes it from new PDF ingest and region
  selections. A previously configured, unavailable ID stays visible until the
  user changes it. The backend still rejects unsupported extraction models.
  Transport:
  Ollama sends in-memory base64 (no disk); the agentic CLIs (claude, agy, codex —
  all live-verified) transcribe a temp PNG written under
  `.cache/vision_render/<run-id>/` and referenced by path to the CLI's vision-capable
  Read tool, then the output is normalized to clean LaTeX (strip `$$` wrappers, CLI
  banners, fences, commentary). Before any VLM transcription is cached or
  persisted as page/source text, Markdown image/link destinations that point to
  `.cache/vision_render` temp files are sanitized away while valid external URLs
  and vault-relative asset links are preserved. Temp PNGs are removed in a
  `finally` (guaranteed on success, exception, and timeout; per-run subdir wiped;
  stale dirs swept on startup; no leaks). Unsafe auto-approve CLI flags MUST NOT
  be passed.
- **Cost rail.** `vision_max_pages_per_run` (default ~300) bounds a single `add`
  run; beyond it requires explicit opt-in, with the remainder logged
  `vision_skipped` (never silently truncated).
- **Cache invalidation.** Per-page transcription is cached by
  `(page_content_hash, resolved_vision_model)`; switching the model in the Dashboard
  invalidates stale extractions and forces re-extraction on the next `add`/build.
- The §26.2 selective formula-recovery mechanism still runs on top of whichever L1
  was produced (VLM or pymupdf4llm) and still never performs blanket whole-corpus VLM
  as a recovery action.

### 17.1 The Internal Language Is English, Without Exception

- **Everything inside the system operates in English**: route selection, entity
  seeding, BM25/vector matching, ranking. Only the message the user typed and
  the answer they read are in their own language. `QueryRequest.english_query`
  is that internal form and `working_query` returns it.
- **The boundary derives it; callers do not supply it.** An invariant with no
  exceptions cannot be a parameter. `working_query` falls back to `question`
  when `english_query` is empty, so a caller that omits it silently makes every
  internal component read the original language — with no error and no warning.
  That is exactly how a Korean question came to be routed by English-only
  signals and seeded by a Latin-only tokenizer, returning none of the vault's
  233 community reports or 4 synthesis nodes.
- **Internal components must NOT be taught other languages.** Adding
  Korean/CJK/Cyrillic alternatives to the route signals would make the internal
  representation multilingual, obliging every future internal component to carry
  the same table and to be re-audited whenever a language is added. Translate at
  the boundary; keep the inside monolingual.
- **What is derived is a SEARCH QUERY, not a translation.** Translating the
  message is wrong for requests that actually occur: "이 문장을 한글로 번역해줘:
  <long body>" rendered into English becomes an English sentence asking for a
  Korean translation, which would then be routed and matched as though it asked
  something about the knowledge base; and a long pasted body would be translated
  in full at cost, none of it a query. The derivation extracts the short English
  terms to look up, bounded regardless of input length.
- **The same step decides when there is nothing to look up.** A message that
  asks for supplied text to be manipulated, or that needs no stored knowledge,
  yields `is_knowledge_question=false` and an empty pack with a stated reason.
  This is decided by reading intent, never by matching a list of trigger words —
  a word list is unmaintainable and fails on the first synonym.
- **Degradation is observable.** When derivation is unavailable the boundary
  falls back to the ASCII terms already present in the message — a real query
  for the mixed-script case common in technical vaults ("ellipsoid 형태의
  quadric") — and states that it did so.

### 26.2b Span-Level Extraction Loss Is Recorded And Reported (v0.49.0)

§26.2 governs *recovering* a measured loss. This section governs the case where
there is nothing to recover from and no claim to anchor to: the parser could not
read a region at all, so no text entered the pipeline and no knowledge unit was
ever created from it. The system's duty there is to record the loss and say so
— never to delete it silently.

- **The loss record lives on the span, not the claim.** `formula_status` is a
  property of a claim and has no value meaning "no claim exists". A region the
  parser could not read is a property of the SPAN. It is recorded as
  `source_spans.metadata.loss` (SCHEMA §20.4a), reusing the §26.2 verdict
  vocabulary (`image_only | fragmented | parser_omitted`).
- **A rasterized region is `image_only`.** When a PDF parser emits a
  picture-omitted placeholder in place of a region, the span carrying that
  placeholder records `verdict: "image_only"` with whatever geometry survived
  (width/height when the placeholder states them). Absence of geometry is
  recorded as absence, never guessed.
- **The marker must survive projection.** A loss record is worthless if the
  text the reader sees has the gap silently closed. Any projection that
  summarizes or previews span text — including the L1 CTX body built for
  `source_text_policy: on_demand` sources — MUST render a compact visible marker
  where an unreadable region was, rather than eliding it to whitespace. A reader
  (human or model) must be able to tell "nothing was there" from "something was
  there and could not be read".
- **Ingest and lint must report it.** `wiki add` reports the count of unreadable
  regions for a source it just ingested, and `wiki lint` reports affected
  sources with counts. Both name the remedy (§26.2a `llm.vision_model`). Neither
  may fire for a source that lost nothing — a warning that appears on clean
  input trains the user to ignore it.
- **Never assert a verified absence.** User-facing text — CLI, lint, and the
  prompt block that names unresolvable references — states that content
  *could not be read*, never that it is *absent from the document*. How
  exhaustively any surface searched varies by call site, and a confident false
  negative is the same wrong-context failure the fail-closed rules exist to
  prevent, merely relocated into prose.
- **Recording a loss is not recovering it.** Nothing in this section transcribes
  a region, schedules a provider call, or changes any `formula_status`. It makes
  an existing silent loss observable. Recovery remains §26.2, gated as written
  there.
- **Existing spans are reported without a migration.** A span already in the DB
  never acquires a stored record — `upsert_source_span` returns the existing row
  for an unchanged `(source_id, content_hash)`, so a re-parse does not refresh
  metadata. Reporting surfaces therefore ALSO recognize the parser placeholder
  still present in `text_preview`, and count a span carrying both signals once.
  Forcing a re-ingest to obtain the stored record is explicitly rejected:
  `wiki add --force` sets `l2_status` back to `pending`, which the next default
  `wiki build` selection picks up as a full L2/L3 rebuild of every source — an
  expensive, surprising consequence of asking to see a warning.
- **The record is backfilled in place instead (v0.52.2).** Recognizing the
  placeholder at every reporting surface kept `wiki lint` honest but left the
  stored record absent, and any consumer that reads the record rather than the
  raw text saw nothing. Measured on the reporting vault: **132 placeholder spans
  carrying 2 loss records between them** — the check worked and had never run on
  the corpus it was built for, because `classify_span_loss` is called only from
  the span *builder* and never revisits an existing row.
  `backfill_span_loss` closes this without the rejected re-ingest and without a
  schema change: the verdict is a pure function of text already stored, so it
  needs no provider call and no re-parse. It runs with the deterministic
  structural repairs in `wiki sync` (skipped under `--no-fix` / `--dry-run`),
  reports how many records it wrote, and is idempotent — a span that already
  carries a `loss` key is never rewritten, so a record written at ingest always
  wins over a backfilled one. A span whose `metadata` is unparseable JSON is
  skipped rather than replaced; destroying an unreadable record to add a
  readable one is a worse trade than leaving lint to detect it from text.
- **An unreadable region is served as a statement, never as the artifact
  (v0.52.2).** Every placeholder span is in the search index and can be
  retrieved. Before this, it reached the model as the raw parser string
  (`**==> picture [185 x 12] intentionally omitted <==**`), which conveys
  nothing, and the resulting answers hedged — *"I cannot retrieve the text of
  equation 29"* — without naming the cause or the remedy. Evidence assembly now
  substitutes a description that states what the region is, its geometry when
  the parser stated one, that no transcription exists, that the model must not
  guess at its contents, and both remedies (snip it, or configure
  §26.2a `llm.vision_model` and re-add). This withholds nothing: there is no
  text in such a span to withhold. The wording has ONE definition
  (`describe_span_loss`) so the CLI, the projection, and retrieval cannot drift.
  Retrieval also classifies from the stored text when no record is present, so a
  vault that has not run `wiki sync` since upgrading still gets a truthful
  answer rather than the artifact.

### 26.2c Derived LWW Revision For Mutable-Metadata Tables (v0.49.0)

Cross-device merge (§ sync) ranks two versions of a row by a per-table
last-write-wins column. That model assumes the column moves whenever the row
changes. `source_spans` breaks the assumption: it has **no `updated_at`**, its
`created_at` is immutable, and yet its `metadata` IS mutated in place — by
§26.2b loss records and by §26.2 formula-recovery candidates.

- **A table whose only clock column is immutable MUST derive its revision.**
  For `source_spans` the effective revision is the newest of `created_at` and
  every timestamp stored inside `metadata` (loss `classified_at`, each recovery
  candidate's `created_at`). Comparing the raw column instead makes two versions
  tie; the merge keeps the local row on a strict `>` comparison and the write is
  discarded with no error and no report.
- **The same derivation must be applied to BOTH sides of the comparison and to
  the export gate.** Deriving only the remote side ranks local and remote by
  different rules. Leaving the export gate on the raw column is equally fatal in
  the other direction: the writing device concludes it has nothing new and never
  offers the change, so the drop is invisible from both ends.
- **No schema change is permitted for this.** There is no runtime `ALTER TABLE`
  path, so an existing vault cannot receive a new column; a derived revision is
  the only mechanism that reaches vaults already in the field.
- **Ordinary rows are unaffected.** A span with no metadata derives exactly its
  `created_at`, so tables and rows without mutable metadata keep their previous
  behavior, and last-write-wins still applies — an older remote metadata write
  must not overwrite a newer local one.

### 26.1.1 Entity Descriptions Carry Meaning, Not The Name Again

- An entity `description` must state what the entity IS or DOES in terms a
  reader who does not already know it could use. It is the only text retrieval
  can match a question against, so a description that restates the
  `canonical_name` occupies a retrieval slot while carrying no meaning.
- Measured before the v2 extraction contract: 12 of 34 entities in served
  evidence packs (35%) were circular — "A method using 2D Gaussian Splatting",
  "The title of the scientific paper proposing 2D Gaussian Splatting" — with a
  ~10% floor across all 965 entities in the vault. The v1 prompt gave seven hard
  rules about relations, confidence, and span citation and said nothing about
  descriptions; its worked example showed `"description": "..."`.
- Changing prompt content requires a prompt **version** bump. `prompt_run_id`
  and `prompt_contract_version` are recorded against generated records, so two
  materially different prompts sharing one version makes that provenance false.

### 26.2.1 Claim Support Ranks And Labels; It Does Not Gate The Index

- **Every live knowledge unit on an authoritative generation is materialized
  into the search index, except those whose support check actively `failed`.**
  Support is a quality signal, not an admission gate.
- **`failed` is not a weaker tier and remains excluded.** It means the support
  check RAN and found the cited span does not support the claim — a detected
  hallucination. Such a unit already writes no atom page and never feeds graph
  extraction (§26.1); search is the one remaining place ungrounded content could
  leak back in. `unchecked` and `uncertain` are different: they mean the check
  never reached a verdict, usually because no calibrated validator is
  configured, and withholding them punishes the user for a missing config.
- Until v0.47.0 the materializer selected only `support_status = 'verified'`.
  Validating an `uncertain` claim requires a calibrated secondary validator
  (§26.2), and when none is configured the unit stays `unchecked` permanently —
  so a missing provider configuration silently removed knowledge from every
  route, every ranker, and every reranker, with no warning and no way for a user
  to discover it. Measured on a real 36-source vault: 1,701 of 2,799 live units
  (61%) were unreachable. 1,117 of those were merely `unchecked`; the remaining
  584 were `failed` and stay excluded. Note that 498 of the `failed` units carry
  `formula_status='preserved_in_text'` — the formula is verifiably present and
  only the prose-overlap bar rejected them. Those are false negatives, but the
  correct fix is at the support gate (§26.1), not by admitting `failed` to the
  index, which would also admit the 86 whose formula is genuinely `missing`.
- This is the same defect shape as the pre-v0.43.0 relation-corroboration gate
  (§27.2), and it takes the same resolution: an admission gate that should have
  been a confidence signal.
- **Ranking.** `verified` is unpenalised; `unchecked` and `uncertain`
  are multiplied down so they sort below comparable verified evidence. The
  penalty is deliberately gentle: a strongly matching unverified claim may still
  outrank a weakly matching verified one, because the alternative is serving
  nothing. The penalty is applied **before** ranking so it reorders results
  rather than merely relabelling them.
- **Labelling is mandatory.** Every evidence item carries `support_state`.
  Serving unverified knowledge without saying which claims are unverified would
  trade a silent omission for a silent overstatement, and the second is worse.
- The gates that remain correct are unchanged: retired units never serve, and
  staged or discarded generations never serve (§26.3).

### 26.3 Staged Compile Generations And Atomic Publish

- Every Plan-B-owned compile runs inside a `GEN-` generation
  (SCHEMA §20.3). Generation-owned claims/supports and serialized graph state
  publish in one DB transaction. Stable projection identity/DAG/dependency rows
  are completed in the recoverable post-publish phase; Markdown and search are
  disposable projections and are never promoted to authority merely because a
  file was written.
- Publish gate: the generation flips to `authoritative` only after the compiler
  audit validates required canonical rows, dependencies, and serialized graph
  output for its scope. Failed validation discards the staged generation; the
  prior authoritative generation, its projections, and its search state remain
  untouched and continue serving.
- **Layer status is computed by the compiler and by nothing else.** No other
  command may advance `l3_status`/`l4_status`. In particular `wiki sync` clears
  stale `layer_error` values but must not promote a status, and must never infer
  one from the presence of files on disk: the derived `Collections/` projection
  is disposable and the existence of a `CON-*.md` or `SYN-*.md` file says
  nothing about which source contributed to it. A status inferred from a
  filesystem glob is indistinguishable from a computed one afterwards, which
  destroys the very truthfulness the terminal statuses exist to provide. If a
  repair genuinely needs to advance a status, it belongs in the compiler's own
  re-run.
- Unchanged rebuild is idempotent: same source content + same prompt contract
  version reuses the authoritative generation's claim ids, hashes, dependency
  closure, and counts — no duplicate accumulation, no count amplification.
- **Visibility is gated at write/materialization time, not read time.** A
  staged generation's `knowledge_units` carry TEMPORARY ids and are never
  emitted as ATM projections, upserted into the graph, or materialized into
  search while staged. Query, evidence, and search surfaces therefore read only
  authoritative-generation rows by construction (they read what is
  materialized, and only authoritative generations are ever materialized).
  Served = authoritative-generation ∧ `support_status='verified'` ∧
  `retired_at IS NULL`; an authoritative generation MAY contain non-verified
  (unchecked/uncertain/failed/stale) units — they are stored and audited but
  never served (visibility no longer keys on `support_status` alone).
- **Copy-on-stage.** Graph extraction (LLM) runs during staging, but its
  entities/relations are NOT upserted then — they are serialized and persisted
  only inside the publish transaction (the `graph_*` tables carry no
  generation id, so an in-staging upsert would bypass the gate and dangle on
  discard). Stable-id reconciliation is DEFERRED to the publish transaction:
  the DB cannot hold both the authoritative `KU-1` and a staged `KU-1` (the id
  is the primary key), so staged units use temporary ids and the publish
  transaction merges each unchanged temp unit into its stable id, rewrites
  every downstream reference (graph entity/relation `knowledge_unit_ids`,
  `claim_supports`, `artifact_dependencies`, `dag_edges`) from the temp id to
  the stable id, and deletes the temp row.
- **Atomic publish order (single DB transaction):** temp→stable reconcile +
  downstream-reference rewrite → upsert the serialized graph against the final
  stable ids → flip `gen_S` to `authoritative` and the prior generation to
  `discarded` (retiring its unmatched units) → persist a pending projection
  marker. ONLY after the DB commits are ATM projections re-emitted and search
  re-materialized from the authoritative DB;
  the post-publish transaction first persists every missing stable
  `atom_node_id`, DAG edge, and artifact dependency before filesystem output.
  A materialization/filesystem failure does not discard or replace the already
  authoritative generation. It marks the source's L2 projection phase `error`;
  a process interruption leaves the pending marker intact. The next retry
  deterministically cleans orphan CTX pages and performs a full DB-backed
  ATM/CON/SYN and search re-emit without calling the LLM or minting another
  generation, then refreshes only the regenerated ATM/CON/SYN hash baseline and
  removes hashes for deleted orphan CTX pages. Preserved CTX hashes are not
  rewritten. Any partial files remain disposable and non-serving until that
  repair completes.
- **No zero-unit publish guard.** A SUCCESSFUL extraction that yields zero
  units is the correct, deterministic representation of an emptied or
  non-claim-bearing source and MUST publish — retiring the prior authoritative
  units so the index never serves deleted claims. A FAILED extraction returns
  an error and never reaches publish, so this introduces no silent loss; a
  zero-unit publish that retires one or more prior units is recorded as a
  non-blocking audit note.
- **Gate audits the to-be-published state.** For the DB-level re-publish
  (`recompile_source`), re-validation and the publish gate run together in ONE
  transaction: the gate's compiler audit reads the uncommitted re-validated
  rows, so it checks exactly the state about to be committed, never a
  pre-validation snapshot. This lets a re-validation HEAL a transiently-dangling
  support — it is re-written against the live span before the gate sees it,
  rather than blocking the republish — while a genuine structural break (an
  orphaned support no re-validation can fix) still raises and rolls the whole
  transaction back, leaving the prior authoritative generation byte-identical.

### 26.4 Source Edit/Delete/Split Reconciliation

- A source edit/delete/split triggers reconciliation over the complete
  measured downstream dependency closure (via `artifact_dependencies`):
  - unchanged claims (per `semantic_hash` candidates + validation) keep their
    ids and verified supports;
  - changed claims are re-extracted and re-validated within the new staged
    generation;
  - claims whose source basis disappeared are retired (`retired_at` set),
    never silently deleted; their dependents are invalidated and regenerated
    or retired;
  - stale spans of the edited source are reconciled (removed or tombstoned)
    instead of lingering beside their replacements (F7).
- Explicit local removal and an imported source tombstone execute the identical
  transaction. All generations in the source scope are discarded; its
  knowledge units retire; authored relations retire; extracted relation
  supports backed by the source become stale; affected relation/report
  lifecycle is rebuilt; and synthesis nodes whose live report/span closure
  changed are invalidated. Shared graph entities/relations survive only when
  another live source still supplies their provenance/support. Hard-deleted
  canonical rows receive portable tombstones, while device-local jobs and
  search rows are deleted/rematerialized without transport tombstones.
- Retained audit rows detach their nullable `source_id` when their source is
  removed, after dependency reconciliation in the same transaction. Knowledge
  units keep their retirement timestamp and compiler generations remain
  discarded; all other audit content survives. Export/import also detach an
  older terminal audit reference only when its parent is absent from the full
  source table/snapshot. An active orphan or malformed terminal marker still
  fails; a peer integer is never matched to an unrelated local source ID.
  Snapshot normalization does not rewrite the source database or snapshot file.
- Serving is independently fail-closed: source spans and knowledge units must
  join a live `sources` row. Ordinary graph entities must retain live provenance
  or active-edge membership; authored `vault_note`, `vault_asset`, and `tag`
  endpoints require active-edge membership even if an old provenance array
  remains. Thus an interrupted projection refresh or stale replay cannot make
  data from a deleted source searchable.
- `semantic_hash` proposes reconciliation candidates only; materially
  different claims/equations are never auto-merged. Stable-id reuse additionally
  requires exact statement equality after whitespace normalization; the lossy
  semantic hash or term-set normalization alone can never authorize reuse.
  Formula token arrays are structurally serialized in the normalized hash
  input, so adjacent tokens or separate formulas cannot collapse into a
  different formula structure.
- One-source mutation regenerates only the expected dependency closure —
  measured and asserted by tests, not assumed.

### 26.5 Compiler Audit Surface

- The audit is read-only and runs (a) as the staged-generation publish gate
  and (b) on demand via `wiki lint`, which gains a Compiler Integrity section
  reporting: unsupported/failed/stale claim counts, evidence-hash mismatches,
  broad-fallback findings (with Plan-C assignment for graph/report cases),
  orphan/staged leftovers, duplicate-claim candidates, and formula-status
  inconsistencies (SCHEMA §20.5 assertions).
- `wiki lint` exits non-zero when a release-blocking audit assertion fails,
  so CI and the testbed can gate on it. Release-blocking assertions are
  structural breaks in the served DAG: dangling support references,
  formula-status inconsistencies, or multiple authoritative generations for one
  source scope. Failed/stale/unchecked claims are excluded from serving and are
  reported as informational compiler telemetry, not sync review blockers.
  Existing lint checks are unchanged.
- Surface scope: CLI only in v0.8.0. No MCP tool schema changes and no plugin
  contract changes (PLUGIN_SCHEMA.md is intentionally untouched apart from the
  synchronized version title). MCP/plugin clients observe Plan B only through
  better evidence: full-span hydration (SEARCH_ENGINE_SCHEMA §10) and
  support/formula labels already carried on returned records.

### 26.6 Current-Schema State DB Boundary

The v0.88.0 lifetime contract requires explicit schema15 adoption. Ordinary
initialization accepts only a genuinely empty/new DB or an adopted schema15 DB;
it refuses older or nonempty unstamped databases before setup. A dedicated
adoption path validates schema14, records a coherent backup and preserves
diagnostic provenance before setting version15 in the migration transaction.
No ordinary status/query/service startup constitutes migration authorization.
On an empty database the first writer rechecks compatibility and commits
the new tables, indexes, triggers and version stamp together. An interruption
before commit leaves creation safe to retry. Readers opening a healthy current
database can still proceed while another connection holds the WAL writer lock.

From v0.82.7, both connection entry points check an existing schema stamp before
application schema setup, trigger refresh, journal-mode changes or stamping. They
refuse a newer version with an upgrade instruction, and refuse malformed or
multiple version rows instead of overwriting them. Before schema 15, this guard
also allowed empty version tables, missing stamps and compatible older versions
through setup. Those cases now require the checks above.
On rejection no application data/schema or journal policy is changed. SQLite
may create/manage read coordination sidecars; this is not a filesystem inspection
API. A production schema migration still requires quiescing existing writers
and upgrading incompatible binaries; the guard cannot retrofit older releases
or protect calls using a connection opened before a concurrent migration.

As of v0.33.0, runtime DB initialization no longer carries the historical v8/v9
automatic migration rehearsal path. `init_db()` and `connect()` create or open
the current schema directly and stamp the current `SCHEMA_VERSION`; unsupported
pre-v12 `state.sqlite` files are not upgraded in place. The supported recovery
path is to rebuild/regenerate from source truth or import a current-schema JSONL
snapshot. Clean rebuild remains available: source truth under `03_Notes/` /
`04_Resources/` is never modified by DB initialization, compile, or rollback.

### 26.7 Testbed Validation (Plan B)

- The confirmed active scenario is initialized and exercised with
  `VAULT_ROOT=testbed wiki status|add|update|lint`; the historical
  `complex_math_backprop` scenario is rewritten as the math-specific scenario
  against current DB-native L1-L4 and Reference Mode behavior rather than
  assumed to exist.
- Markdown, local PDF, and Reference Mode external PDF paths are all
  validated. Provider-backed extraction/recovery runs where available;
  otherwise every deterministic/local-simulator gate runs and the exact
  provider blocker is documented (this is the only accepted gap).
- No source or reference file is autonomously edited at any point.

### 26.8 Spawned CLI Environments Are Scrubbed Of Host IDE State (v0.54.1)

Every backend CLI client — `ClaudeCodeClient`, `AntigravityCliClient`,
`CodexCliClient` — builds its child environment through `_repo_temp_env` in
`curator/llm.py`. That helper MUST delete every variable named `ANTIGRAVITY_*`
inherited from the parent process before it applies caller-supplied overrides.

**Why.** When Incurator itself runs inside the Antigravity IDE, the host exports
`ANTIGRAVITY_*` pointing at its local daemon. A spawned `agy` that inherits them
reconnects to that daemon and answers from the IDE's active-tab state rather
than the prompt Incurator sent — the reader gets an answer about whatever file
happened to be open in the IDE. The Obsidian plugin has scrubbed the same prefix
since v0.53.2 (`LLMClient.getAugmentedEnv`, PLUGIN_SCHEMA §13.5); the backend was
left inheriting them until v0.54.1, so the hijack stayed live on every
`wiki`-driven ingest and synthesis run in that window.

**Ordering is load-bearing.** The scrub runs before the `extra` mapping is
merged, never after, so a caller that deliberately sets an `ANTIGRAVITY_*` value
still gets it. The case this rule was written for was
`AntigravityCliClient` setting `ANTIGRAVITY_TRUST_WORKSPACE` for its own
non-interactive spawn — **removed in v0.76.0**, so no caller sets one today. The
ordering still governs any other deliberate override.
`test_llm_env_scrub.py` pins both the deletion and the ordering.

**The backend spawn is OS-sandboxed too, since v0.76.0.** It was not before,
which is what made this a separate trust boundary from the plugin's. It is not
separate any more: `llm.os_sandbox_prefix` applies the same containment and
raises `SandboxUnavailableError` rather than spawning uncontained, and
`*_TRUST_WORKSPACE` is gone from both sites.

`SandboxUnavailableError` is an `LLMError`, so a machine that cannot contain the
CLI fails over to the configured fallback backend instead of raising through the
pipeline. Refusing to run the CLI uncontained and refusing to let the fallback
serve are separate decisions; only the first is the security requirement.

The backend passes `--sandbox` for the same reason the plugin does, and it is
NOT a substitute for the trust variable it replaced: `--sandbox` stops agy
halting at a permission prompt it cannot display under `--print`, while
`*_TRUST_WORKSPACE` asked it to skip its guardrails. Containment comes from the
OS sandbox in both cases. Each CLI is granted only its own state directory —
`~/.gemini` and `~/.antigravity` for agy, never `~/.claude` or `~/.codex` — so a
contained CLI cannot overwrite another's auth state.

**What that does and does not buy.** It is a *write* sandbox on both paths —
host writes outside the vault and the CLI's own state dirs are denied, and the
refusal survives the nested shells `agy` spawns. Linux mounts a private
`tmpfs` on `/tmp`. A private write can succeed while the corresponding host
file remains untouched. Granted vault writes must still reach the host.
macOS denies the direct host temp write. Reads generally remain available
for the CLI's binaries and libraries. The plugin excludes the development
instruction files specified in PLUGIN_SCHEMA §13.6. So this **does not** close the standing `read_file(*)` grant that
PLUGIN_SCHEMA §13.6 records, on the path that handles ingested, untrusted
material. Eliminating that remains a configuration choice: a vision model
reached over an API needs no filesystem grant at all.

## 27. Graph Quality: Resolution, Support, Hierarchy, And Grounded Reports (Plan C, v0.9.0)

v0.9.0 is the second Evidence Compiler Integrity release. It compiles the
trusted claim generation published by Plan B (§26) into a reversible,
support-aware entity/relation graph and a measured deterministic community
hierarchy whose reports stay claim-level grounded and incrementally
maintainable. The frozen schema names live in SCHEMA.md §21; this section
freezes the behavior. Plan C owns **F8** (graph resolution / unsupported
topology). Canonical Failure Atlas **F9** means authored-note topology and is
specified by §27.3.1/§27.8; unrelated hierarchy/report-grounding gates in this
section are identified by their Plan C section numbers, not by F9. Query-serving
algorithms (PPR, DRIFT, global serving, retrieval tuning) remain Program 3 work.
Vault quota, storage meters, admission limits, and auto-cleanup are out of scope
(plan Non-Goals).

Plan C consumes ONLY one fully published B claim generation (`GEN-`,
SCHEMA §20.3) and its approved support-eligibility states. Reading mixed or
unchecked claim generations into graph construction is a stop condition. Graph
heuristics never compensate for unchecked or broadly grounded claims.

### 27.1 Entity Resolution Lifecycle And Reversible Merges

- **Similarity is candidate generation only (Arena decision 3).** Deterministic
  normalization (`alias_normalized`) and similarity signals may PROPOSE that two
  surface forms are the same entity; they may NEVER auto-create an `accepted`
  alias or auto-fuse two entities. A normalization match creates at most an
  `ambiguous_candidate` (homonym risk) or, when the §21.6 guards pass, a
  `merge_proposed` row routed through `entity_merge_proposals`.
- **Homonyms stay unresolved.** When the same normalized form plausibly maps to
  more than one distinct entity (e.g. "Mercury" the planet vs. the element vs.
  the mission), the alias stays `ambiguous_candidate` until an approved decision.
  The strict quality condition is **0 homonym false merges** on the adversarial
  gold fixtures; an ambiguous candidate that silently fused entities is a
  release-blocking defect.
- **Homonyms are stored as separate rows per entity.** A confirmed homonym is not
  a single ambiguous record — once each meaning is approved, it is its OWN
  `entity_aliases` row sharing one `alias_normalized` but carrying a distinct
  `entity_id`. The surrogate primary key (`ALI-`, SCHEMA §21.1) is what makes
  this representable: the surface form is deliberately not part of the key, so
  "Mercury → planet" and "Mercury → element" coexist as distinct resolved rows.
  A surface-form composite key would have collapsed them into one slot — silently
  overwriting the first resolution and re-introducing the very false merge this
  lifecycle exists to prevent.
- **Exact/high-certainty aliasing still requires guards (Arena decision 4).**
  Even an exact normalized match is only accepted as an `alias`/merge when ALL of
  these pass and are recorded in `evidence_json`: entity-type match, context
  overlap (shared spans/claims/neighbourhood above threshold), no contradicting
  claim, and the pair is not on the workspace `avoid_merges` list. Any guard
  failure downgrades the candidate to `ambiguous_candidate` or `rejected`.
- **Accepted merges preserve origin identity (Arena decision 5).** An accepted
  merge does NOT delete the origin entity. The origin `graph_entities` row is set
  `resolution_state='redirected'`, `redirect_to_entity_id` → the surviving
  canonical entity, and `decision_id` → the accepting `DEC-`. The merge writes a
  complete `entity_resolution_lineage` row whose `rewrite_json` captures the exact
  pre-merge entity row plus every relation/community/report/synthesis reference
  the merge re-pointed. A merge that cannot be represented losslessly there MUST
  NOT be accepted.
- **Reversal reconstructs the prior graph.** Reversing an accepted merge replays
  `rewrite_json` in reverse — restoring the origin entity to `canonical`,
  re-pointing every rewritten reference, and regenerating the affected
  relations/communities/reports/synthesis. The reversed decision row is retained
  (`resolution_status='reversed'` / `decision='reversed'`) as durable audit, never
  hard-deleted. The acceptance test: reversal yields endpoints and provenance
  byte-identical to the pre-merge state.
- **Rejected decisions are durable negative knowledge.** A `rejected` pair is not
  auto-re-proposed unless new evidence changes its candidate signals, preventing
  proposal churn.
- **Authoritative reads resolve redirects.** Every read that builds topology,
  community input, reports, search materialization, or synthesis resolves
  `redirected` rows through `redirect_to_entity_id` to the canonical entity. No
  authoritative artifact may reference a redirected entity directly (the §27.6
  audit asserts 0 such references).

### 27.2 Independent Claim-Level Relation Support

- **A relation is a proposition with independent supports (Arena decision 6).**
  Re-extracting the same `(src, tgt, relation_type)` triple ADDS
  `graph_relation_supports` rows; it never overwrites them. This replaces the
  current destructive `upsert_graph_relation` overwrite (SCHEMA §11.4 reality),
  which loses every prior support on the latest write.
- **Independence is by source lineage, not row count.** A relation's independent
  support count = the number of DISTINCT `source_lineage_hash` among its
  `verified` supports. Copied/duplicated/forked sources share a
  `source_lineage_hash` and therefore count exactly once. The strict quality
  condition is **0 copied-source rows counted as independent support**.
- **Corroboration threshold = 1 independent source lineage (v0.43.0).** A
  relation becomes `active` when this count is **≥ 1**; a count of **0** is
  `unsupported`. The lineage hash ALREADY collapses copied/duplicated/forked
  sources to a single lineage, so the distinct-lineage count is by construction
  the number of genuinely independent sources — a count of 1 means *one real
  source asserts this*, not *a duplicate faking corroboration*.

  **Why this changed.** The threshold was 2 until v0.43.0. Because the lineage
  hash already handles copies, requiring two lineages did not exclude fraud; it
  excluded every proposition that only one source states. In a personal research
  vault of distinct papers that is nearly every proposition. Measured on a real
  37-source vault: **717 of 722 relations quarantined** as `copied_source_only`
  (all with exactly one lineage), leaving 5 active relations, 6 community
  reports and 3 synthesis nodes — so §27.4 community construction had almost no
  input and 34 of 37 sources reported `l3_status='skipped'` and
  `l4_status='skipped'`. The knowledge graph the product exists to build was
  empty.

  This also contradicted `docs/philosophy/about.md`, which defines a Permanent
  Note as "establishing a **single** idea as an independent Atom" and the value
  as "**Linking & Synthesis** — connecting Permanent Notes to generate new
  ideas". Zettelkasten links single-source ideas *because* they come from
  different sources; it does not require two sources to agree before an idea may
  be linked.

  Corroboration remains meaningful as a **ranking/confidence signal** over active
  relations. It is not an admission gate. `copied_source_only` is retired as an
  outcome and retained in the frozen code set only so historical rows stay
  decodable and re-evaluable; recompiling a vault's relation lifecycles
  re-admits them without re-extraction.
- **Support eligibility mirrors the B claim lifecycle.** A support is `verified`
  only when its `knowledge_unit_id` is itself eligible (B `support_status =
  'verified'`, `retired_at IS NULL`, §26.1/§20.1) AND its cited spans are fresh
  (the support's evidence hash still matches the span `content_hash`; a drift
  marks the support `stale`). Only supports derived from the authoritative B
  generation may be `verified`; a mixed-generation support is a stop condition.
- **No broad-span fallback (Plan C support-grounding gate).** No graph or report path may substitute an
  all-upstream-span set for missing claim-level support. The broad-community-span
  fallback that B's compiler audit measured and handed to Plan C (§26.1) is
  removed here, not merely reported.

### 27.3 Relation Lifecycle, Edge Classes, And Quarantine

- **Lifecycle (Arena decision 7).** Every relation carries `lifecycle_status ∈
  {active, provisional, quarantined, retired}`:
  - `active` — authoritative under the relation's edge-class proof rule and both
    endpoints resolve to canonical entities. `extracted` requires **≥1
    independent source lineage** of verified support (§27.2). `authored`
    requires exact source structure in a registered visible Markdown file and
    the source's current authoritative compiler generation (§27.3.1); it never
    receives synthetic factual support. **Only `active`, non-retired relations
    enter authoritative community construction.**
  - `provisional` — exists but not yet promotable (unrevalidated after migration,
    or support still pending). The v9 backfill marks every legacy relation
    `provisional`; none is auto-promoted.
  - `quarantined` — flagged OUT of authoritative topology with a frozen
    `quarantine_reason` code AND a `reeval_trigger` describing what would re-admit
    it. Quarantine is inspectable and re-evaluable — never an opaque discard pile
    (Arena decision 8).
  - `retired` — superseded by source edit/delete/split reconciliation; retained
    as a tombstone, never an authoritative input.
- **Frozen quarantine reason codes** (SCHEMA §21.6): `unsupported` (no eligible
  support — 0 independent source lineages), `self_loop`, `contradiction`,
  `copied_source_only` (RETIRED as an outcome in v0.43.0; kept frozen so
  historical rows stay decodable and re-evaluable — see §27.2),
  `bridge_risk` (a single low-confidence edge joining otherwise
  separate dense components), `endpoint_unresolved`. Detection of self-loops,
  unsupported edges, contradictions, and bridge-risk candidates runs at compile
  time; each routes the relation to `quarantined` with the matching code rather
  than silently dropping or silently admitting it.
- **A relation is never a "duplicate" (no `duplicate_proposition` code).** The
  relation's identity IS its canonical proposition — `(resolved source, resolved
  target, relation_type)` after endpoint resolution (§27.1). Re-asserting that
  proposition aggregates supports onto the SAME relation (§27.2); it does not
  produce a second relation row to quarantine. Quarantining a re-assertion as a
  "duplicate" would suppress its supports and corrupt the independent-support
  count — the inverse of the aggregation contract — so the state cannot exist by
  construction. An extracted relation's support-side state is therefore a total
  partition by independent-source-lineage count: **0** → `unsupported`;
  **≥1** → `active`. If
  two physical rows are ever found for the same canonical proposition,
  reconciliation (§27.8) merges their supports onto the canonical relation; it
  never quarantines one as a duplicate.
- **Edge classes stay distinct (Arena decision 9).** `edge_class ∈ {authored,
  extracted}` separates links/topology a human or workspace wrote (wikilinks,
  explicit structure) from LLM-extracted semantic relations. The two classes stay
  distinct through weighting, hierarchy, audit, and reports. `topology_weight` is
  computed per edge class; authored edges are NEVER silently treated as extracted
  factual evidence, and extracted relations never inherit authored structural
  weight. This preserves the existing `assertion_source` distinction (§11.4) at
  the topology layer.
- **Endpoint normalization.** Endpoints are normalized through ACCEPTED
  resolution only (§27.1) before lifecycle evaluation; an unresolved endpoint
  quarantines the relation with `endpoint_unresolved` rather than entering
  topology with a redirected node.

#### 27.3.1 v0.39 Authored-Note Compiler Contract (Failure Atlas F9)

- **Source boundary.** Only registered, visible Markdown source files with a
  case-insensitive `.md` or `.markdown` suffix may emit authored topology.
  PDF/external attachment content and derived `.curator` projections never
  emit it. If a previously compiled Markdown source becomes non-Markdown, its
  prior authored set retires in the next successful publish.
- **Closed syntax set.** Body `[[wikilinks]]`, note/asset `![[embeds]]`,
  internal Markdown links/images, body/YAML tags, and quoted/list-valued
  frontmatter wikilinks compile respectively to `links_to`, `embeds`,
  `tagged_with`, or `property_ref`. Fenced code, inline code, and comments are
  masked without joining text across the masked region. Backslash-escaped
  syntax and numeric-only pseudo-tags emit nothing. A fenced block closes with
  the same marker type and at least the opening marker length; an unclosed
  fence masks through end of file. Markdown destinations support balanced
  parentheses, and link labels support bounded balanced nested brackets.
  Destination escapes and percent encoding are normalized exactly once, so a
  literal double-encoded target is not silently rewritten into another vault
  path. Plugin-specific citation grammars are outside the contract unless
  represented by an ordinary internal vault link.
- **Endpoint identity.** Pipe display text, `#heading`/`^block` fragments, and
  embed sizes are presentation only and are removed before identity. Endpoint
  types are `vault_note`, `vault_asset`, and `tag`. `aliases` may resolve a
  target but do not create an edge or semantic entity merge.
- **Fail-closed resolution.** Resolution tries exact vault-root path, exact
  source-relative path (including lexically normalized `.`/`..` segments that
  remain inside the vault), unique visible filename/stem, then unique visible
  frontmatter alias. Each stage is tri-state: a unique match resolves, no match
  advances, and multiple matches terminate without falling through to a later
  alias. External URLs, hidden/control paths, traversal outside the vault,
  ambiguity, and unresolved targets emit no relation.
- **Portable deterministic identity.** F9-created entity ids hash the entity
  type and Unicode-NFC canonical portable vault key; authored relation ids hash
  source id, target id, and relation type. Existing extracted identity behavior
  is unchanged. On DB import, concurrent authoritative generations for the same
  portable source reconcile to the source-fingerprint match and then newest
  publication. The generation audit records the exact sorted authored relation
  ids. Import reassigns shared winner-member rows to the winning generation and
  retires only loser-exclusive rows; a relation-row LWW clock cannot override
  the winning generation's membership. With three or more concurrent
  generations, a winner relation is a topology addition if any losing
  generation omitted it, so endpoint reports from that replica retire. A
  legacy/malformed audit fails closed and never resurrects topology. An
  authored relation is admitted only when its id is in that exact valid
  membership. Reconciliation also evaluates a lone authoritative generation;
  if the source row was tombstoned, no generation wins and all source-owned
  authored relations retire. Every repair or retirement revision is strictly
  newer than every valid affected LWW revision. Unchanged builds and
  independent-device compilation therefore converge to one logical, serving
  generation under DB sync.
- **Publication and ownership.** Extraction completes in memory before graph
  writes. Inside the existing successful compiler publish transaction, the
  current source generation upserts the deterministic set and retires prior
  source-owned authored relations absent from that set. Failed compilation
  leaves the previous authored set byte/logically unchanged. Source
  edit/delete/rename/type-change retires stale source-owned edges; rename
  publishes the new portable identity. A DB-only republish carries authored
  membership only when the source content fingerprint is unchanged; otherwise
  it retires the prior set rather than attaching stale structure to the new
  generation.
- **Epistemic separation.** Authored edges use `edge_class='authored'`,
  `assertion_source='source_states'`, an exact structural topology weight, and
  the current `generation_id`. They may shape active topology and explore paths
  but never create `graph_relation_supports` or serve as factual report
  relations/citations. Backlinks are derived by incoming traversal without a
  reverse stored edge.

### 27.4 Deterministic Hierarchical Community Construction

- **Benchmark-driven, multi-metric selection (Arena decision 10).** The hierarchy
  algorithm is chosen by the frozen multi-metric benchmark (P0 Evidence Ledger
  "Hierarchy Benchmark Freeze"), not assumed. Filtered connected components is the
  EXPLICIT degraded fallback; seeded weighted Leiden (or an approved alternative)
  is a CANDIDATE that is adopted only if it improves the approved metric gates
  WITHOUT any homonym, provenance, report-support, or stability regression.
  Modularity alone is insufficient.
- **Deterministic under fixed inputs.** Construction takes a stable sorted input
  (relations ordered by a deterministic key), an explicit seed, and an explicit
  threshold/config set. The triple `(graph content, config, seed)` produces an
  IDENTICAL hierarchy — same members, same levels, same identities — on repeat
  runs. `config_hash` pins the algorithm + seed + thresholds that produced each
  community.
- **Real hierarchy levels.** The existing `community_reports.level` column now
  carries the real depth (0 = leaf); `parent_community_key` records the hierarchy
  edge. The current level-0-only behavior (SCHEMA §11.5 reality) is replaced.
- **No unexplained giant component.** A single component spanning more than the
  approved threshold of the graph is a benchmark failure unless explained by the
  authored-topology structure; it blocks hierarchy adoption.
- **Active-canonical input only.** A community built from anything other than
  `active` (§27.3) relations over canonical (§27.1) entities is invalid. The
  fallback never silently changes serving mode: when the degraded
  filtered-connected-components path runs, it is recorded in `config_hash` and
  surfaced by the audit, not hidden.

  **Surfaced as of v0.69.8**, and until then it was not: `config_hash` is a
  16-character digest of the config dict, irreversible where it is read, and
  `graph_audit` returns relation-level violations only. `wiki lint` now carries
  one INFO line naming the algorithm and the partition's shape — community count,
  largest membership and its share, and how many are bare pairs.

  It is an INFO rather than a violation because §27.4 *permits* this path; a
  permanent violation would make the audit never clean and train the reader to
  skip it. It deliberately applies **no giant-component threshold**: §27.4 gates
  that on "the approved threshold" from a benchmark freeze that has not run, and
  no such constant exists — inventing one would be a hand-maintained number that
  goes stale unnoticed. The check compares `config_hash` against the fallback
  config, so it retires itself the day an approved algorithm ships.

### 27.5 Claim-Grounded Community Reports

The prose writer checks the exact live report and its grounding after
inference. A changed dependency invalidates the old prose at rebuild.
Publish L4 only against the same ready reports, with all nodes and
dependency edges in one transaction. A failed rebuild preserves the prior
committed layer. A layer carrying a corpus hash and cardinality may serve
only while both still match the ready reports. Global fallback skips empty
skeletons and preserves the original references and workspace scope,
including in diagnostics. Report L4 outcomes independently of L3 failures.
Retire conflicting live copies of a rebuilt community even when another
copy is current. Use the same layer freshness check for serving, source
status and projection. A finalized answer advances its trace revision for
peer sync. A feedback action alone preserves the original creation time.

- **Content/config-derived identity (Arena decision 11).** `community_key` is a
  function of `(level, member_hash, support_hash, config_hash)`. When the active
  membership or eligible support set changes, the identity changes — a correct
  restructuring is preferred over artificial id stability. The superseded
  community/report is set `retired_at` BEFORE synthesis (§ L4) consumes it, so no
  stale report feeds a downstream artifact.
- **The prose pass resumes (v0.69.5).** `generate_report_prose` skips a report
  whose stored prose was produced by the same rendered prompt: the report's
  `prompt_run_id` resolves to a `prompt_runs` row, and its `input_hash` — the
  digest of the fully rendered system+user messages — is compared against what
  would be sent now. `curate_spec_hash` is compared separately, because the
  curation policy shapes the output without appearing in the prompt text.

  Keyed on the rendered prompt, **not** on prose merely existing: a report whose
  membership or eligible support moved has a different prompt and is rewritten.

  L3 is a **global** pass, so one capacity refusal fails every source at once.
  Without this, the retry re-sent every report the provider had already written.
  Measured on the reference vault: 417 live reports, 238 with prose, of which
  **185 are byte-identical prompts** and 53 had genuinely changed. A retry now
  spends its budget on 232 reports instead of 417, which is what lets the 179
  never-written reports be reached at all — every one of the vault's 36
  non-skipped sources had been sitting at `l3_status='error'` across runs that
  should have converged.

  This is what §26 gives L2 extraction and graph extraction, one layer up. Unlike
  those it needs **no staging table**: the resume key is already stored.

- **Exact eligible claim support, no fallback (Arena decision 12).** Every
  report finding cites exact eligible claim support drawn from the `active`
  **extracted** relations over canonical entities in the community. Active
  authored relations may shape membership but are excluded from factual
  `relation_ids` and citations; an authored-only component emits no fabricated
  factual report. The whole-community-span fallback is removed: a finding that
  cannot cite eligible claim-level support is not emitted. 100% of served report
  findings carry eligible active extracted claim support; 0 broad-span findings.
- **Fresh dependencies.** A report records precise dependency hashes over its
  input entities/relations/spans (the existing `dependency_hash`, §11.5, now
  computed over eligible extracted supports plus active authored relation ids
  that shaped membership). When an input changes the
  report is stale and is regenerated before it is used as global evidence; a stale
  or retired report never serves. Replica reconciliation does not retire a
  report that already records the newly active winning relation as an exact
  dependency; endpoint-overlapping reports that lack that dependency retire at
  a strict-successor LWW revision.

### 27.6 Graph Audit Surface (`wiki lint` Extension)

- The graph audit is READ-ONLY and runs (a) as the graph/report publish gate
  inside the publish transaction and (b) on demand via `wiki lint`, which gains a
  **Graph Quality** section alongside the Plan B Compiler Integrity section
  (§26.5). The audit asserts the schema-level invariants frozen in SCHEMA §21.8:
  - 0 authoritative references to `redirected` entities;
  - 0 `active` extracted relations with zero independent source lineages of
    `verified` support (the threshold is ≥1 since v0.43.0);
  - 0 `active` authored relations without exact current-generation source
    structure;
  - 0 relation endpoints that are not canonical entities;
  - every `quarantined` relation has a reason code AND a re-eval trigger;
  - every served report finding cites eligible active claim support;
  - 0 stale/retired aliases, supports, communities, or reports feeding an
    authoritative artifact;
  - 0 mixed claim generations in graph/report input;
  - resolution safety: 0 homonym false merges; every accepted alias/merge has a
    reason, evidence, source/claim lineage, and reversible rewrite lineage;
  - 100% provisional/quarantined edges have a reason and re-evaluation trigger.
- `wiki lint` exits non-zero when a release-blocking graph-audit assertion fails,
  so CI and the testbed gate on it. Existing lint checks and the Plan B Compiler
  Integrity section are unchanged.
- **Surface scope.** No MCP tool or plugin wire-schema changes are introduced.
  MCP/plugin clients observe canonical entities, active topology, and
  claim-grounded reports through already-returned records. Authoritative explore
  reads and graph status count only `active` relations; explicitly labeled
  diagnostic/inspection reads may include non-active rows.

### 27.7 v9 Migration Rehearsal And Rollback Acceptance Criteria

The v9 migration (SCHEMA §21.8) is forward-only and additive and ships only with
a rehearsed rollback path. Acceptance criteria — ALL must pass before the
migration may touch a real vault DB, encoded as tests in P3:

1. Rehearsal runs on a disposable copy of the pre-implementation backup
   (`state.sqlite.C-baseline.bak`, P0 Evidence Ledger) — never first on the live
   testbed DB.
2. Post-migration: `PRAGMA integrity_check` = ok; `schema_version` row = 9; all
   pre-existing row counts unchanged; every legacy `graph_entities` row reads
   `resolution_state='canonical'`, `redirect_to_entity_id IS NULL`; every legacy
   `graph_relations` row reads `lifecycle_status='provisional'`,
   `edge_class='extracted'`, `generation_id IS NULL`; zero `entity_aliases`,
   `entity_merge_proposals`, `entity_resolution_lineage`, and
   `graph_relation_supports` rows exist (the migration INFERS nothing).
3. Idempotency: running the migration twice is a no-op the second time.
4. Round-trip: `wiki db export` → `wiki db import` on a migrated DB preserves the
   four new tables and the new columns; the `deleted_records` CHECK list and
   tombstone deletion-before-upsert (§13.1) cover the four new tables.
5. Restore drill: replacing the migrated DB with the backup and re-running the
   migration reproduces an identical schema fingerprint (SHA-256 over ordered
   `sqlite_master` DDL).
6. Failure rollback: if migration, the post-migration graph audit, or a hierarchy
   gate fails, restore the DB backup, discard the staged graph/report generation,
   re-emit projections/search from the prior authoritative graph generation, and
   (after three repeated QA failures) return to planning via the rollback
   strategist.
7. Old graph/report generation and merge/rewrite lineage are preserved until the
   new graph audit passes; source truth under `03_Notes/` / `04_Resources/` is
   never modified by migration, compile, or rollback.

### 27.8 Source Edit/Delete Reconciliation And Idempotent Rebuild

- **Unchanged rebuild is idempotent (compiler integrity).** Re-running graph
  construction on the same authoritative B generation + same config/seed reuses
  the existing entity/relation/community/report identities, hashes, and counts —
  **no entity/relation/report count amplification**. Duplicate amplification is
  the measured artifact-growth signal (quota stays out of scope).
- **One-source mutation changes only its closure.** A source edit/delete/split
  reconciles exactly the measured downstream graph/report/synthesis closure (via
  `artifact_dependencies`, extending §26.4): supports whose source basis
  disappeared are retired, relations that drop to zero independent verified
  source lineages drop out of `active` (>=1 since v0.43.0, §27.2), communities whose active membership/support
  changed retire and regenerate, and dependent reports/synthesis are invalidated
  and regenerated or retired. For authored relations, the current
  source-generation set is reconciled by deterministic relation id: removed
  links retire, unchanged links retain identity, and link changes invalidate
  communities whose membership dependency includes them. A newly active
  authored edge also retires any live report containing either endpoint,
  because the report predates the changed topology even though it cannot yet
  depend on the new relation id. The closure is measured and asserted by tests,
  not assumed.
- **Atomic graph/report publish.** Graph resolution, support aggregation,
  community construction, and report generation for a scope publish together or
  not at all, inside the publish transaction (extending §26.3). A failed graph
  audit discards the staged graph/report generation; the prior authoritative
  graph generation, its projections, and its search materialization remain
  untouched and continue serving. Disposable projections/search re-emit from the
  authoritative DB after commit. Re-emitting unchanged L4 synthesis concept links
  is a no-op for `synthesis_nodes.updated_at`; only real concept-link changes
  advance the LWW revision clock.

### 27.9 GQ07 Relation-Confidence Calibration Gate

- Plan E P7 measured production relation `confidence` as non-discriminative (all
  1,180 values in `0.9–1.0`, mean `0.966`). Therefore
  `graph_relations.confidence` and `graph_relation_supports.confidence` are **NOT
  a calibrated noise threshold** and MUST NOT be used as a serving-time filter
  until per-relation-type quality labels prove separation (P0 Evidence Ledger
  GQ07; SCHEMA §21.9).
- Quarantine and active-promotion decisions (§27.3) gate on support ELIGIBILITY
  and STRUCTURAL signals (independent verified support, endpoint resolution,
  self-loop/bridge/duplicate detection), never on a raw-confidence cutoff. The
  P7 holdout showed a fixed `0.5` filter simultaneously blocked a noisy bridge
  AND lost a true `0.25`-confidence edge — a rejected default.
- Any calibrated-confidence mechanism is `benchmark-later`: no calibrated column
  is frozen until P5 produces labeled relation-quality evidence. Changing the
  partition algorithm cannot repair untrustworthy edge scores, so hierarchy
  benchmarking compares raw connected components, confidence-denoised components,
  authored topology, and seeded Leiden ONLY after relation-quality labels exist.

### 27.10 Testbed Validation (Plan C)

- The confirmed active scenario (`gaussian_splatting`, P0 Evidence Ledger) is
  initialized and exercised with `VAULT_ROOT=testbed wiki status|add|update|lint`,
  plus the approved graph-audit, resolution, relation-support, hierarchy, and
  report scenario commands.
- DB-native graph adversarial fixtures (synonyms, homonyms, abbreviations,
  multilingual aliases, copied-source support, contradictions, self-loops, noisy
  bridges, ambiguous aliases, merge reversal, edit/delete) are added and run.
- Local Markdown/PDF and Reference Mode external sources are all validated.
  Hierarchy/report generation runs with the configured provider where available;
  otherwise every deterministic/local-simulator gate runs and the exact provider
  blocker is documented (the only accepted gap).
- Graph metrics are reported separately; no quota UI, limits, admission control,
  or auto-deletion is implemented. No source or reference file is autonomously
  edited at any point.

---

## 28. Retrieval Policy Enforcement (Plan A, v0.10.0)

### 28.1 CurationPolicy Forwarded To Evidence Building

`build_evidence(paths, request, route, *, policy)` receives the resolved
`CurationPolicy` from the orchestrator.  The orchestrator already resolves the
policy before routing; it MUST forward the same policy object to `build_evidence`
rather than letting evidence construction apply defaults independently.

**Source-scope enforcement (glob-based)** — `CurationPolicy` carries
`source_include` / `source_exclude` **glob patterns** (compiled from the
workspace `curate.yml`; there is no `source_ids` field). A source relpath is
*in scope* when it matches `source_include` (an empty `source_include` means "all
sources") and does **not** match `source_exclude` (exclusion always wins). The
same matcher used by `CurateSpec.matches_sources` applies, exposed as
`CurationPolicy.allows_source(relpath)`.

Evidence assembly MUST drop out-of-scope records on every route before they reach
the pack, using a **strict all-spans rule**: an evidence item is kept only when
**every** backing span is in scope. A single out-of-scope span excludes the whole
item.

- **Single-source items** (`source_span`, `search_hit`): included only when their
  source relpath is in scope.
- **Multi-source items** (`community_report`, `synthesis`) and **entity items**:
  these aggregate spans from several sources, and their rendered *text* already
  commingles content from all of them. They are **excluded entirely if ANY backing
  span is out of scope** — keeping a partially-in-scope artifact would leak
  excluded source content through its text, and trimming `source_span_ids` would
  corrupt provenance (the consumer would cite an in-scope source for
  out-of-scope-derived claims). `source_span_ids` is therefore **never mutated**
  by scope enforcement: an item is kept whole or dropped whole.

Out-of-scope spans MUST NOT appear in `EvidencePack.source_span_ids` or any
surviving `EvidenceItem.source_span_ids`. The number of items dropped by scope
enforcement is recorded in `EvidencePack.omitted_counts["policy_excluded"]` so the
retrieval trace's `candidate_count` conserves the full candidate set (§30.2).

When `source_include` is empty and `source_exclude` is empty (the default open
policy), every record is in scope and behavior is unchanged.

For restricted source policies, global and explore check L3 and L4 membership
before taking their respective limits. Each record needs at least one cited
span and every declared span must resolve to its current, permitted source.

A scoped L3 report in global or explore may prove a historical Markdown
move separately from its clickable location. Require both paths to pass
the same policy, the former path to be vacant, one local source with the
registered revision and every cited passage to match. Check this before
ranking and before release of the report. Do not grant access from a
file link alone. A duplicate occurrence or changed heading can verify
source membership without proving an exact anchor. Keep the report stale
in that case. Never share this permission with L4, entities or traversal.
For L4, the list of all report inputs describes the generation dependency.
The node's own declared spans determine citation scope. This rule leaves the
existing local handling of entities without spans unchanged. Explore checks
the supporting spans of seed entities before traversal and of memory paths
before recording them. The pack has no path IDs if none qualify.

When no eligible L3 or L4 text remains, global searches the underlying
records with the original references and the same source policy. Previously
rejected reports and syntheses cannot re-enter through their indexed copies.
Each rejected record contributes once to `policy_excluded`. Only eligible
reports beyond the cap count towards `global_reports`.

**Oracle**: `test_f3_oracle_build_evidence_filters_out_of_scope_sources` (F3, Plan A
P3) — seeds an in-scope source, an out-of-scope source, and a **mixed** report
backed by both, then asserts the out-of-scope source *and the mixed report* are
entirely absent from the pack (no partial inclusion, no span-id mutation).

### 28.2 Bounded Global Route

Global evidence MUST rank community reports by query relevance and select at
most `MAX_GLOBAL_REPORTS = 10` (configurable by policy in future; hard default
today).  Loading every report for every global query is a **rejected default**.

Query-relevance ranking: score each report by lexical overlap between the query
terms and the report `title + summary` text.  The top-N reports (by score, ties
broken by `rank DESC`) are selected; remaining reports are omitted with a count
recorded in `pack.omitted_counts["global_reports"]`.

L4 Synthesis nodes are similarly bounded to `MAX_GLOBAL_SYNTHESIS = 6` (current
limit is already in `_synthesis_items`; ensure it is also applied when policy is
present).

Two queries with different topics MUST select different report subsets.  The
baseline defect (F4) loads all reports query-independently; the oracle asserts
that two queries with non-overlapping topics produce non-overlapping top-10
selections and that each selection contains ≤ 10 items.

**Oracle**: `test_f4_oracle_global_evidence_bounded_and_query_dependent` (F4, Plan
A P3).

### 28.3 Explicit Evidence Omission Reporting

`EvidencePack.evidence_block(*, max_chars)` MUST append an omission summary line
when any items were excluded by the character budget.  The summary MUST contain
the word "omitted" and the count of excluded items, e.g.:

```
[2 items omitted — character budget reached]
```

Silent truncation is a **rejected default** (F5).  The omission line itself MUST
NOT cause `evidence_block` to exceed `max_chars`; it replaces the last partial
item if needed to fit.

**Oracle**: `test_f5_oracle_evidence_block_reports_explicit_omissions` (F5, Plan A
P3).

### 28.4 Route Candidate And Evidence Limits

**Local mathematical evidence (v0.84.0).** Preserve original explicit
references through English query derivation. An actual negative classification
still skips retrieval. Apply whole-item policy and give direct matches and
a distinct in-section symbol explanation first consideration before normal
budgeting. The explanation needs explicit defining text with a matching
symbol, source and section. Never infer adjacency from SQLite row order.
Keep ranked search and graph evidence available even under small budgets.
Use distinct evidence ids for spans or units sharing a projection. Preserve
verification and expansion of old packs. Carry the indexed formula status
when available, without inferring one from source linkage. Both the query
synthesis input and plugin must distinguish unchecked and verified claims.
Keep the focused passage when a longer, healthy graph copy would bury it.
Preserve loss and stale status. Code examples and textual annotations are
not symbol definitions. Carry safe single-source vault locations into
synthesis without exposing external absolute paths.

Every route enforces explicit per-route limits:

| Route          | Candidate limit                          | Selected limit |
|----------------|------------------------------------------|---------------|
| `local`        | `limit` (default 8) search hits          | same as hits  |
| `global`       | all reports scored; top-N selected       | 10 reports + 6 synthesis |
| `explore`      | entity seed + memory paths               | per-policy    |
| `source-section` | all spans of that source               | unbounded (full source) |

Omissions for every route that drops candidates are recorded in
`pack.omitted_counts` (a new dict field on `EvidencePack`); Plan F exposes these
in the public context pack.

---

## 29. Structured Source Locators (Plan A, v0.10.0)

### 29.1 Purpose

A structured locator supplements (never replaces) the authoritative
`source_span_id` on an evidence item.  It encodes the precise sub-document
target — heading, block anchor, PDF page — needed by rendering clients and Plan F
navigation.  The locator is resolved at retrieval time and attached to every
`EvidenceItem`; rendering clients consume it at their own interface boundary.

### 29.2 StructuredLocator Schema

```python
@dataclass
class StructuredLocator:
    source_id: int | None          # FK to sources.id; None for external-only
    source_kind: str               # vault_markdown | vault_pdf | external_uri | promoted_wiki
    relpath: str | None            # vault-relative path (None for external_uri)
    heading: str | None            # nearest heading above the span (Markdown only)
    block_id: str | None           # Obsidian block anchor `^block-id` (Markdown)
    page_number: int | None        # verified 1-based physical page (PDF only)
    toc_id: str | None             # PDF table-of-contents section id (PDF only)
    external_uri: str | None       # reference-mode external URI
    locator_status: str            # see §29.3
```

`source_kind` values:
- `vault_markdown` — a `.md` file in `03_Notes/`, `02_Wiki/`, or
  `.curator/Collections/`
- `vault_pdf` — a PDF source. This covers both a PDF copied into the vault and a
  Reference Mode PDF. For Reference Mode the PDF is *not* in the vault: `relpath`
  points to an in-vault markdown *stub* under `04_Resources/`, while
  `external_uri` carries the real file path. `external_uri` is therefore
  authoritative for opening — whenever it is present, clients MUST open the
  external file (a reference PDF in the client's PDF viewer at `page_number`),
  never the stub `relpath`. `relpath` is the open target only when `external_uri`
  is absent (a true in-vault PDF).
- `external_uri` — a URI-only external reference (no local copy)
- `promoted_wiki` — a note in `02_Wiki/` promoted from L4

### 29.3 Locator Resolution States

| Status              | Meaning |
|---------------------|---------|
| `exact`             | confirmed heading, block ID or physical PDF page |
| `fallback_file`     | no confirmed sub-document target, locator resolves to the file root |
| `fallback_source`   | file not found; locator resolves to the source record only |
| `duplicate_anchor`  | block_id appears more than once in the file; not a unique target |
| `stale`             | file exists but content hash has changed since the span was stored |
| `unavailable`       | source record exists but the file cannot be read |

A locator MUST NOT be rendered as a clickable link unless its status is `exact` or
`fallback_file`.  Degraded statuses (`duplicate_anchor`, `stale`, `unavailable`,
`fallback_source`) MUST be surfaced as a warning.

### 29.4 Resolution Rules

1. Read `sources.relpath` and `source_spans.relpath` from the DB.
2. For Markdown: scan the file for the heading text (case-insensitive) and the
   block anchor `^block-id`.  Set `heading` / `block_id` when found; set
   `locator_status='exact'`.  If neither is found but the file exists, set
   `locator_status='fallback_file'`.  If the file does not exist, set
   `locator_status='unavailable'`.
3. For PDF: use `source_spans.metadata['page_number']` when stored; verify the
   page count via `source_pages` if the table is populated.
4. Duplicate anchor check: if the same `block_id` appears more than once in the
   file, set `locator_status='duplicate_anchor'` — do not guess the target row.
5. User notes in `03_Notes/` and `04_Resources/` are NEVER modified to add block
   anchors.  If an anchor is absent, the locator degrades to `fallback_file`.

### 29.5 EvidenceItem Extension

`EvidenceItem` gains one optional field:

```python
locator: StructuredLocator | None = None
```

The locator is populated by `_resolve_locator(db_path, item)` called inside
`build_evidence` for each item that has a backing `source_span_id`.  Items with no
backing span (community reports, synthesis nodes without spans) carry
`locator=None`.

### 29.6 AssetIdentity Resolution Authority (Plan G target, vNEXT)

A source asset — a PDF, a markdown note, or an external image attachment — is
referred to by up to five identifiers that the system currently converts between
ad hoc in many places (vault `relpath`, absolute filesystem path, Zotero
`attachment_key`, content `hash`, `logical_source_id`). The abstraction is named
`AssetIdentity` (not `PdfIdentity`) precisely because it resolves any source
asset, including the external-image-attachment routing folded into Plan G — not
PDFs alone. Plan G introduces **one resolution authority** so the conversion
happens once, at the boundary, and every flow (Reference Mode ingest, add-source,
external-image asset routing, locator building) consumes the same result.

```python
@dataclass(frozen=True)
class AssetIdentity:
    resolution_status: str         # resolved | path_unresolved | untracked
    source_id: int | None          # canonical sources.id when tracked
    abs_path: str | None           # resolved absolute path of the real file
    relpath: str | None            # in-vault path (the STUB for Reference Mode)
    logical_source_id: str | None  # e.g. "zotero:<key>" or "ref-<hash>"
    zotero_key: str | None
    content_hash: str | None
    is_reference: bool             # True when the file is external (not copied)
```

`resolution_status` values (mirrors `locator_status` discipline; callers branch
on status, never guess from `None`):
- `resolved` — a canonical row and a usable `abs_path` are both known.
- `path_unresolved` — the source is tracked (row/logical id known) but the real
  file path could not be resolved on this device (e.g. moved Zotero attachment).
- `untracked` — no `sources` row matches any provided identifier.

Resolution authority: `asset_identity.resolve(paths, *, relpath="", abs_path="",
zotero_key="", content_hash="", logical_source_id="") -> AssetIdentity`. It is the
ONLY place that:
1. expands a Reference Mode stub `.md` to its real external file (absorbs
   `_resolve_reference_source`);
2. resolves a Zotero attachment key via `zotero_tools.resolve_pdf` (the single
   backend Zotero resolver);
3. derives/looks up `logical_source_id` (absorbs `_default_logical_source_id`);
4. matches an existing `sources` row by id / relpath / portable external ref /
   Zotero logical id / hash.

**Open-target rule (consistent with §29.2):** when `is_reference` is true the
`abs_path` (external file) is authoritative for opening; the in-vault `relpath`
stub is never the open target. This is the contract the Sources & Trace locator
fix already honors; no other consumer opens by `relpath` (audited 2026-06-19:
`providerContextFormat` formats text only; the dashboard modal uses `relpath` as
a display label only).

This is a **resolution data structure and facade, not a DB schema change** — no
new tables or columns; `AssetIdentity` is computed from existing `sources` fields.

---

## 30. Retrieval Execution (RTR-*, Plan A, v0.10.0)

### 30.1 RTR-* Identifier

A retrieval execution identifier (`RTR-<8 hex chars>`) is generated once per
`build_evidence` call and attached to the returned `EvidencePack` as
`pack.retrieval_execution_id`.  The orchestrator records it in
`query_traces.retrieval_trace_json` alongside the existing route/ranking trace.

The RTR-* ID is the stable handle Plan F uses to reference the retrieval
execution without a second retrieval root.  It is transport-neutral and does not
create a new DB table; it is carried inside the existing `retrieval_trace_json`
JSONB column.

### 30.2 Retrieval Result Contract (Internal, Transport-Neutral)

The internal retrieval result carried on `EvidencePack` (and persisted in the QTR
trace) after Plan A:

```json
{
  "contract_version": "1",
  "retrieval_execution_id": "RTR-...",
  "route": {"selected": "local", "reason": "..."},
  "policy": {"source_include": [], "source_exclude": []},
  "selection": {
    "candidate_count": 12,
    "selected_count": 8,
    "omitted_counts": {}
  },
  "warnings": []
}
```

This is stored in `query_traces.retrieval_trace_json` and is the only
authoritative record of the retrieval execution for Plan F consumption.  It does
NOT expose MCP-format pack structures, plugin navigation handles, or progressive
context expansion — those are Plan F responsibilities.

### 30.3 Plan-F Handoff Contract

Plan F (`F_agent_context_service.md`) consumes the Plan A retrieval result
without a second retrieval operation.  The Plan F ContextService:

- MUST use the `EvidencePack` returned by Plan A's `build_evidence` as its
  primary evidence source.
- MUST NOT re-run retrieval to supplement or replace Plan A's selection.
- MUST NOT drop `source_span_ids`, `locator`, `evidence_status`, or
  `omitted_counts` fields when constructing the public context pack.
- MAY add progressive expansion handles, client budgeting metadata, and feedback
  lineage ATOP the Plan A result — it MUST NOT mutate the Plan A result object.

### 30.4 Diagnostic Retrieval (No Orphan QTR)

Diagnostic / raw-search surfaces that call `build_evidence` outside the
`QueryOrchestrator` (e.g. CLI `wiki query --context-only`, MCP
`curator_fetch_context`) MUST create an explicit parent QTR through
`db.insert_query_trace` before returning.  A retrieval execution MUST NOT produce
a disconnected `RTR-*` with no parent `QTR-*` in the trace record.

## 31. Unified Agent Context Service (Plan F target, v0.13.0)

Plan F introduces a single backend `ContextService` as the authoritative
transaction boundary for external MCP agents and the Obsidian agent. Existing
query, context, plugin, and MCP adapters remain transport surfaces only; when
they serve agent context, they delegate to this service instead of assembling a
second retrieval path.

### 31.1 Operations

The service exposes five logical operations:

| Operation | Purpose |
|---|---|
| `context_manifest` | Return a bounded summary of available context families and expansion handles. |
| `context_fetch` | Return the initial normalized evidence pack for a query/scope/budget. |
| `context_expand` | Expand a prior pack by handle within the same snapshot or return a typed conflict. |
| `context_verify` | Resolve an item/claim handle to exact source evidence, dependencies, locator state, and contradictions. |
| `context_feedback` | Append a reviewed or pending feedback event against a pack/item/claim without mutating source truth. |

`curator_fetch_context` maps to `context_fetch`. For ContextService-backed
routes, `curator_query` first obtains a pack through `context_fetch` and may
synthesize only over the full already-budgeted pack under the same root trace.
Raw search remains diagnostic; if a client uses it as agent context, it must
share the same policy, snapshot, trace, and provenance primitives.

`context_expand` budgets against the **cumulative** pack: the tokens already
consumed by the pack's selected items seed the budget, so a newly expanded item is
admitted only if it fits within `limit_tokens` alongside everything already
selected. Expansion never grants a fresh full budget — that would let the combined
pack overflow the model window. Items that no longer fit are returned as
`expansion_refused` with the `increase_limit_tokens_or_refetch` retry hint.

The admission ceiling on the expand path is the **full `limit_tokens`**, not
`limit_tokens` minus the expansion reserve. `context_fetch` withholds
`reserve_for_expansion` precisely so that expansion has headroom; withholding it
again during expansion would make the reserve unspendable and would render every
handle advertised in `next` inadmissible at the budget that advertised it — the
fetch side omitted an item because it did not fit under `limit - reserved`, and
the cumulative total only grows from there. An expand response therefore reports
`budget.reserved_tokens = 0`: nothing is being withheld, because this operation
is what the reserve was held for.

### 31.2 Request Contract

Every request carries an explicit purpose, route preference, scope, budget, and
freshness policy:

```json
{
  "contract_version": "1",
  "query": "How is residual learning interpreted?",
  "workspace_path": "/absolute/workspace",
  "purpose": "ground",
  "route": "auto",
  "scope": {"source_ids": [], "active_paths": []},
  "budget": {
    "max_tokens": 6000,
    "max_items": 12,
    "max_tokens_per_item": 700,
    "reserve_for_expansion": 1500
  },
  "detail": "index",
  "freshness_policy": "current_only",
  "expected_snapshot_id": null
}
```

Allowed `purpose` values are `ground`, `verify`, `synthesize`, and `discover`.
Allowed detail levels are `manifest`, `index`, `excerpt`, and `source`.

### 31.3 Root Trace And Snapshot Contract

Each context mutation reads the latest root inside its SQLite write
transaction. Concurrent expansions spend the remaining cumulative budget
once. Feedback and any provisional candidate commit together. Verification,
expansion and synthesis append their actions without replacing concurrent
history. Expansion and verification check the stored source epoch against
the current source and span hashes. If it changed, refetch before using
any further handles. Feedback can still describe a historical answer.
Root trace diagnostics retain a digest of the immutable request scope.
Combine this digest and the source epoch identically at fetch and rebase.
For older traces without this digest a changed epoch requires a new fetch
without an expected id. The conflict has no computable current id in that case.

Exactly one `QTR-*` root owns the logical context request. All retrieval,
packing, expansion, verification, synthesis, degradation, and feedback actions
are ordered child actions of that root. Plan A `RTR-*` retrieval executions are
attached to the caller-owned `QTR-*`; they must not create an orphan root.

The service resolves one immutable snapshot per request. The snapshot closure
includes source/corpus identity, DB epoch, search/index epoch, dependency or
derived-state epoch, `curate.yml` policy hash, model/tokenizer/config identity,
and creation time. The source/corpus epoch is represented as compact deterministic
counts plus ordered `(id, content_hash)` hashes, not as a serialized copy of all
source/span rows. `context_fetch` preallocates the root `QTR-*` id and persists
the completed root trace once. `context_expand` requires `pack_id`, expansion
handles, a new budget, and `expected_snapshot_id`; pack-only lookups are resolved
with a database-side ContextService pack-id query rather than a Python scan of
recent traces. If any snapshot component changed, the service returns a typed
conflict with `current_snapshot_id` and does not mix epochs silently.

### 31.4 Context Pack Contract

The normalized pack is versioned and budget bounded:

```json
{
  "contract_version": "1",
  "pack_id": "PACK-...",
  "trace_id": "QTR-...",
  "snapshot": {"snapshot_id": "SNAP-...", "created_at": "..."},
  "route": {"selected": "local", "reason": "...", "stop_reason": "sufficient"},
  "policy": {"applied_filters": [], "excluded": []},
  "budget": {
    "limit_tokens": 6000,
    "used_tokens": 4310,
    "reserved_tokens": 1500,
    "omitted_items": 7,
    "estimation_mode": "tokenizer"
  },
  "coverage": {
    "sufficiency": "sufficient",
    "contradictions_present": false,
    "omission_categories": []
  },
  "items": [],
  "next": [],
  "warnings": []
}
```

Budget enforcement covers total tokens, item count, per-item tokens, route caps,
and reserved expansion budget. Token accounting uses the selected model tokenizer
when available; otherwise it uses a conservative estimator and exposes
`estimation_mode`. The fallback estimator must be conservative for CJK and other
multi-byte text; it must not use an English-only characters-per-token divisor
that underestimates Korean, Chinese, or Japanese evidence. Truncation is never
silent: omitted items, omission categories, insufficiency warnings, and
expansion handles are explicit.

Selected provenance arrays preserve the selected pack order. Implementations
must deduplicate `source_span_ids`, report ids, synthesis ids, and memory-path
ids by first occurrence while iterating selected evidence items; they must not
sort those ids lexicographically after ranking.

### 31.5 Evidence Item Contract

Each selected evidence item carries stable identity and source validity:

- `item_id`, stable `record_id`, `record_hash`, `kind`, and DAG `layer`;
- compact `summary` or `claim` distinct from raw source text;
- authority, truth/support, and freshness state;
- ranking contributions and route/expansion reason;
- structured locator, locator status, and minimal supporting `source_span_ids`;
- immediate dependency ids;
- token cost and detail level;
- contradiction/uncertainty state;
- `expansion_handle` and `verification_handle`.

For source-supported items, all minimal support ids and locators must resolve or
the item is either excluded or returned with an explicit degraded/provisional
state. If an item still carries `source_span_ids` but no backing span/locator can
be resolved, it is returned as `truth_state=orphaned_support` with stale
freshness and an `unavailable` locator; it must not be labeled
`source_supported`. A working-looking link must never be fabricated.

Every cited span must have a registered source and a usable locator. A
representative locator may still point to a surviving span if another
is missing. The whole item then carries `orphaned_support` and `stale`.
For complete evidence, preserve a knowledge unit's indexed truth label
independently from textual support and formula preservation. A derived
insight or recorded contradiction remains one even with verified support.
Community reports and syntheses are derived evidence.

`context_verify` uses the typed artifact identity behind the displayed
record path. Inside the snapshot transaction, resolve direct dependency
IDs and explicit contradiction IDs. Include the cited source spans of
derived items, recorded artifact links, entity and relation inputs, report
members and the reports behind a synthesis. Recheck the owning claim or
graph record before joining those links. A retired claim, redirected entity
or expired synthesis can require a refetch even with unchanged source hashes.
The same rule applies to a rewritten claim, graph description, report or
synthesis whose ID and citations were preserved. Match the direct evidence
projection or the original complete search body and title against current
authoritative content. Keep only a digest of the complete search body in
trace diagnostics so a clipped excerpt cannot authenticate a replacement
that retains those words. A mismatch adds no verification action.
Check linked atom contradictions, unit flags and live graph conflicts.
For active contradictions with canonical endpoints, include authored
links directly for the entity. Batch-check extracted links against the
same live evidence as search. A unit must itself have a surviving assertion
on the link, even if another unit still supports the proposition.
Restrict link IDs to the admitted pack under a source filter. Return
deterministically sorted IDs and describe the checked scope in `warnings`.
An empty list means no recorded links in that scope. A legacy response
without the scope warning cannot establish even that. Verification makes
no semantic or mathematical consistency claim.

`context_expand` consumes successfully expanded handles from the root pack state.
Repeating the same handle in the same snapshot returns no duplicate item and
does not append another expansion action. Handles requested under an insufficient
budget are returned in `expansion_refused` with `reason=budget_exhausted` and
are not requeued in `next`; clients must raise the budget or refetch rather than
looping over the same handle.

### 31.6 Feedback Contract

`context_feedback` records append-only events with one of these types:
`relevant`, `irrelevant`, `incorrect`, `stale`, `insufficient`, `duplicate`,
`new_insight`, `correction`, or `promotion_request`.

Every event stores the root trace, pack, snapshot, client/purpose, target item or
claim, reviewed evidence/source span ids, user statement, classification, review
status, review actor/time, and any resulting insight, correction, or promotion
lineage. Feedback requests MUST provide both the root `trace_id` (`QTR-*`) and
`pack_id` (`PACK-*`); the backend looks up the trace directly and verifies the
pack belongs to that trace before appending the event. Feedback cannot alter
ranking, truth status, source files, or generated records until a separate
reviewed policy explicitly applies it. The operation returns
`ranking_or_truth_mutated: false`; an unknown feedback type returns
`error_type: invalid_feedback_type` and appends nothing. Each `FBK-*` event is
stored append-only as an ordered `feedback` child action on the root `QTR-*`.

Lifecycle integration stays within the quarantine. A `new_insight` event records a
provisional `pending` insight candidate (the same review queue used by
`curator_propose_correction`) and reports its id in
`resulting_lineage.insight_candidate_id`; the candidate is never applied to
source, generated records, or ranking until a human promotes it. `correction`
patching of generated nodes and explicit `02_Wiki/` promotion remain behind their
existing human-approval tools (`curator_propose_correction`,
`curator_promote_insight` / `promote_answer`) and are not auto-applied by feedback.

### 31.7 Migration And Retention Plan

The physical implementation is additive. Existing `query_traces` remain readable.
New context roots may continue to use `query_traces` for the root row while child
actions, snapshots, packs, and feedback are stored in new versioned records or in
explicit JSON columns/tables chosen during the migration phase. The migration
must be forward/rollback rehearsed on a copied DB before release. No permanent
dual retrieval implementation is allowed: compatibility adapters may preserve old
transport shapes, but retrieval and packing logic live in `ContextService`.

### 31.8 Route Admission And Rollback

`ContextService` serves every Plan-A retrieval route whose evidence is mapped into
the progressive pack path: `local`, `source-section`, `global`, and `explore`.
`local` and `source-section` are always-available safe baselines.

**Explore unification (v0.23.0).** The `explore` route no longer keeps a divergent
associative pipeline. Its *grounding evidence* is built through the same
`context_fetch` pack path as every other route — it produces a `PACK-*`/`SNAP-*`
snapshot, enforces `limit_tokens` via the shared budget, and records ordered
`CTXA-*` actions on the one root `QTR-*`. The behavior unique to explore —
generating follow-up questions and provisional insight candidates — is a
**synthesis-phase consumer** of that normalized pack (`QueryOrchestrator`), not a
second retrieval path. `explore` is admitted into the pack path but is **not** a
safe baseline: it may be disabled for rollback like `global`, in which case it
degrades to `local`. Because explore is now a normal admitted route, the public
`fetch_context` (MCP grounding) surface returns explore-route grounding for
discovery-signal questions instead of silently degrading them to `local`; the
follow-up/insight synthesis still only runs through the answer path, never through
`fetch_context`.

After the router chooses a route, ContextService applies an admission gate
**before any retrieval runs**, so a rejected route never produces a second or
divergent retrieval execution:

- A route that is not in the admitted set degrades to `local`.
- An admitted experimental route (currently `global` and `explore`) may be
  independently disabled for rollback via the `INCURATOR_DISABLED_ROUTES`
  environment variable (comma-separated) or a programmatic `disabled_routes`
  argument; a disabled route degrades to `local`. Safe baseline routes
  (`local`, `source-section`) are never disabled.

The decision is recorded as `route_admission` on both the response and the root
trace's `context_service` payload: `{requested, served, admitted_routes,
disabled_routes, downgraded}`. Exactly one `RTR-*` retrieval execution attaches to
the one root `QTR-*`; admission changes which route runs, never how many.

## 32. Exception Boundaries And Observable Degradation (v0.36.1)

CLI commands, MCP tools, and hidden plugin APIs may catch an unexpected
exception at their outer transport boundary to preserve their established exit
or JSON result contract. Internal operations must not use an unexplained silent
`except Exception: pass` fallback.

When an internal operation can recover:

- deterministic parsing, filesystem, and conversion fallbacks catch the
  specific expected exception classes;
- optional LLM/provider/client and cleanup boundaries may retain a broad catch
  only when arbitrary implementations can raise unknown exceptions, with an
  explicit reason and module logging;
- a requested operation that succeeds with degraded maintenance, discovery, or
  indexing reports the degradation through an existing `warnings` field or CLI
  warning where that surface already defines one;
- MCP stdio diagnostics use logging and never write plain text to protocol
  stdout.

False success is forbidden. A response must not claim that a requested
maintenance/indexing action completed when it was skipped after an exception.
Optional classification or suggestion failures may preserve deterministic
fallback output, but the suppressed cause remains observable in logs.


## 33. Temporary-Vault Cache Collection (v0.82.6)

`wiki gc plan` and `wiki gc run` share the same candidate inspection. A namespace
must be a real directory with regular `vault_root` and optional `state.sqlite`
files only. Resolve the recorded root before checking its temporary prefix; it
must be absent. Non-temporary, inaccessible or ambiguous roots are retained.
Symlinks, extra files/directories, backups, logs and pre-existing SQLite sidecars
prevent collection because their contents or active ownership are not proven
by this collector.

Candidate inspection opens only a private temporary copy through read-only
SQLite: opening a WAL-mode candidate directly can create sidecar files even for
a reader. Original named member identities, sizes, modification/change timestamps,
marker contents, root absence and directory identity are checked before and after
copy inspection; any observed change retains the original. No original sidecars
are removed and no candidate schema creation, migration, trigger repair or version
stamping occurs. Schema-object definitions and table types
must match a trusted current schema constructed in memory, and the database must
carry exactly one current schema-version record. Unknown/old/partial schemas are
retained unchanged. Every ordinary or logical virtual application table must be
empty: zero sources alone does not establish absence of tombstones, provenance,
diagnostics or local job history. Only the exact recognized schema metadata,
SQLite sequence bookkeeping and trusted FTS shadow tables are exempt. Initialized
empty FTS metadata must not make an otherwise empty current database uncollectible.

The collector retains planned directory/file identities and marker contents
internally without changing CLI JSON. Immediately before removal it inspects
again and skips candidates whose identity, marker, contents or root eligibility
changed. Counts reflect only removed namespaces, with freshly observed sizes.
This rejects stale previews; it is not an atomic lifecycle lease against a
background process writing after the final observation. No production vault,
retention setting, tombstone policy or prompt/session lifetime contract changes
as part of this cache-preservation correction.

### Knowledge answer and retrieval timing

For direct sidebar questions with automatic Knowledge, lead with the
answer and keep necessary reasoning and evidence links. The user's
requested depth and the needs of the question take precedence. The
application imposes no new output limit and keeps the selected effort.

On eligible Apple Silicon plugin fetches, the initial parallel vector
read may use the bounded read-ahead described in the search engine spec.
The optional system utility receives a local state file path and byte
count. Its streams point at the null device. No user prompt is passed.
SQLite remains the sole authority for membership, order and freshness.

### Cross-page method evidence (v0.87.3)

Keep the original method ranking, independent same-page repairs and
relevant graph context. A single verified qualifier can follow the
primary prefix in Research and Discovery. Use the existing working
query to check relevance, without another model call or requiring the
question to name an unanticipated exception. Give the qualifier its own
span, page and budget. In the initial pack, label its summary with the
anchor ID only if both exact, same-document citations were selected.
The relationship is a retrieval cue. Never attribute a comparison,
exception or contradiction to an author based on the link alone.
Prefer already sufficient excerpts over repeated reads and combine
independent source checks when possible. Off retains its existing rules.

Respect explicit scope in both the original and working query before
expanding a condition. Skip bibliography-bearing paragraphs and limit
a consequence to the adjacent sentence, retaining numbered table references
and their inline examples. When a verified passage already states an
explicit matching exception, suppress lower-confidence additions
without suppressing independently corroborated threshold exceptions.

### Explore graph traversal and path recording

Seed terms share a read snapshot, with the existing per-term limit and
canonical alias resolution. Each bounded graph walk reads its active
relations, support and optional domain labels in a separate SQLite
snapshot. Release that snapshot before applying the workspace policy
to the resulting paths. Record the admitted paths
in one separate transaction, preserving their order, scores, individual
`MPATH-` IDs and source spans. An empty list requires no write. If any
insert fails, propagate the failure and roll back this entire batch.
The subsequent query trace still has its own transaction.

For Discovery on an identified paper with unrestricted page scope, the
first original can also identify a bounded shortlist of projected
method and concept descriptions. The projection supplies candidate
IDs only. Use the current canonical row and require its entire citation
set to resolve to that one permitted PDF. Ignore unknown or stale IDs
and preserve the user's explicit reference scope. Do not promote paper
titles merely because they repeat words from the question.
Decline malformed citation lists, reference-only descriptions, publication
claims and descriptions that repeat only the entity name. A match against
the paper title alone is insufficient. Explicit page ranges keep their
scope in both the question and the translated search terms.
The named paper's words still need independent subject support even if
the body repeats its title. An inline reference can accompany a genuine
method explanation.

For an unambiguously named paper with insufficient short prose, verify
long page text under the same source, scope, revision and loss checks.
Return only contiguous original windows within the existing preview cap.
Limit supporting method and limitation retrieval to locally supported
statements. Require corroboration beyond title repetition, retain units
on counted requirements, and reject ambiguous matches. Independent
passages imply no new verified connection. Keep the normal fallback.

#### Moved Markdown source spelling

Verify the registered, NFC and NFD forms of both paths. Reject an
occupied former location, competing files, symbolic paths and malformed
names. Use the proven on-disk spelling for reading and navigation.
Retain normalized ownership and policy checks.
