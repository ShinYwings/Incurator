# Incurator Search Engine Schema (v0.88.0)

**Local mathematical grounding.** Consider meaningful words from the original question together with the working query. A short group of directly supported or strongly corroborated Markdown displays can accompany the answering passage within the existing evidence budget. Treat section-level matches as candidates. Preserve explicit anchors, first-choice verified equations, source permissions and complete citations. Do not infer equation order from row IDs. A stale location alone cannot establish identity. Require matching current source and structural evidence before recovering a moved passage. A graph subject may nominate a display only via its own current, single-section citations. Require an exact match of cited IDs as well as row count. For translated Korean questions, complement the ranked results with at most two small Markdown sections matching three or more original terms in the paragraph. Require current, permitted source spans. An empty translated result can still admit a native match. Reject a whole native group if another copy of its paragraph or display is stale or contradictory. Skip this extra lookup for more than 64 distinct Korean terms, explicit anchors, quoted phrases and exclusions.

On Apple Silicon the bundled Qwen3 0.6B reranker may use Metal when llama.cpp reports GPU support. Retry CPU initialization if offload is unavailable. Keep candidate count, score interpretation and embedding identity unchanged.

Lexical queries skip model setup and Ollama eviction. Only hybrid reranking
loads the ranker. For the bundled Qwen3 embedding model, bound native context
allocation to the existing 512-token evaluation batch. Preserve the instruction,
input truncation, pooling and vector space. Evaluate each rank pair independently
and reject an absent logit. A global search fallback uses the same original
question, workspace scope and exclusion accounting as local search.
Recheck indexed report and synthesis content, dependency identity and cited
spans against the current graph before returning hits or recording them in
diagnostics, including while a rebuild has yet to refresh the search index.

**Natural language mathematical evidence (v0.85.0).** For local
questions with no explicit source anchor, use existing support edges to
reach indexed equations. Verify claim identity and source scope before
following a citation. Bounded same-section math can also be supplied as
context with its own citation. It cannot certify a generated claim. Keep
the original hit, other ranked alternatives and existing budget checks.
There is no additional model call or persistent index for this step.

Audience: Incurator backend, Obsidian plugin, MCP clients, and coding agents.

This file is the concrete schema source of truth for the v0.3.2 DB-native search
engine. It is split out from `docs/specs/curator_schema/SCHEMA.md` so the
Curator DAG schema stays focused on knowledge records while search indexing,
retrieval providers, expansion, embeddings, and query traces have their own
contract.

The search engine stores its state inside the machine-local
`<repo>/.cache/vaults/<vault-key>/state.sqlite`; the
split is documentation/contract separation, not a separate runtime database.

## 1. Configuration Schema

v0.3.2 DB-native search uses backend-owned embedding, query-expansion, and
reranker providers. The default local profile is llama-cpp Qwen3 0.6B for both
embedding and reranking:

```yaml
search:
  backend: native
  query_expansion: true
  expansion_recovery_only: true
  expansion_vector_confidence_floor: 0.35
  expansion_min_lex_hits: 5
  query_expander: ""              # "" | llama-cpp::<model-name>
  query_expander_model_path: ""   # optional machine-local GGUF path
  embedding: llama-cpp::qwen3-embedding-0.6b
  embedding_dim: 1024
  embedding_model_path: ""        # empty -> host cache fallback
  embedding_gguf_repo: Qwen/Qwen3-Embedding-0.6B-GGUF
  embedding_gguf_file: Qwen3-Embedding-0.6B-Q8_0.gguf
  rerank: true
  reranker: llama-cpp::qwen3-reranker-0.6b
  reranker_model_path: ""         # empty -> host cache fallback
  reranker_gguf_repo: ggml-org/Qwen3-Reranker-0.6B-Q8_0-GGUF
  reranker_gguf_file: qwen3-reranker-0.6b-q8_0.gguf
```

`embedding_model_path`, `query_expander_model_path`, and `reranker_model_path`
are machine-local paths and may be omitted from synced vault config. `wiki models
ensure` may persist embedding/reranker paths when a vault is available. If paths
are empty, providers first look in the host model cache
(`~/.cache/incurator/models/` unless `INCURATOR_MODELS_DIR` overrides it).

Query expansion is a separate provider concern from embeddings and reranking:

- `query_expansion` enables the Tier-2 expander path. Deterministic Tier-1
  lexical/vector expansion still runs when this is `false` or when the configured
  provider is unavailable.
- `expansion_recovery_only` defaults to `true`. When enabled, the engine must run
  raw lexical/vector retrieval first and call the Tier-2 expander only when
  lexical hit count is below `expansion_min_lex_hits` or raw vector top
  similarity is below `expansion_vector_confidence_floor`.
- `query_expander` is optional. Empty means "use the configured chat LLM client
  when Tier-2 expansion is enabled." `llama-cpp::<model-name>` means a local GGUF
  expander that emits structured expansion lines.
- `query_expander_model_path` is machine-local and must not be required in synced
  vault config. The structured GGUF parser accepts only `lex:`, `vec:`, and
  `hyde:` lines and remains fail-safe to deterministic Tier-1 expansion.
- Query traces must record whether expansion was recovery-gated, whether it ran,
  lexical hit count, vector confidence, thresholds, and whether HyDE was used.

## 2. Indexed Corpus Boundary

**Direct L1 references (v0.84.0).** Lexical and hybrid search can use
explicit Markdown wikilinks and mathematical expressions in the original
question alongside the normal English working query. Match registered
source paths, unambiguous basenames and optional headings. Limit new
candidates to indexed source spans. Verify ordered, case-sensitive notation
inside math delimiters after gathering candidates with the existing FTS.
A text match does not prove mathematical equivalence. Use exact indexed
passages for previews and preserve the full body on hydrated reads. An
index match describes the indexed revision, without attesting to later edits.

Direct hits have priority over native alternatives within the result limit.
Respect family and workspace scope. Vector-only mode keeps its original
semantics. Record the final search result once. Context fetches keep their
single parent trace. Do not persist raw expressions in ranking diagnostics.
No changes to the D2 lexical ranker, embeddings or index format.
Apply heading restrictions before ranking a formula. Use the last two
distinct expressions or numbered tags together, including letter suffixes.
Compare source globs and paths in NFC. For restricted searches, exclude
hits lacking backing spans or using any disallowed source, including on
non-persisting reads. Preserve counts without out-of-scope identifiers.
Persist a single MCP trace in the selected workspace after language fallback.

Search reads authoritative DB records materialized into `search_documents`;
`.curator/Collections/` markdown projection pages are not the canonical search
corpus. Re-emitted projection pages may be indexed only through their
authoritative DB rows.

The indexed corpus includes at minimum:

- `source_spans.section_title` and `source_spans.text_preview`
- `knowledge_units.canonical_name` and `knowledge_units.statement`
- `graph_entities.canonical_name` and `graph_entities.description`
- `graph_relations.relation_type` and `graph_relations.description`
- `community_reports.title`, `community_reports.summary`, and
  `community_reports.full_content`
- `synthesis_nodes.title`, `synthesis_nodes.statement`, and
  `synthesis_nodes.full_content`

## 3. `search_documents`

```sql
CREATE TABLE IF NOT EXISTS search_documents (
    doc_id TEXT PRIMARY KEY,
    record_type TEXT NOT NULL,       -- source_span | knowledge_unit | graph_entity | graph_relation | community_report | synthesis_node
    record_id TEXT NOT NULL,
    source_id INTEGER,
    projection_path TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL DEFAULT '',
    body TEXT NOT NULL,
    language TEXT NOT NULL DEFAULT '',
    content_hash TEXT NOT NULL,
    dependency_hash TEXT NOT NULL,
    provenance_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_search_documents_record ON search_documents(record_type, record_id);
CREATE INDEX IF NOT EXISTS idx_search_documents_source ON search_documents(source_id);
```

Rules:

- `doc_id` is the stable search document id and must survive FTS/chunk rebuilds
  while the underlying `record_type`/`record_id` content is unchanged.
- `record_type` identifies which authoritative table owns the row.
- `record_id` is the authoritative owner id.
- `projection_path` is a display locator only. It must not be treated as source
  truth.
- `content_hash` tracks normalized search body content.
- `dependency_hash` tracks upstream dependencies that should invalidate the row
  even when text stays superficially similar.
- `provenance_json` stores source-span and owner metadata needed for trace
  hydration.

## 4. `search_chunks`

Vector retrieval and reranking operate on chunks, not whole documents only.
Whole-record embeddings may exist as a cache, but they are below the search quality
target if used as the only vector unit.

```sql
CREATE TABLE IF NOT EXISTS search_chunks (
    chunk_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL,
    record_type TEXT NOT NULL,
    record_id TEXT NOT NULL,
    chunk_index INTEGER NOT NULL,
    char_start INTEGER NOT NULL,
    char_end INTEGER NOT NULL,
    text TEXT NOT NULL,
    input_hash TEXT NOT NULL,
    source_span_ids TEXT NOT NULL DEFAULT '[]',
    provenance_json TEXT NOT NULL DEFAULT '{}',
    FOREIGN KEY(doc_id) REFERENCES search_documents(doc_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_search_chunks_doc ON search_chunks(doc_id);
CREATE INDEX IF NOT EXISTS idx_search_chunks_record ON search_chunks(record_type, record_id);
```

Rules:

- Chunk ids must be stable for a given `doc_id`, chunking profile, and text span.
- Chunking must keep stable positions for trace display.
- Chunking must avoid destructive splits of code fences, math blocks, and
  citation spans where practical.
- `source_span_ids` is JSON text and must be hydrated as a list.
- Deleting a search document cascades to chunks and embeddings.

## 5. Lexical FTS5 Tables

The lexical index is internal FTS5. The primary table uses `unicode61`; the
trigram table is a fallback for Korean/CJK and substring/code-identifier search.

During full materialization clear the rows, then issue the FTS5 rebuild command
on the empty content of each table before refilling it in the same transaction.
Deleting rows alone can leave stale inverted terms if a previous posting list
already disagrees with the stored text. Row counts and SQLite quick checks alone
cannot establish full-text integrity. A maintenance audit can issue the FTS5
integrity-check command separately for each table. Neither operation runs on
ordinary lookups.

```sql
CREATE VIRTUAL TABLE IF NOT EXISTS search_documents_fts USING fts5(
    title,
    body,
    record_type UNINDEXED,
    record_id UNINDEXED,
    doc_id UNINDEXED,
    tokenize = "unicode61 remove_diacritics 2 tokenchars '_-.'"
);

CREATE VIRTUAL TABLE IF NOT EXISTS search_documents_fts_tri USING fts5(
    title,
    body,
    record_type UNINDEXED,
    record_id UNINDEXED,
    doc_id UNINDEXED,
    tokenize = "trigram"
);
```

Rules:

- FTS rows are maintained from `search_documents`.
- `wiki reindex` may fully rebuild both FTS tables.
- Implementations may keep an additional rowid map if needed for deterministic
  targeted delete/upsert.
- CJK or substring-heavy queries may prefer `search_documents_fts_tri`.

## 6. `search_embeddings` And `search_index_meta`

Embeddings are per-device DB state. They are generated for `search_chunks`,
stored as normalized little-endian float32 vectors, and invalidated when provider,
model, dimension, chunking format, `input_hash`, or `dependency_hash` changes.

```sql
CREATE TABLE IF NOT EXISTS search_embeddings (
    chunk_id TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    dim INTEGER NOT NULL,
    vector BLOB NOT NULL,
    input_hash TEXT NOT NULL,
    dependency_hash TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'ready',
    error TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL,
    PRIMARY KEY(chunk_id, provider, model),
    FOREIGN KEY(chunk_id) REFERENCES search_chunks(chunk_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_search_embeddings_model ON search_embeddings(provider, model);

CREATE TABLE IF NOT EXISTS search_index_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
```

Rules:

- `vector` must encode `dim` little-endian float32 values.
- Require a finite nonzero float32 norm before storing a normalized vector or
  scoring a query. The normalized length must be within 0.001 of one, including
  near float32 underflow. Reject a bad corpus batch before any of it is written. An
  invalid query takes the existing `vector_failed` path. If stored numeric
  data is unusable, warn and exclude those rows before the per-document
  maximum. Count invalid numeric rows only in requested families. Report
  `vector_partial` in engine results and traces when eligible rows survive.
  If eligible rows exist but none are valid, fail the vector stage. An empty
  family remains a normal empty result. Malformed widths and mixed dimensions
  remain compatibility errors. For Metal corpus indexing apply the same
  normalized-length check before returning from the single CPU retry boundary.
- `provider` and `model` are part of the primary key because different vector
  spaces cannot be compared.
- A vector can serve only when its status is `ready`, its `input_hash` matches
  the current chunk and its `dependency_hash` matches the current document.
  A dependency recorded in chunk provenance must agree with the document.
  The chunk provenance must be a JSON object. If the dependency field is
  absent, use the document's dependency. If present, it must be a string.
  Malformed provenance is ineligible until the chunk is rebuilt. A local
  predicate checks this on each search connection, so lexical indexing and
  vector search both work on SQLite builds without JSON1.
- Search, readiness, coverage, preserved-vector counts and reuse during
  reindex apply the same checks. With no eligible vectors, hybrid search
  degrades to lexical retrieval and records the unavailable vector stage.
- Run inference outside the write transaction. Publish each validated batch
  in one transaction and recheck its chunk identities, input and document
  dependencies when writing. Discard superseded results, count them as
  failures and warn that a refresh is needed. Other current rows in the
  batch remain usable.
- The default llama.cpp Qwen3 0.6B Q8_0 corpus encoder can offload to
  Metal on arm64 macOS when the runtime reports GPU support. Keep query
  embeddings on CPU. Retain the 512-token cap, last-token pooling, model
  identity and float32 normalization. Require one finite 1,024-dimensional
  vector with a finite, nonzero float32 norm per input. Use the same
  one-dimensional norm as `pack_vector` for each row so rounding near
  overflow cannot let a bad batch bypass the CPU retry. If device probing
  or loading fails, load the CPU encoder. On Metal inference or validation
  failure, release the native model and retry the entire uncommitted batch
  once on CPU. Log a device cleanup error and still attempt the CPU retry.
  Keep later batches on CPU. A failed CPU batch follows the
  existing warning and retry-on-next-reindex rules.
- `search_index_meta` stores lightweight engine metadata such as chunking profile
  fingerprints, model fingerprints, and rebuild timestamps when needed.

## 7. `query_traces`

An orchestrated query owns exactly one authoritative `QTR-` row. Its
`retrieval_trace_json` contains the DB-native engine retrieval details; an
internal engine search performed while assembling orchestrated evidence must
not persist a disconnected second `QTR-`. Public hydrated search hits preserve
their `source_span_ids` through evidence assembly.
For long ranked hits, locate a matching query passage when producing
the search snippet (280 characters) and the search-hit evidence (1,200
characters). Keep the existing opening when there is no literal match.
Preserve the full body, rank, identifiers, support flags and provenance.
This projection runs at read time and requires no index rebuild.


`QTR-` traces are durable first-class records so the plugin dashboard and MCP
clients can list and inspect query evidence after the immediate response.

```sql
CREATE TABLE IF NOT EXISTS query_traces (
    trace_id TEXT PRIMARY KEY,
    workspace_id TEXT NOT NULL DEFAULT 'default',
    question_hash TEXT NOT NULL,
    route TEXT NOT NULL,
    route_reason TEXT NOT NULL DEFAULT '',
    evidence_json TEXT NOT NULL DEFAULT '[]',
    source_span_ids TEXT NOT NULL DEFAULT '[]',
    community_report_ids TEXT NOT NULL DEFAULT '[]',
    synthesis_node_ids TEXT NOT NULL DEFAULT '[]',
    memory_path_ids TEXT NOT NULL DEFAULT '[]',
    prompt_trace_ids TEXT NOT NULL DEFAULT '[]',
    insight_candidate_ids TEXT NOT NULL DEFAULT '[]',
    retrieval_trace_json TEXT NOT NULL DEFAULT '{}',
    warnings_json TEXT NOT NULL DEFAULT '[]',
    latency_ms INTEGER,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_query_traces_workspace_created ON query_traces(workspace_id, created_at);
```

`prompt_runs.query_trace_id` remains the join key for prompt-level traces.

## 8. Retrieval Trace JSON Contract

`retrieval_trace_json` must be a JSON object. When DB-native search executes,
it must include enough detail for the dashboard and MCP clients to explain
ranking without re-running the query. Routes that do not execute search may
store `{}`; the authoritative QTR still records their route and evidence.

Required top-level fields:

```json
{
  "mode": "hybrid",
  "intent": "default",
  "is_cjk": false,
  "expansion": {
    "recovery_only": true,
    "recovery_needed": false,
    "used": false,
    "lex_hit_count": 12,
    "min_lex_hits": 5,
    "top_vector_score": 0.62,
    "vector_confidence_floor": 0.35,
    "hyde_used": false
  },
  "lists": {
    "lex_raw": {"weight": 1.0, "count": 12},
    "vec_raw": {"weight": 0.9, "count": 12}
  },
  "fused": [
    {
      "doc_id": "KNU-...",
      "rrf_score": 0.025,
      "contributions": [
        {"list": "lex_raw", "rank": 1, "weight": 1.0, "contribution": 0.024}
      ]
    }
  ],
  "fallback_mode": "",
  "weights": {
    "lex_raw": 1.0,
    "vec_raw": 0.9,
    "lex_exp": 0.6,
    "vec_exp": 0.6,
    "vec_hyde": 0.7
  },
  "fuse_cap": 40,
  "latency_ms": 123
}
```

Rules:

- `lists` keys must identify every candidate list fused by RRF.
- `fused[].contributions` must show each list, rank, weight, and numeric
  contribution used for the document.
- `fallback_mode` is empty for full-quality search and set to a degraded mode
  such as `lex` or `no_rerank` otherwise. A runtime query-embedding failure
  sets it to `lex` in both hybrid and vector-only mode; vector-only mode does
  not fabricate lexical candidates.
- Warnings should use stable machine-readable prefixes such as
  `vector_unavailable`, `vector_failed`, `query_expander_unavailable`, and
  `reranker_failed`.

Provider output boundaries:

- Each query text must produce exactly one non-empty finite numeric embedding.
  An exception, wrong result count, empty vector, non-finite component, or
  query/index dimension mismatch is a `vector_failed` degradation; later
  vector-expansion calls for that query are skipped.
- Each corpus-embedding batch must produce exactly one non-empty finite numeric
  vector per requested chunk, and every accepted row for one provider/model must
  share one dimension. Invalid batches persist no prefix and count every
  requested chunk in that batch as failed.
- Reranker output must contain exactly one finite numeric score per fused
  candidate. Invalid output keeps the complete RRF order and records
  `reranker_failed`.

## 9. Rebuild And Invalidation

`wiki reindex` rebuilds DB-native search state: `search_documents`,
`search_chunks`, FTS5 rows, and missing/stale chunk embeddings. It does not shell
out to an external search binary.

Rules:

- Materialization from authoritative records must update `search_documents`, FTS5
  rows, chunks, and stale embedding state consistently.
- `wiki reindex` without `--embed` rebuilds FTS5/chunk state only.
- `wiki reindex --embed` also regenerates missing/stale chunk embeddings using
  the configured embedding provider.
- If embeddings are unavailable, lexical search remains usable and vector search
  must be traced as degraded.
- If the query expander or reranker is unavailable, answer-producing retrieval
  still returns ranked candidates from the available stages and records explicit
  warnings.

## 10. Compiler-Generation Publish And Full-Span Evidence Hydration (v0.8.0)

Plan B (Evidence Compiler Integrity) binds search-derived state into the
staged compiler generation contract (SCHEMA.md §20.3, SYSTEM_BEHAVIOR §26.3)
and removes the preview-as-evidence defect (Failure Atlas F10).

For ordinary local Markdown, a historical span and its registered source
can spell the same vault path in decomposed and composed Unicode. Resolve
these aliases once per source and spelling. Require one registered owner,
a regular vault file and no symlink or traversal. If both paths exist they
must identify the same file. Prefer the registered spelling when it exists,
including on filesystems that treat the two spellings as aliases. A lone
historical file remains usable under its original spelling. Reject ambiguous
aliases even if their text matches. Verify the exact span before projecting
its resolved location. The immutable span and its dependency identity retain
the original spelling. True moves, reference stubs and PDF page proofs keep
their existing verification rules.

For a spelling difference, parse the local Markdown directly and check
the registered source digest. Never follow a reference stub on this path.
Include short paragraphs and equations in location verification while
retaining preview bytes, dependency keys and ranking titles. Reject an
unproven alias as stale without a link, even when a second citation has
the same owner. A verified text hash permits full text. Only a unique
matching passage under the recorded heading permits that heading. Remove
obsolete TOC data. Keep the file link if the text alone is verified.
Check top-level reference metadata before whitespace normalization and
bind it to the same parsed content. A malformed date or invalid YAML
rejects that alias alone. If any occurrence is code, project it as code
even if the historical role is prose. Never promote historical code to
prose. Preserve the source record and verified text.

Single and batch hydration share the same local Markdown move checks as
evidence recovery. A stale path cannot redirect a reader to another file.
When the original path is absent and the registered destination passes
those checks, duplicate occurrences or a changed section label may still
prevent an exact citation. For navigation only, return the verified
destination as `fallback_file` with all anchors cleared. Require every
matching occurrence to have the stored text hash, span type, preview and
page, identical text and no code or extraction loss. Apply the same source
ownership, revision, scope and indexed body checks as an exact move.
Keep the preview stale. This fallback cannot supply verified text, change
ranking inputs or enter search documents, span history or vector identity.

When the current parser splits an unchanged local document differently,
an unresolved section or code span may match one whole blank-line-delimited
block by its stored text hash and preview. Exclude ambiguous blocks,
changed source revisions, reference stubs, redirected paths and loss records.
Keep the recorded span immutable. Pass verified moved paths through index
provenance, source-section packs and indirect citations. A recovered block
without structural proof gets a file locator only. In the search projection,
classify a former section inside a current fence as code. Never use that
text as literal or inferred math. Never recover an old code span as prose.
Location recovery grants no scope permissions. Apply the code guard before
the SQL result limit even on SQLite builds without JSON functions. A file-only
block cannot satisfy a named heading. A literal moved-note reference needs
the same fresh path check as other local evidence. Display the file name in
a promoted formula label when the heading is unverified. Never infer a
shared section from a file-only definition or equation.

**Korean derivation fallback.** Preserve literal, quoted and negative
constraints. On a plain local question, use the original primary evidence
first. Without a primary equation, the top two entities can nominate a
single unambiguous directly cited display under the same current-section
and scope checks. For a leading verified Markdown paragraph, inspect up to
eight more candidates already scored by the same hybrid search. Accept
only a current verified equation from its own source, never an inline
claim or a secondary page of ordinary hits. Preserve path collision handling,
candidate budget and the provider warning. Punctuation alone must not decide
whether Korean section recovery runs on fallback. Partition the two pages
using rank after reranking and before hydration. A missing projection must
leave its position vacant. Evaluate displays from the original text before
clipping, including multiline displays. Retain previously promoted source
copies once, followed by the unseen prefix through the last primary display.
Reject malformed reserve references before scope checks. Restrict both, count primary-page
omissions only, and skip unreadable claim citations. Do not promote a
fallback display ahead of a standalone formula anywhere on the primary page.

**Read boundaries.** Batch the candidate reads for each ranking phase on
one SQLite connection. Close the reader before native scoring and hydrate
from a fresh read afterwards. Preserve retrieval budgets, tie order and
per-pair scores. Revalidate the active support for compiled reports and
their linked projections before serving indexed text. For global evidence,
use a single snapshot of all supported reports for both L4 freshness and
L3 selection. Apply result limits and source filters after checking the
corpus hash.

**Rank pooling.** One formatted pair occupies one sequence, with the
existing token limit and all input tokens marked for embedding output.
The native rank buffer has classifier width. Copy its first scalar before
resetting the context. Never slice it by hidden embedding width. Fail
the entire rerank on missing or incompatible output. Preserve the engine's
explicit fallback and the original fusion order.

For the default Qwen3 ranker (repository and cache path must both
match), a compatible causal runtime may
retain an identical token prefix across passages of the same request.
Compare actual token IDs after formatting and truncation. Leave a complete
scoring suffix and never reuse context across requests. Retain candidate
count, token budget and one independent score per passage. When prefix
reuse is unsupported, evaluate full pairs. A GPU-enabled Linux x86-64
build may offload the bundled ranker with CPU initialization fallback.
On successful Linux offload, always score full pairs. Prefix splitting
can change logits and reorder close candidates on the same device.

For unconstrained Korean questions, a dense result may nominate a small
set of existing, individually embedded Markdown displays from one verified
section through a high-ranking paragraph. Reserve one result for the
leader and admit only complete groups within both caps. The private
two-page Korean fallback keeps its own primary formula priority and
section recovery. Skip extra dense promotion there and for queries with
an explicit positive score floor. Give extra
section members no first-place bonus. A missing or failed ranker
returns the original support-adjusted RRF results. Keep raw vector
diagnostics. Respect family restrictions, current index membership, source
identity and the original result limit. In a path-restricted workspace,
skip genuine moves before filling the paragraph shortlist. Ordinary span
policy still requires matching normalized paths. Do not query FTS for these results.
Skip explicit references, notation, phrases and exclusions. Do not use
a second query encoder call to recover a display. Keep the lightweight
lexical Search path unchanged.

### 10.1 Generation-Aware Materialization

- Search materialization derived from Plan-B-owned compiled records (knowledge
  units and their projections) is gated at MATERIALIZATION time, not query
  time: it is (re)built ONLY from authoritative-generation units, AFTER the
  generation publishes. A staged generation's units are never materialized, so
  the retrieval/query read path needs no generation filter and is unchanged.
- A discarded generation leaves prior search state untouched (no staged search
  doc was ever written); rollback after a failed publish re-emits search-derived
  state from the prior authoritative generation, never from staged leftovers.
  Because projections and search rows are disposable, a materialization failure
  re-emits from the authoritative DB rather than leaving partial state.
- Retired (`retired_at` set), non-`verified`, and non-authoritative-generation
  claims are excluded from materialization. The compiler audit asserts zero
  retired/staged records in the served index (SCHEMA §20.5 #4).
- Unchanged rebuild produces byte-identical search rows for unchanged records
  (the existing `(record_type, record_id)` upsert idempotency is preserved
  and now asserted per generation).

### 10.2 Full-Span Evidence Hydration (F10)

- `source_spans.text_preview` remains a 200-character display preview in the
  DB; it is NEVER presented as the sufficient source evidence for a span
  longer than the preview.
- **The SEARCH INDEX obeys the same rule (v0.79.0).** `search_documents.body`
  for a `source_span` is the hydrated full text, not the preview. It was the
  preview until v0.79.0, which meant the searchable body of a span was its first
  200 characters: measured on a real vault, 4,865 of 11,774 spans (41.3%) sat
  exactly at the cap, with a true median of 418 and a p90 of 1,426.

  That broke this section's own guarantee in two ways. A term appearing only past
  character 200 could not retrieve its span at all — measured 1 of 6 findable
  before, 65 of 65 after. And the primary hybrid-search path reads this body
  straight back out (`engine.py::_hydrate` does not hydrate; it reads
  `search_documents.body`), so a sentence cut mid-word reached the model. Only the
  evidence route described below ever recovered the full text.

  A span whose source cannot be re-parsed falls back to its preview and the count
  is REPORTED (`MaterializeResult.preview_fallbacks`). A silent fallback rate
  would be indistinguishable from a successful reindex while search stayed
  truncated — and on the vault this was measured against, 7 of 49 documents were
  unreadable through macOS TCC, so the count is what surfaced the permission
  problem at all.
- Evidence surfaces (evidence packs, source-section route items,
  entity-derived span items) hydrate the exact span text from the registered
  source file at evidence-build time. Hydration re-parses the registered
  source with the SAME deterministic parser + span splitter that produced the
  stored spans, then selects the re-derived span whose `content_hash` matches
  the stored span's hash. Because `content_hash` is the SHA-256 of the exact
  span text, the match IS the verification — the returned text is guaranteed to
  hash to the stored value. (`start_char`/`end_char` remain stored as
  best-effort locators; the content hash, not the offsets, is the retrieval and
  verification key, so the contract is robust to parser-normalization and
  source-format differences such as PDF text extraction.)
- An unreadable/missing source or a content-hash drift (no re-derived span
  matches) marks the evidence item explicitly `stale` (`evidence_status` field
  on the evidence item) — the preview is retained only as a clearly-flagged
  degraded fallback and is never silently presented as the full evidence.
- Hydrated long spans may be served in explicitly chunked, expandable form;
  each chunk carries its parent `SPAN-` id so citation provenance is
  unchanged.
- Central-formula spans (`span_type='equation'`) hydrate with exact source
  text and delimiters; destructive truncation of formula-bearing statements
  in graph input and search materialization is removed (SYSTEM_BEHAVIOR
  §26.2).

## 11. Graph-Quality Materialization (Plan C, v0.9.0)

Plan C (Graph Quality, SCHEMA.md §21, SYSTEM_BEHAVIOR §27) compiles entity
resolution, support-aware relations, and a deterministic community hierarchy.
Search-derived state over those records inherits the same generation-gated,
authoritative-only materialization contract as §10 — the retrieval/query read
path stays unchanged because only authoritative records are ever materialized.

### 11.1 Canonical-Entity And Active-Relation Materialization

- Graph-derived search materialization (entity-derived span items, relation
  evidence, community-report documents) is (re)built ONLY from the authoritative
  graph generation, AFTER it publishes (SYSTEM_BEHAVIOR §27.8). A staged graph/
  report generation is never materialized.
- **Redirected entities are resolved before materialization.** A search document
  or evidence item that would reference a `redirected` `graph_entities` row
  (SCHEMA §21.4) is materialized against its canonical survivor
  (`redirect_to_entity_id`) instead. No served search row references a redirected
  entity directly; the graph audit (SYSTEM_BEHAVIOR §27.6) asserts this.
- Graph name lookup follows accepted redirect chains within one snapshot.
  Return the survivor's own description and span IDs, deduplicating survivors
  before the limit. Missing targets and cycles provide no evidence. Explicit
  inspection by entity ID still supports lineage and reversal.
- **Only `active` relations materialize into authoritative graph search.**
  `provisional`, `quarantined`, and `retired` relations (SCHEMA §21.6) are
  excluded, exactly as non-`verified` / retired claims are excluded in §10.1.
  Active `extracted` relation evidence hydrates eligible cited span text via the
  §10.2 full-span hydration contract (no preview-as-evidence). Active `authored`
  relations may be indexed as labeled topology for discovery, but they have no
  synthetic `graph_relation_supports` and are never emitted as factual evidence
  or citations.
- Canonical extracted entity types retain their existing materialization
  behavior. Authored endpoint types (`vault_note`, `vault_asset`, and `tag`)
  materialize only while they are an endpoint of an `active` relation, so link
  removal cannot leave an orphan authored entity search document.
- An accepted-merge reversal or a source edit/delete that changes the
  authoritative graph generation re-emits the affected graph-derived search state
  from the post-reconciliation authoritative DB; it never leaves materialized
  rows pointing at a reversed merge or a retired relation. Explicit source
  removal performs this re-emission after the deletion transaction commits.

### 11.2 Community-Report Documents And Retirement

- Community-report search documents materialize ONLY from non-retired
  (`retired_at IS NULL`, SCHEMA §21.7) reports whose findings cite eligible active
  claim support. A community whose identity changed (new
  `member_hash`/`support_hash`/`config_hash`) retires its prior report; the stale
  report's search document is removed in the same publish, so `global`-route
  retrieval (SYSTEM_BEHAVIOR §17) never serves a retired community.
- Unchanged rebuild produces byte-identical graph/report search rows for unchanged
  records (the §10.1 `(record_type, record_id)` upsert idempotency extends to
  entity/relation/community documents); no count amplification.
- The degraded filtered-connected-components hierarchy fallback (SYSTEM_BEHAVIOR
  §27.4) materializes its reports under its own `config_hash` identity — the
  fallback is recorded, never a silent mode change in the served index.

---

## 12. Plan-A Retrieval Result Boundary (v0.10.0)

### 12.1 Internal Retrieval Result

The internal retrieval result produced by `build_evidence` (SYSTEM_BEHAVIOR §28–
§30) is a transport-neutral `EvidencePack`.  Its Plan-A contract fields are:

| Field | Source | Plan-F handoff |
|-------|--------|---------------|
| `retrieval_execution_id` | generated in `build_evidence` | MUST be forwarded unchanged |
| `items` | route-selected, policy-filtered `EvidenceItem` list | MUST NOT be replaced |
| `source_span_ids` | union of all selected item `source_span_ids` | MUST be forwarded |
| `omitted_counts` | per-route omission counts | MUST be surfaced in public pack |
| `warnings` | degradation / policy / locator warnings | MUST be forwarded |
| `retrieval_trace` | serializable dict for `retrieval_trace_json` | MUST be stored in QTR |

Plan F MUST NOT initiate a second `build_evidence` call to enrich the pack.
Progressive expansion handles and client budgeting added by Plan F are stored
alongside (not replacing) the Plan-A fields.

### 12.2 EvidenceItem Locator Contract

Every `EvidenceItem` backed by at least one `source_span_id` MUST carry a
`StructuredLocator` (SYSTEM_BEHAVIOR §29.2) with a resolved `locator_status`.
Items without a backing span (standalone community reports, synthesis nodes with
`source_span_ids=[]`) carry `locator=None`.

For PDF citations use a 1-based physical page verified by matching the
passage to the parsed page. During materialization check even short PDF
passages. Keep the page and its source and span revision in disposable
search provenance so indirect citations can resolve without opening a PDF.
The historical section start in a registered span is insufficient proof.
Omit the heading and TOC anchor if the page differs or the passage cannot
be assigned uniquely to the registered section on that page. Preserve
the verified physical page in both direct and indirect citations. For a
PDF, `file_only` suppresses heading-based lookup and section expansion
independently of the page. Bind that decision and the section metadata
to the page proof. Without a verified page, link to the file only.
Directly hydrated evidence uses its fresh verification. Rebuilding a
locator alone leaves the stored span, ranking title, search text, chunk
identity and embedding dependencies unchanged.
When serving a shorter indexed excerpt contained in a verified PDF span,
keep the span's fresh locator, including a file-only fallback. If a PDF
has moved, a fallback can use only its current canonical vault path.
Omit navigation when the current path is unsafe or absent.

Plan F navigation (vault link, PDF jump, external URI) reads `item.locator` and
MUST NOT fabricate its own locator from item metadata.  Rendering a non-`exact`
or non-`fallback_file` locator as a clickable link is a Plan F release-blocking
violation (see SYSTEM_BEHAVIOR §29.3).

### 12.3 RTR-* Persistence

`build_evidence` stores the RTR-* ID and retrieval metadata into the caller-
provided `EvidencePack`.  The orchestrator then serializes
`pack.retrieval_trace` to `query_traces.retrieval_trace_json` via
`db.insert_query_trace`.  No separate persistence call is needed.

Pre-Plan-A `query_traces` rows retain their pre-existing `retrieval_trace_json`
shape.  A reader MUST check `"contract_version"` before accessing Plan-A fields.

### Linked report eligibility across reads

Apply the same evidence check during materialization, global selection,
synthesis generation and post-ranking reads. A support hash or any relation
link requires eligible assertions. Malformed ID arrays never count as
standalone reports. Raw audit reads bypass this serving filter.

### Derived terms and section proof

If a Korean local query has a derived English query and neither the primary
ranked evidence nor the native supplement supplied a display, inspect at most
18 additional lexical source candidates. Require the leading source, two
distinct body terms, one independent heading term, a unique best section
and the normal group, policy and location checks. No additional model call
or ranking change. A verified complete native group may occupy position
eleven when it contains an exact display cited and quoted by the first
result. Keep that result's own support label. Reject malformed Unicode or
excessive nesting before batching remote report IDs.

Protect unpromoted ranked displays before borrowing that extra position.
Inspect the full original hit even when the user-visible excerpt was clipped.
Count only original-language additions in `original_language_items`. A
translated section uses `translated_section_items` in the retrieval trace.

### Request-local model preparation and parallel vector reads

The single-use plugin fetch command may prepare the bundled Apple Silicon
CPU query encoder and Metal reranker while the external CLI classifies
the question. Serialize native constructors, check both weight files and
effective settings again before use, and join before emitting command JSON.
No pre-admission source read, inference, Ollama unload, or shared handle.
Vetoes and setup failures cannot reuse a partial pair. The normal factories
remain authoritative on failure or configuration drift. If a worker cannot
start, classify normally and use synchronous setup only after admission.

After admission, a large local index can read eligible vectors during
CPU query encoding. Complete the snapshot before waiting. If the same
connection observes a different SQLite data version, read again before
scoring. Retain model identity, dependency checks, vector arithmetic,
candidate order and the post-scoring hydration boundary.

While SQLite visits each eligible row, append its little-endian bytes to
one request-local buffer and retain only metadata for that row. Validate
the accepted snapshot before using that buffer as a NumPy matrix. Keep the
original matrix shape, one float32 matrix-vector multiplication and the
first matching chunk and document on ties. Never reuse a projection across
queries or change the ranking depth for memory savings.

Eligibility checks include the configured GGUF repository as well as the
filename and model identity. A custom encoder repository disables parallel
vector reads. Either custom repository disables pre-classification setup.
If a speculative SQLite read fails with an operational error or the
snapshot changes, the original synchronous lookup runs once after successful
encoding. Its errors propagate. An empty successful read remains final.

### Bounded read-ahead on admitted Knowledge queries

The one-shot plugin command can request one OS cache warm-up after a
positive classification, successful validation of the prepared model pair
and admission to the parallel CPU vector read. Only the first such scan
can consume the request, including when it fails. The worker skips the
hint if encoding has finished. No extra reads on expansion or retry.

For regular state databases from 64 through 512 MiB on the root volume
with an absolute canonical path, the worker may ask a separate system
process to read at most the observed file size to the null device. A
one-second timeout bounds the wait for the child. Keeping its descriptor
out of the SQLite process protects process-owned locks. No data from this
read is parsed or returned. Only SQLite supplies rows. Keep the same
SQL predicates, snapshot checks, retry semantics and exact ranking on
success, launch error, timeout and nonzero exit.

An unavailable classifier leaves the Knowledge verdict unknown. Its
scraped terms can still trigger normal retrieval with the prepared pair.
Neither a true nor a false guess authorizes additional file read-ahead.

A serial initial probe consumes the same permission even if a later
probe would qualify. If encoding finishes before the optional read-ahead
worker can start SQL, leave the lookup to the caller. A valid vector
requires one authoritative read. A failed encoding requires none.

### Obsidian retrieval modes

`wiki plugin context fetch --knowledge-mode` accepts exactly `search`,
`research` or `discovery`. Omission preserves automatic retrieval. Off is
handled by the caller. Unknown values are errors before model startup.
The requested profile is distinct from the route. Record it in the
ContextService trace and snapshot scope when supplied. The same DB, policy,
budget, expansion handles and verification path serve all profiles.

* Search dispatches before provider creation, classifier or model warm-up.
  Require permission for local retrieval. Search indexed L1 source spans
  with lexical matching, literal references and native section recovery.
  Skip entity seeding, vectors, neural reranking and query generation even
  on a miss.
  Native section nominations use an inner join on ranked document IDs.
  Keep the outer join for section verification so missing evidence
  still prevents false uniqueness. Derivation remains unset.
* Research keeps intent-based hybrid and graph routing. Discovery requests
  exploration only with enabled, permitted graph traversal and available
  relations. Report an unavailable exploration route, and only fall back
  to local retrieval when allowed.
* Both deep modes prioritize query-ranked L1 text before budgeting. Reuse
  original ranked passages on local retrieval and supplement lexically if
  necessary. Graph routes retrieve scoped primary passages explicitly.
  Carry genuine span IDs through locator resolution. A summary citing a
  span cannot serve as its text. Missing primary evidence stays visible.
* Search can add a bare Latin identifier alongside a term with an attached
  Korean particle in the same FTS query. Keep the literal question, skip
  constrained queries, and preserve both unicode61 and trigram lookup.
* On method questions, defer unambiguous standalone bibliography entries
  when reserving deep primary slots. Use the passage text, since a heading
  may label both bibliography and method text. Keep the original scores,
  reference lookups, literal requests and bibliography-only order.
* When a deep graph route needs original text for a method question, resolve
  an explicit paper name in the user's words against registered PDF names.
  A unique permitted match can supply passages directly from its bounded
  set of indexed paragraphs. Require distinct topic words in the prose
  after removing title terms and generic instructions. A heading may affect
  rank but cannot supply the second prose term. A conflicting edition,
  exclusion, or comparison against another named method keeps ordinary
  retrieval even when the other paper is absent. Give a matching inline
  heading priority when its paragraph explains the topic. Prefer a same-page
  explanation or symbol definition over a broken column fragment, while
  keeping the independent topic. Keep each span's own current text and
  locator, and exclude code, picture labels, captions and reference entries
  from this shortcut. Retain the graph results and usual budget. Use the
  ordinary search when the paper or the evidence is uncertain, the question
  compares papers or specifies search constraints, or the scan exceeds
  its bounds.
  Exclude generic requests for an exception from subject-term counts.
  A body paragraph that explains an acronym from the original question
  with a matching technical phrase and multiple topic terms can outrank
  an inline heading suggested only by translation. Keep an explicitly
  named heading's priority. Never use this ranking to resolve a title tie.
  A complete title of at least four consecutive words in the original question can
  resolve an overlap consisting solely of fragments inside that title.
  Keep ordinary retrieval for competing names, aliases, editions or
  independent matches elsewhere. For such a title or an explicit main-text
  and appendix request, when two verified pages repeat one cited
  limitation, put its earlier passage first so source diversity
  cannot hide the main claim. Apply ordinary qualification checks before
  labeling the second passage.
  A long title alone never displaces a requested experiment. Require
  a request for limitations, conditions or the appendix before promoting
  a repeated claim. Conflicting thresholds block that promotion.
  When an appendix definition and its threshold exception lead the results,
  retain both. A third same-page paragraph that adds no subject terms,
  heading or condition can give way to a different page's rule. Require
  one unambiguous multiword heading from the query, independent topic
  support around the same unitless decimal and matching technical terms
  in the exception. Exclude section references, conflicting numbers and
  unrelated evaluations. Use only the already verified named candidates.
  In both statements the threshold predicate must govern the actual
  decimal in its own sentence. Require a common technical subject near
  those predicates. A model version or a performance measure such as
  validation accuracy cannot establish this relationship.
* In deep method lookup, look for a qualifying statement on a different
  physical page of the same paper as an original. A condition must share
  technical wording with the visible passage, corroborated by a matching
  threshold or distinctive phrase. Do not infer a contradiction or combine
  the passages into one quote. Keep all primary positions and add at most
  one separate verbatim passage with its own ID and locator under the same
  budget. Defer ambiguous matches. Validate both excerpts against their
  current source, page revision, workspace and code guards. For long pages,
  score a condition in its local sentences, never the whole page. A short
  paragraph can preserve an adjacent premise. Use the question's topic
  words to distinguish limitations of different operations. A matching
  threshold remains eligible when the question omits the exception's
  vocabulary. Exclude numbered literature and section references as
  thresholds. Suppress citation-labeled bibliography entries (including
  author-year labels), noisy column fragments and repeat extractions. Bound the
  probe to one paper, at most 10,000 paragraphs of up to 8,192 characters
  each, and skip the probe when the scan exceeds the row bound.
  A limitation may repeat a cited negative claim using different technical
  wording. Require the same negative predicate and in-text citation in
  both statements, a shared topic from the question and additional query
  support in each. Require exactly one standalone bracketed source per
  sentence for this shortcut. A group or range alongside another source
  leaves the attribution ambiguous. A citation alone cannot establish the link. Preserve
  an already ranked longer excerpt containing the condition when the
  entire excerpt matches the verified paragraph. A preview that misses
  the condition or contains unverified additions cannot replace it.
  If the longer excerpt exceeds the remaining token budget, admit the
  verified condition with its premise when the rule is already selected,
  both originals are current and an item slot remains. Charge only the
  admitted text. If neither fits, keep the longer quotation available for
  expansion. The compact alternative stays internal to this retrieval.
  If other ranked text already describes a limitation, still check for a
  rule split across adjacent pages. Require the visible rule to end its
  source paragraph inside a parenthesis and the next paragraph to start
  by completing it before stating a matching exception. Retain both page
  citations and all topic and phrase checks.
* A ranked failure or evaluation can omit the earlier method it tests.
  In the same bounded scan, a deep method lookup may reserve one earlier
  assertion from the leading verified PDF after the originals and any
  qualifying statement. Require a local method or requirement predicate,
  query terms in the surrounding prose and independent technical overlap
  with the visible source. For a minimum, match the requested count and
  unit together. A shared number alone gives no support. Never use
  a caption, bibliography, stale preview, disallowed source or ambiguous
  tie. Retain a contiguous excerpt around the claim even when the page
  preview stops before it. Verify the text and physical page under the
  same source revision. Apply the usual budget and give the claim its
  own locator without asserting an additional condition or causal link.
  Compare the complete counted phrase, including any modifiers. Decline
  fragments of fractions, grouped digits or compound number words and
  exclude captions embedded after introductory prose. Page ranges such
  as `pp. 5–6` constrain the entire lookup. Distinct equal-scoring
  windows cannot win on position. If a verified earlier paragraph is
  already a clipped original, admit its expanded text of at most 1,200
  characters only with tokens left after normal selection. Retain the
  exact preview and all selected items otherwise. A condition in that
  same method paragraph can share its single locator and keep its
  compact condition as the fallback. Alternative text is transient.
* For Discovery exploration only, keep the strongest preferred original first.
  Reserve a second slot for a relevant report or synthesis and admit up to
  one of each ahead of repetitive paths. Eligibility requires a shared
  primary span ID or subject term. Keep the original order within each
  layer, preserve support labels and retain the remaining expansion handles.
* An image-only placeholder and its rendered loss description carry no
  primary text. Retain a readable explanation and the remedies from
  SYSTEM_BEHAVIOR §26.2b. Exclude both forms when deciding whether to
  supplement a deep lookup, reserving originals and checking the final
  budgeted window for a missing primary passage.
  Keep readable surrounding text when the placeholder is inline.

For Research and Discovery, a lower-case word fragment interrupted by a
new capitalized line in a ranked PDF passage can indicate interleaved
columns. Check only the same registered source, page and section. Require
a substantial contiguous phrase, an extended word and a sentence ending
in a unique current paragraph. Reject missing or stale proof, restricted
content, code and ambiguity. Forward at most one separate verbatim span
under normal admission limits. Never join text or infer reading order.

### Page coverage for inferred PDF layouts

Use layout inference only for a PDF without a usable explicit outline.
Split at the detected line and physical page boundaries. Retain each
nonempty prefix and continuation, preserve the heading and body spelling,
skip empty slices and disregard four-digit years as numbered headings.
The existing fallback handles fewer than two credible headings.
Read hydration can reproduce earlier inferred sections from the same
parsed document, by exact content hash only. Never write legacy sections
as new evidence. Use a new segmentation revision for local PDF span maps.
No automatic source rewrite, index rebuild or schema migration occurs.

Before inferring headings on each PDF page, reuse the span tokenizer's
ordered fence and display ranges. A heading candidate inside either
range cannot split the protected block. Preserve legacy boundaries for
historical hash lookup only.

When comparing counted units, keep modifiers and their nouns together
across PDF line breaks. Recognize embedded Roman numeral table and
figure labels before splitting the candidate into sentences. Apply
normalization only during comparison. Preserve the original citation.

For an unambiguously named paper with insufficient short prose, verify
long page text under the same source, scope, revision and loss checks.
Return only contiguous original windows within the existing preview cap.
Limit supporting method and limitation retrieval to locally supported
statements. Require corroboration beyond title repetition, retain units
on counted requirements, and reject ambiguous matches. Independent
passages imply no new verified connection. Keep the normal fallback.

A diversified local ranking can introduce several other sources ahead
of the named PDF. Keep newly verified named passages that have no other
entry after the primary and qualifying passages. The same total limits
and same-ID status checks still apply.
Exclude captions with subfigure and dash labels before splitting OCR
pages into windows. Ordinary sentence references remain eligible.
Do not add extra diversified hits when the primary already has a
verified condition link. In matching an earlier method, preserve an
explicit lower bound on a counted Korean noun if English derivation
changed the noun. Do not make the translated nouns interchangeable.
