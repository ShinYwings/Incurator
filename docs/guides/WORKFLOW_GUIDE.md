# Incurator System Workflow

> This document explains how the three components of Incurator work together.

---

## 1. System Components

Incurator consists of three independent components.

```text
┌─────────────────────────────────────────────────────┐
│                   Obsidian Vault                    │
│                                                     │
│  ┌──────────────────────┐   ┌─────────────────────┐ │
│  │  Obsidian Plugin     │   │  .curator/ (backend) │ │
│  │  (incurator-agent)   │◄──►  Collections/       │ │
│  │  - Chat sidebar      │   │  L1 ~ L4 DAG        │ │
│  │  - Inline edit       │   │  state.sqlite       │ │
│  │  - PDF context       │   └──────────┬──────────┘ │
│  └──────────┬───────────┘              │            │
│             │ MCP                      │ wiki CLI   │
└─────────────┼──────────────────────────┼────────────┘
              │                          │
              ▼                          ▼
   ┌─────────────────────┐   ┌───────────────────────┐
   │  AI Agent (MCP)     │   │  wiki commands        │
   │  Claude Code        │   │  wiki add / query     │
   │  Antigravity        │   │  wiki sync / query    │
   │  Codex              │   │  wiki status / lint   │
   └─────────────────────┘   └───────────────────────┘
```

| Component | Role | Entry point |
|-----------|------|-------------|
| **Curator backend** | Source ingestion, 4-layer DAG, search | `wiki` CLI |
| **Obsidian plugin** | AI chat, inline edit, PDF handling inside Obsidian | Obsidian UI |
| **Agent MCP server** | Exposes Curator tools to AI agents (Claude Code, etc.) | `wiki mcp` |

---

## 2. Vault Location Structure

Understanding the **three distinct paths** in Incurator is essential.

| Path | Role | Example |
|------|------|---------|
| **Wiki system** | Where `wiki` CLI code lives | `/path/to/incurator/` |
| **Vault** (`VAULT_ROOT`) | Where raw files and `.curator/` reside | `/path/to/vault/` |
| **Workspace** | Where project-specific `curate.yml` lives | `<vault>/01_Workspaces/MyProject/` |

The `VAULT_ROOT` environment variable (or `env.VAULT_ROOT` in MCP config) must always point to the **Vault path**.

---

## 3. 4-Layer DAG Structure

Incurator processes source documents through four levels of abstraction.

```text
[Source file]  (03_Notes/, 04_Resources/, 02_Wiki/, etc.)
     │
     │  wiki add
     ▼
[L1: Contexts]  (DB Record: source_spans)
  - One context summary per source
  - Preserves original content, metadata, hash linkage
     │
     │  wiki build (L2 pass)
     ▼
[L2: Atoms]  (DB Record: knowledge_units)
  - Atomic knowledge units extracted from L1
  - One fact / claim / conclusion each
  - Includes verification evidence (citations)
     │
     │  wiki build (L3 pass)
     ▼
[L3: Concepts]  (DB Record: graph_entities/relations + community_reports)
  - Thematic clusters grouping Atoms from multiple sources
  - Cross-source comparison and synthesis
     │
     │  wiki build (L4 synthesis pass, automatic after L3)
     ▼
[L4: Synthesis]  (DB Record: synthesis_nodes) → .curator/Collections/04_Synthesis/SYN-UUID.md
  - SHARED, workspace-independent, corpus-wide cross-cutting insights
  - Distilled from all community reports (the "synthesis"/permanent-note tier)
  - Durable knowledge — NOT tailored to any one workspace
  - Regenerated wholesale; skipped when the report corpus is unchanged
     │
     │  query (dynamic Curation lens — never stored)
     ▼
[Curation]  per-workspace/query selection & recombination of L3/L4 nodes
  - Biased by the workspace curate.yml Knowledge Requirement Spec
  - Produced fresh on every query; not a frozen file
```

> **L4 Synthesis vs. Curation.** The synthesis layer is the durable shared top of
> the knowledge graph, just like the synthesis tier in other LLM wiki repos.
> **Curation** is the dynamic lens *above* it: it selects and recombines L3/L4
> nodes per workspace/query and is never persisted. v0.3.1 has no frozen
> per-workspace Exhibition file.

---

## 4. Core Workflows

For exact command flags and command-by-command definitions, use the canonical
[CLI Reference](USER_GUIDE.md#cli-reference). This guide keeps the workflow
sequence and operational context only.

### 4-1. Source Ingestion and DAG Construction

```bash
# 1. Initialize Vault (once)
wiki init /path/to/vault

# 2. Add sources (wiki add) — register + instant L1 only (no LLM)
#    A specific file or entire directory
wiki add 03_Notes/paper.pdf
wiki add 04_Resources/

# Internally (Math-Aware v0.2.2):
#   - SHA-256 hash for deduplication
#   - Hybrid pipeline: defaults to pymupdf4llm (Markdown) parsing, integrates with VLM parsers when needed
#   - AST-based chunking: protects math formula blocks ($$...$$) during text splitting
#   - L1 Context file created immediately from structure → returns at once
#   - No LLM call; the source is searchable (BM25) as soon as L1 lands

# 3. Build L2/L3 (wiki build) — the deep, LLM-heavy pass
wiki build            # queue L2/L3 to the background worker (non-blocking)
wiki build --wait     # run L2 (Atoms) → L3 (Concepts) synchronously now
#   - Progress: the plugin Dashboard reads backend-local runtime state

# Shortcut: do steps 2–4 (add → build → embed → sync) in one synchronous command
wiki update
```

> **Two-step ingest**: `wiki add` registers sources and generates instant L1
> (structural, no LLM) — fast and offline-capable. `wiki build` runs the deeper
> L2/L3 extraction; by default it queues to the MCP server's background
> IngestWorker, or use `--wait` to run now. L2 extraction sizes its section
> batches according to the active LLM client's prompt budget, so CLI-backed
> providers receive smaller prompts than local high-context models. If a large
> PDF or Markdown batch fails validation, L2 retries it as smaller
> source-span-preserving batches before marking the source failed, and a failed
> run publishes no partial L2 units. Monitor via `wiki status` or
> the plugin Dashboard. L4 Synthesis is produced by `wiki build`; workspace
> curation is a dynamic query lens rather than a separate staging pass. If no
> eligible community reports exist, the L4 pass ends as `skipped` instead of
> leaving sources pending.

When the evidence behind a community changes, `wiki build` discards its
outdated prose. A reply that arrives after its report changed or retired
cannot restore that prose. L4 can still run on the completed reports if
another L3 report fails. The error message identifies each failed layer,
and the search index refreshes from the committed results before the build
reports the failure. A failed L4 database write preserves the previous
layer and its citations. Retry the build to process the remaining work.

### 4-2. Advanced Workspace Curation

```bash
# Create curate.yml in a Workspace folder (manually or via wiki workspace init)
# Full field reference:
#   USER_GUIDE.md#curateyml--workspace-configuration-reference

# Generate a workspace-biased dynamic answer via query
wiki query "Your query here" --workspace 01_Workspaces/MyProject
```

### 4-3. Search and Query

```bash
# Natural language query (BM25 + vector + LLM rerank + Dynamic 2-Step RAG)
wiki query "How to estimate camera poses without COLMAP in Gaussian Splatting?"

# Query with an explicit workspace (curate.yml-biased dynamic curation)
wiki query --workspace 01_Workspaces/MyProject "Summarize our goals."

# Rebuild search index
wiki reindex

# Check overall status (includes background job progress)
wiki status

# DAG integrity check (v0.2.1 — incremental by default)
wiki sync              # default: revalidate only changed nodes (~1s when nothing changed)
wiki sync --full       # full revalidation (pre-v0.2.1 behaviour)
wiki lint

# When the MCP server is not running or you want foreground processing
wiki jobs list
wiki jobs run          # process queued L2/L3 background jobs now
wiki jobs cancel <id>  # cancel a queued job before a worker claims it
wiki jobs rerun <id>   # requeue a completed/failed/cancelled job; queued is a no-op
wiki jobs events <id>  # a job's history oldest-first: how it got where it is
```

The default `wiki --help` surface is intentionally limited to daily user
workflows. Integration and development commands remain callable but are hidden
from the normal help listing: `wiki plugin ...` for Obsidian plugin JSON calls,
`wiki mcp ...` for external agents, `wiki testbed ...` for development
fixtures, and `wiki devices ...` for launcher diagnostics.

> **wiki sync default changed (v0.2.1)**: On an unchanged DAG, `wiki sync` only runs a
> content_hash scan (~0.6 seconds). Only changed nodes and their downstream are LLM-revalidated.
> Use `--full` for a complete revalidation.

> **wiki sync records unreadable regions (v0.52.2)**: PDFs that store their
> equations as pictures lose those regions entirely at ingest — the text never
> enters the knowledge base. `wiki lint` has reported this since v0.49.0, but
> only sources ingested after v0.49.0 carried the record itself. `wiki sync`
> now backfills it for older sources and reports the count
> (`Recorded 130 unreadable region(s) that predate the extraction-loss check.`).
> It is deterministic, makes no provider call, re-reads nothing from disk, and
> is idempotent — run it as often as you like. `--no-fix` and `--dry-run` skip
> it like any other repair.
>
> What changes for you: when a question lands on one of those regions, the
> answer now says the region is an image, gives its size, and names the two
> ways to read it — snip it in the PDF viewer, or set `llm.vision_model` in
> `.curator/settings.yml` and re-add the source. Previously it hedged without
> saying why. **This still does not recover the equation**; it tells you
> precisely what is missing and how to get it.

> **Curation-native Queries**:
> - **Workspace Agent**: When a workspace is specified, queries use the persona
>   and Knowledge Requirement Spec in `curate.yml`.
> - **Vault Agent**: General vault queries use the global fallback persona.
> - **L3/L4 Evidence**: Queries select from L3 Concepts, L4 Synthesis nodes,
>   memory paths, source sections, and insight candidates as needed.
> - **No Frozen Query Artifacts**: Query answers are sessionless and traced with
>   `QTR-` records; explicit promotion writes reviewed results to `02_Wiki/`.

> **Background worker fallback**: When the MCP server is running, IngestWorker processes
> queued jobs automatically. During tests or offline CLI use, `wiki jobs run` drains the
> same queue in the foreground. Use `wiki jobs cancel <id>` for a queued job that
> should not run, and `wiki jobs rerun <id>` to retry a completed, failed, or
> cancelled job. Running `wiki jobs rerun <id>` against an already queued job
> succeeds without creating a duplicate. `wiki jobs list` shows where a job is
> now; `wiki jobs events <id>` shows how it got there, oldest first — the
> difference between a job that is working slowly and one that has stopped,
> which the single latest-phase row in `ingest_jobs` cannot express.
>
> From v0.59.0 an L2 job emits one event per extraction batch, so the history
> gains a line every LLM call and `wiki jobs list`'s percentage advances through
> L2 instead of holding at 10% until the phase ends. Judge liveness by how old
> the newest event is, not by the row. If a busy database costs the job a line,
> `wiki jobs events` says the history is incomplete rather than letting a gap
> read as a quiet job.

> **Instant L1 / L2·L3 Separation**: `wiki add` always creates the CTX, ToC,
> section markers, and coarse Atom Candidates instantly from parser structure
> without an LLM call (structural L1). Starting in v0.2.2, this step uses
> **AST-based chunking** to preserve math formula blocks such as `$$...$$`
> during text splitting. Source-derived parser heading wikilinks are rendered as
> plain text in CTX projections so generated files do not create broken links.
> Downstream extraction, community-report synthesis, and query answers must
> preserve central equations, formulas, and code expressions exactly when they
> are needed for the claim or answer.
> Deep L2/L3 extraction is separated from `wiki add`
> and performed by the distinct `wiki build` command. By default this queues
> background work; `--wait` requests synchronous execution. In MCP flows,
> `curator_register_source` maps to L1 registration and `curator_build_source`
> maps to L2/L3 building.

> **v0.2.1 performance path**: L2 runs multiple section-aware batches in parallel
> when the LLM client can be safely cloned. L3 tries embedding-based clustering
> first and falls back to the legacy LLM clustering plan only when embeddings are
> unavailable.

---

## 5. Obsidian Plugin Workflow

The plugin acts as an AI assistant inside Obsidian, optionally integrating with the Curator backend.

```text
Plugin standalone:
  User chat → Direct LLM call (Antigravity/Claude/OpenAI/DeepSeek/Ollama)

With Curator backend:
  User chat → Plugin calls backend tools → Curator searches the derived corpus
            → LLM generates an answer grounded in traceable evidence
```

### PDF Processing Flow (v0.2.1 — Adaptive Routing)

```text
Open PDF in Obsidian
     │
     │ local PDF.js context first; status only when backend fallback is needed
     ▼
┌─── Unregistered ──────────────────────────────────────────────┐
│ ephemeral L1 mode: PDF.js in-memory parsing                   │
│ plugin UI: "+ Add to Incurator" button                        │
│ local context first; read-only backend parse fallback          │
│ passive chat never imports/registers the PDF                   │
└───────────────────────────────────────────────────────────────┘
     │
     │ user clicks "+ Add" or calls import_source
     ▼
┌─── Processing ────────────────────────────────────────────────┐
│ external PDFs: create 04_Resources markdown reference stub     │
│ backend writes instant structural L1 CTX without an LLM call   │
│ L2/L3 extraction runs in the background                        │
│ L1-complete fallback/section requests use the CTX projection   │
└───────────────────────────────────────────────────────────────┘
     │
     │ L3 complete
     ▼
┌─── Added / L3 complete ──────────────────────────────────────┐
│ plugin UI: inactive "Added" badge                            │
│ agent: curator_query(question, workspace_path="...") available│
└───────────────────────────────────────────────────────────────┘
     │
     │ dynamic curation query
     ▼
Answer with Sources & Trace
```

The handoff is priority-based. Visible PDF.js text, selections, and crops stay
the fastest context even after registration. When local context is unavailable,
an L1-complete registered source is served from its durable CTX projection and
`toc_id` locators. If the projection is missing or preview-only, the backend
reports the degradation and may reparse the original PDF read-only. Only an
explicit Add action registers a source; L3-complete sources additionally enable
concept-grounded `curator_query`.

---

## 6. Agent Workflows

There are two agent access paths:

- **Obsidian plugin agent on the same device** uses shared runtime snapshots and
  hidden `wiki plugin ...` JSON commands. It does not start `wiki mcp` for
  local backend access.
- **External workspace agents** such as Claude Code, Claude Desktop,
  Antigravity, or other MCP clients use `wiki mcp`.

Keep these paths separate. Add same-device Obsidian plugin features under
`wiki plugin ...`; add external-agent features to the MCP server.

### External Agent (MCP) Workflow

AI agents like Claude Code and Antigravity access Curator through the MCP server.

#### Starting the MCP Server

```bash
# Run the MCP server with an explicit Vault path
VAULT_ROOT=/path/to/vault wiki mcp

# Or set it in your MCP client configuration:
# {
#   "mcpServers": {
#     "incurator": {
#       "command": "wiki",
#       "args": ["mcp"],
#       "env": { "VAULT_ROOT": "/path/to/vault" }
#     }
#   }
# }
```

### Agent Session Flow

```text
Agent session starts
     │
     │ 1. curator_check_workspace(workspace_path)
     │    → Validate curate.yml and install agent rules
     ▼
Domain query occurs
     │
     │ 2. curator_fetch_context(query, workspace_path)
     │    → Return a bounded ContextService pack for agent grounding
     │    → curator_query may synthesize only over that exact pack
     ▼
Answer generated (with citations from search results)
     │
     │ (Optional) Reviewed insight promoted
     │ 3. curator_add_knowledge(insight, context)
     │    → Write human-reviewed note to 02_Wiki/
     ▼
Session ends
```

### Key MCP Tools

| Tool | Purpose |
|------|---------|
| `curator_check_workspace` | Verify Workspace state and install rules at session start |
| `curator_fetch_context` | Return a bounded normalized context pack for agent grounding |
| `curator_query` | Natural language answer with Sources & Trace |
| `curator_workspace_init` | Create a new Workspace (interview-style wizard) |
| `curator_add_knowledge` | Promote reviewed conversational knowledge to `02_Wiki/` |
| `curator_propose_correction` | Propose a reviewed correction over generated nodes |
| `curator_get_node` | Retrieve content of a specific node (CTX/ATM/CON/SYN) |

Plan F routes both external MCP agents and the Obsidian agent through the same
ContextService pack contract. Equivalent request, scope, budget, and snapshot
inputs must produce equivalent normalized backend packs even though each client
formats its final provider prompt differently.

---

## 7. Installation Flow

```bash
# 1. Clone the repository
git clone https://github.com/your/incurator.git
cd Incurator

# 2. Full install (backend + plugin)
./setup.sh

# 3. Initialize Vault
wiki init /path/to/your/vault

# 4. MCP config auto-update (handled by setup.sh or wiki init):
#    wiki init updates these files automatically:
#    - ~/.antigravity/settings.json
#    - ~/.antigravity/mcp_config.json
#    - <vault>/.claude/settings.json

# 5. Add sources
wiki add 03_Notes/

# 6. Verify search
wiki query "First question"
```

---

## 8. Data Flow Summary

```text
[Human Layer]
  03_Notes/ ──┐
  04_Resources/ ──┤── wiki add ──► L1 CTX ──► wiki build ──► L2 ATM ──► L3 CON
  02_Wiki/ ───┘                                                           │
                                                                          │ wiki query
[Machine Layer (state.sqlite DB)]                            ▼
  .curator/Collections/04_Synthesis/ ◄─────── L4 SYN (shared)
                    │
         ┌──────────┼──────────┐
         ▼          ▼          ▼
    wiki query  MCP Agent  Obsidian Plugin
   (CLI search) (AI agent)  (chat sidebar)
```

---

## 9. v0.3.2 Curation-Native Compile Model

v0.3.2 makes the Curator a **compiler** whose intermediate representation and
search index both live in the DB. The markdown collection is a derived,
disposable Obsidian projection, not the search corpus.

- **`state.sqlite` is the single source of truth** for curation knowledge:
  `source_spans`, `knowledge_units`, `graph_entities`/`graph_relations`,
  `community_reports`, `memory_paths`, dependencies, prompt runs, insight
  candidates.
- **`.curator/Collections/` L1–L4 markdown (CTX/ATM/CON/SYN) is emitted FROM the
  DB** for Obsidian inspection. It is not authoritative and can be re-emitted at
  any time — no DB↔file drift. No-op re-emits do not advance L4 synthesis
  revisions.
- **Search is DB-native**: FTS5 over authoritative records, chunk-level vectors,
  typed query expansion, RRF, and configured reranking. Current chunk embeddings
  are reused only when the configured embedding identity is available.
- **L4 Synthesis is a generated search projection**, not an editable human
  artifact. Durable human-reviewed results are written only by explicit
  promotion to `02_Wiki/`.

Forward compile flow:

```text
wiki add   → parse (no LLM) → DB source_spans            → emit CTX projection
wiki build → LLM            → DB knowledge_units          → emit ATM projection
           → LLM+embeddings → DB entities/relations/reports→ emit CON projection
           → DB-native search rows/chunks/embeddings
wiki query → route → typed expansion + FTS5/vector/RRF/rerank + DB graph traversal → answer + QTR
```

### 9.1 Query Routes

`wiki query "..." --route <route>` answers through the v0.3.1 `QueryOrchestrator`:
`local` (entity/fact), `global` (community reports), `explore` (memory paths +
insight candidates), `source-section` (one source), or `auto` (orchestrator
selection). Without `--route`, `auto` runs. The same routing is available to
agents via MCP `curator_query` / `curator_explore`. As of v0.20.0 every route —
explore included — grounds on the unified `ContextService` pack (`PACK-*`/`SNAP-*`
snapshot + shared token budget); explore's follow-up/insight generation runs as a
synthesis step over that pack rather than a separate retrieval path
(SYSTEM_BEHAVIOR §31.8).

### 9.2 Backprop & Insight Lifecycle (Backward Pass)

Human/agent feedback is a **loss signal**. The backward pass classifies a change
before any patch and protects source truth:

- Agents classify feedback with MCP `curator_propose_correction`: correction /
  contradiction / derived_insight / style_only / promotion_request / ambiguous.
  The tool returns a recommended action and affected generated node ids without
  patching automatically. Derived insights may become provisional **insight
  candidates**. `03_Notes/`/`04_Resources/` are never edited.
- `wiki insight list|show|promote` (or MCP `curator_list_insight_candidates` /
  `curator_promote_insight`) review candidates; promotion writes only `02_Wiki/`.

### 9.3 Prompt Traceability

Every LLM call is a registered, versioned prompt contract that records a
`prompt_runs` (`PTR-`) trace (model, validator status, input/output hashes).
Prompt versions use `v<integer>(.<integer>)*`; malformed versions are rejected,
and latest/list ordering is numeric (`v10` follows `v9`). If provider failover
succeeds, the trace records the response-bound provider/model that produced the
stored output, not the failed primary captured when the row opened or a primary
that recovers before validation finishes.
If the provider call raises after the trace is opened, the trace is closed as
`failed` with the exception recorded instead of remaining `pending`.
Inspect with `wiki prompt list|show|trace|eval` or MCP `curator_get_prompt_trace`.
Every query records a `QTR-` trace linking its route, evidence, and prompt runs.
If query synthesis fails, the QTR keeps its retrieved evidence, links the failed
PTR, and records a failed synthesis child action. CLI, MCP, and hidden plugin
surfaces expose that same existing-field failure; only the CLI/hidden command
exit status changes to 1.

---

## 10. v0.8.0 Evidence Compiler Integrity

v0.8.0 hardens the forward compile flow of §9 with claim-level grounding and
atomic publishes (specs: SCHEMA.md §20, SYSTEM_BEHAVIOR.md §26):

- **Minimal claim support**: `wiki build` records, per L2 claim, the minimal
  span set that entails it (`claim_supports` rows with roles
  `primary`/`contextual`/`formula`) and validates it. A real span id alone is
  no longer treated as proof of support.
- **English generated L2 fields**: generated Atom names and statements are
  validated as English. Non-English generated output triggers one repair retry
  and is not published if it still fails.
- **Staged generations**: each compile runs inside a `GEN-` compiler
  generation. Generation-owned claims, supports, and graph state publish
  together only after the audit gate passes; a failed compile discards the
  staged generation and the previous one keeps serving. Stable projection
  identity/dependency rows and disposable markdown/search output are completed
  from the DB in the recoverable post-publish phase.
- **Recoverable projection phase**: after the authoritative DB transaction,
  stable Atom ids and dependency rows are persisted before derived files are
  emitted. If projection or search refresh fails, the generation remains
  authoritative and the source is marked with a post-publish projection error.
  A pending marker is committed with the generation, so interruption before an
  error can be recorded follows the same recovery path. Retrying rebuilds every
  derived projection and search row from the DB, then refreshes the generated
  ATM/CON/SYN page-hash baseline so the next sync does not misclassify that
  output as a manual edit. Preserved live CTX hashes are not rewritten; only an
  orphan CTX removed by recovery loses its hash. Recovery does this without
  another LLM call or a replacement generation.
- **Idempotent rebuilds**: re-running `wiki build` on unchanged sources reuses
  the authoritative generation's ids, hashes, and counts — no duplicate
  accumulation.
- **Edit/delete/split reconciliation**: changing a source regenerates only its
  measured dependency closure; claims that lost their source basis are
  retired (kept for audit, removed from serving), and stale spans are
  reconciled instead of lingering.
- **Complete source removal**: local removal and an imported source tombstone
  close the same transaction over generations, claims, graph supports/reports,
  synthesis, spans, and device-local derivatives. Shared graph state remains
  only with live independent support, and serving queries require live source
  provenance even before rematerialization finishes. If the post-commit
  projection refresh fails, removal remains committed and reports
  `wiki sync --reemit` as the deterministic repair.
- **Formula lifecycle**: central formulas survive distillation intact or as
  exactly linked formula evidence. Selective visual recovery runs only on
  measured loss regions (`fragmented`/`image_only`/`parser_omitted`), is
  stored separately from raw evidence, and never overwrites parser output.
- **Full-span evidence**: evidence packs hydrate the exact span text from the
  source file (hash-verified) instead of presenting the 200-character preview
  as the evidence.
- **Audit in lint**: `wiki lint` reports Compiler Integrity telemetry.
  Failed/stale/unchecked claims are excluded from serving and do not create sync
  review blockers by themselves; lint fails only on structural violations in
  the served DAG, such as dangling support references or inconsistent formula
  evidence.

---

## 11. v0.9.0 Graph Quality

v0.9.0 compiles the trusted v0.8.0 claims into a reversible, support-aware
knowledge graph and a deterministic community hierarchy (specs: SCHEMA.md §21,
SYSTEM_BEHAVIOR.md §27). It builds on §10 — graph construction consumes only one
fully published claim generation:

- **Safe entity merging**: similar names are only ever *candidates*. Synonyms,
  abbreviations, and translations merge only after type/context/contradiction
  guards pass; ambiguous homonyms (e.g. "Mercury" planet vs. element) stay
  unmerged until decided. Every accepted merge keeps the original identity and a
  complete rewrite record, so it can be reversed exactly.
- **Extracted relations are propositions with independent support**:
  re-extracting the same relation *adds* claim-level support instead of
  overwriting it. Independence is
  counted by source lineage, so copied/forked sources count once — not as
  multiple confirmations. A relation needs **≥1 independent source lineage** to
  become `active` (v0.43.0; only zero verified support is `unsupported`), so a
  vault of distinct papers builds concepts and reports normally — the previous
  ≥2 rule excluded no duplicates, since the lineage hash already collapses them,
  and instead excluded every fact only one paper states (live wiring: the L2
  compile writes one `graph_relation_supports` row per asserting claim keyed by the
  source's lineage; `wiki build`/`wiki update`'s L3 then grounds reports only on the
  corroborated `active` relations).
- **Evidence after edits and sync.** The graph rebuild checks each assertion
  against its claim, source generation and cited passages. It marks obsolete
  assertions stale individually. A relation stays active when another
  eligible claim still supports it. If the latest description has lost its
  evidence, reports and search show the relation with the surviving citations
  and omit that description. The original record remains available for
  inspection. Missing ownership data during sync alone does not invalidate
  an assertion on other devices.
  If a device receives an assertion before its claim, generation or cited
  passage, the graph excludes that assertion until the missing records
  arrive. Rebuild after sync to restore eligible evidence. A separate
  verified claim can keep the same relation available in the meantime.
  Until then, search also excludes imported relations awaiting their
  endpoints or support records and reports that still cite missing evidence.
- **Authored note topology**: exact internal wikilinks, embeds, tags, and
  frontmatter wikilinks from registered visible `.md` and `.markdown` notes
  compile as deterministic `authored` edges. Pipe labels and heading/block
  fragments still resolve to the note/asset page; bounded balanced nested
  labels, balanced Markdown destinations, and safe parent-relative paths work.
  Escapes and percent encoding are normalized once. Escaped syntax,
  numeric-only pseudo-tags, code/comments, ambiguous targets, external paths,
  hidden paths, and traversal outside the vault fail closed. Portable paths are
  Unicode-normalized. Edits, renames, deletes, and file-type changes retire
  stale edges atomically; replica import restores exact winner-generation
  membership before authored topology is served. Reconciliation still runs
  with one generation, so a source tombstone cannot leave its topology active.
- **Relation lifecycle**: an extracted relation is `active` only with verified
  independent support and resolved endpoints. An authored relation is `active`
  when its exact structure belongs to the current successful source generation;
  it never receives synthetic factual support. Weak extracted edges are
  `quarantined` with a reason
  (`unsupported`, `self_loop`, `contradiction`, `bridge_risk`,
  `endpoint_unresolved`; `copied_source_only` is retired as an outcome in
  v0.43.0 and kept only so historical rows stay decodable) and a re-eval
  trigger. A relation is
  never a "duplicate": re-asserting the same proposition aggregates support onto
  the one relation, so an edge is either `unsupported` or valid with aggregated
  support — there is no duplicate to quarantine. Authored links and extracted
  relations stay separate classes. Only `active` relations build topology and
  explore paths.
- **Deterministic hierarchy**: the community algorithm is benchmark-selected;
  the same graph + config + seed yields the same hierarchy every time, with
  filtered connected components as an explicit degraded fallback. No unexplained
  giant component.
- **Claim-grounded reports**: active authored edges may shape community
  membership, but community reports cite only exact eligible extracted claim
  support — authored links never become factual evidence. Authored-only
  components produce no fabricated factual report. The broad "whole community"
  fallback is removed. Reports whose inputs change retire and regenerate before
  synthesis uses them; replica reconciliation preserves an imported report that
  already records the winning authored relation as a dependency.
- **Fresh graph search**: retired authored relations and authored note/asset/tag
  entities with no active edge are removed when graph search is rematerialized,
  including after explicit source removal.
- **Confidence is not a noise dial**: relation `confidence` is *not* used as a
  serving-time filter (production values were all 0.9–1.0); quarantine decisions
  use support eligibility and structure, not a raw-confidence cutoff.
- **Audit in lint**: `wiki lint` gains a Graph Quality section asserting no
  references to merged-away entities, no invalid active relations, no unresolved
  endpoints, claim-grounded reports, and 0 homonym false merges; it exits
  non-zero on release-blocking violations.

---

## Related Docs

- [Plugin Guide](PLUGIN_GUIDE.md) — Obsidian plugin features in detail
- [MCP User Guide](MCP_USER_GUIDE.md) — AI agent MCP connection setup
- [User Guide](USER_GUIDE.md) — CLI command reference
- [System Philosophy](../philosophy/ABOUT_KR.md) — Curator/Artist metaphor background
