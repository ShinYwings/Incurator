# Incurator Plugin Schema & API Contract (v0.88.0)

For Knowledge Markdown citations, check an exact heading against Obsidian metadata for the same file. Fall back to the file when the heading cannot be verified. Keep block and PDF targets. Never mutate the backend trace. Use the exact path and heading spelling verified by Obsidian, including the NFC path when the raw spelling failed.

**Knowledge projection.** Preserve valid persona, applied filters and declared distinctions from context fetch. Missing or malformed filters do not imply an unrestricted lens. Preserve a complete bounded original equation appended to its cited L1 passage, including supplementary Unicode characters. An ellipsis line inside that equation belongs to the source text. Retain the ordinary detail cap elsewhere, the twelve-item limit and the serialized request budget.

**Natural questions (v0.85.0).** Automatic local Wiki evidence may
include cited source equations for a natural-language question. Keep
source identifiers and candidate qualifications when assembling context.
The Knowledge selector continues to govern automatic retrieval.

Audience: Obsidian plugin developers, frontend contributors, and coding agents.

> **v0.40.0 note (Commit-Boundary Persistence):** existing synced session and
> Zotero-profile files are parsed and merged inside Obsidian's atomic
> `DataAdapter.process()` callback. This API requires Obsidian 1.1.0+, so the
> plugin manifest raises `minAppVersion` to `1.1.0`; `versions.json` keeps
> v0.39.2 as the compatible fallback for Obsidian 1.0.x. Persisted JSON shapes
> are unchanged.

> **v0.39.0 note (Authored-Note Topology):** no plugin settings or wire shape
> change. Existing graph/explore surfaces consume only backend-authoritative
> `active` relations. Human-authored links may shape topology but never appear as
> fabricated factual support or citations; diagnostic rows retain their explicit
> lifecycle/edge-class labels. See SYSTEM_BEHAVIOR §27.3.1.
>
> **v0.9.0 note (Plan C — Graph Quality):** the v0.9.0 release changes no plugin
> contract. The graph audit is a CLI surface (`wiki lint` Graph Quality section),
> and the plugin observes Plan C only through better backend evidence (canonical
> entities, active claim-grounded relations, and claim-grounded community reports
> on already-returned records). See SYSTEM_BEHAVIOR §27.6. The title version is
> bumped together with the other spec domains; the binding product version bump
> lands at the Plan C release step.
>
> **v0.8.0 note (Plan B — Evidence Compiler Integrity):** the v0.8.0 release
> changes no plugin contract. The compiler audit is a CLI surface
> (`wiki lint`), and the plugin observes Plan B only through better backend
> evidence (full-span hydration and claim support/formula labels on returned
> records). See SYSTEM_BEHAVIOR §26.5. The title version is bumped at the
> release step together with the other spec domains.

This document represents the most concrete layer (`spec`) of the documentation hierarchy (`philosophy` -> `guides` -> `spec`). It is the absolute schema source of truth for the plugin. Backend contracts live in `docs/specs/curator_schema/SCHEMA.md` and `docs/specs/system_behavior/SYSTEM_BEHAVIOR.md`. When there is a conflict, the system behavior spec takes precedence.

Implementation plans under `.agents/plans/` are transient and strictly subordinate to this spec.

Sections 1-11 below define the plugin contract, supporting DB-native search evidence, and dashboard click-to-use trace/insight commands. Historical plugin schema definitions are tracked via git history.

The current fields and command contracts below are the only supported plugin
contract.

## 1. Plugin Authority Boundary

The Obsidian plugin owns:

- `PluginSettings` — persisted to `.obsidian/plugins/incurator/data.json`
- `SessionData` — stored separately in `sessions.json`; may be synced through
  Syncthing when session merge-on-save is enabled by the implementation
- `ZoteroProfilesFile` — Zotero import profiles + recent-item LRU, stored in
  `.curator/zotero_profiles.json` (v0.30.0; vault-resident so Syncthing carries
  it across devices, like `sessions.json`)
- Transient PDF.js extraction for open documents (never written to `.curator/`)
- Chat UI rendering and streaming
- Human approval prompts for import, reference registration, rebind, and promotion
- Rendering of progress/status/trace returned by backend calls or backend-owned
  shared status snapshots
- Best-effort Syncthing device registry refresh on startup, writing
  `.cache/config/devices.json` without requiring a manual backend command

The plugin must not:

- Write directly to repo-cache `state.sqlite` or `.curator/Collections/`
- Call backend MCP tools that mutate durable state without explicit user action
- Maintain its own hard-coded cloud model list; bundle the backend
  `backend/src/curator/data/models.json` catalogue at plugin build time

The plugin may write `.cache/config/devices.json` as the single exception to the
`.curator/` write boundary. That file is sync metadata, not DAG state. The
plugin may also read repo-cache `runtime/*.json` dashboard snapshots, but backend
code is the only writer for those files. Dashboard backend health, source/job
counts, index readiness, and backend version display must come from those
snapshots or from explicit backend commands, not from Incurator MCP tool
polling.

Dashboard controls that change backend state must execute backend commands or
backend-owned APIs. The plugin must not implement those controls by directly
editing `.curator/settings.yml`, repo-cache `state.sqlite`, generated Collections,
or runtime snapshots.

Zotero plugin flows must use backend commands for Zotero database access. The
plugin must not route local Zotero search, metadata, annotation, or PDF path
resolution through Incurator MCP tools. The backend command layer owns Zotero
SQLite access, setup diagnostics, and filesystem resolution; the plugin receives
JSON results.
The command namespace for this local plugin API is hidden from the normal human
CLI surface:

```text
wiki plugin zotero search
wiki plugin zotero metadata
wiki plugin zotero annotations
wiki plugin zotero resolve-pdf
wiki plugin zotero status
wiki plugin zotero init
wiki plugin source status
wiki plugin source import
wiki plugin source register
wiki plugin source rebind
wiki plugin pdf context
wiki plugin pdf search
wiki plugin context fetch
wiki plugin context expand
wiki plugin context verify
wiki plugin context feedback
wiki plugin version
wiki plugin query
wiki plugin promote
wiki plugin db export
wiki plugin db import
```

The backend implementation of this namespace is the backend-local
`curator.plugin_api` function API. That module may be implemented as a package
internally, but its import path, exported function names used by CLI/MCP
wrappers, and JSON envelopes are part of the plugin contract. The plugin does
not call these functions in-process; it observes them through hidden backend
commands such as `wiki plugin source status`, `wiki plugin pdf context`, and
`wiki plugin query`.

PDF context requests should pass the richest available identity to backend:
local file path, source id, vault relpath, file hash, or Zotero attachment key.
The backend resolves Reference Mode stubs and Zotero attachments before reading
page text.
Source import requests may also pass a Zotero attachment key. In that case the
backend resolves the key to a local PDF path, imports/registers the source using
Reference Mode, and records a stable logical source id such as
`zotero:<attachmentKey>` instead of requiring the plugin to resolve the path
first.

### 1.1 PDF asset routing — `source register --asset-dir` (v0.5.6)

`wiki plugin source register` accepts an optional `--asset-dir <vault-relative
folder>`. Embedded PDF images extracted during instant L1 generation are written
under that folder instead of the default `05_Assets/<slug>/`. Contract:

- The value is a **vault-relative** folder (e.g. `05_Assets/Zotero Assets/kim2024`).
  The backend rejects unsafe values — absolute paths, `..` traversal, or paths
  that escape the vault root — by falling back to the default `05_Assets/<slug>/`
  location. Routing must never fail an ingest.
- The generated L1 page's `embedded_images` frontmatter and `![[...]]` figure
  embeds always reference the folder the images were **actually** written to,
  so embeds resolve in both the routed and the fallback case.
- Omitted or empty `--asset-dir` uses the default behavior:
  `05_Assets/<slug>/` where `<slug>` is derived from the source filename.
- The asset dir is **not persisted** in the backend DB. Each `register` call
  resolves its own routing; re-registering without `--asset-dir` writes to the
  default location. `source import` does not write images and takes no asset
  argument — image extraction happens only at instant-L1 time inside `register`.
- The plugin resolves the folder it passes: for Zotero-backed PDFs it reuses the
  matching Zotero import profile's asset spec (`resolveProfileAssetSpec` —
  asset folder + rendered per-item subfolder); for non-Zotero PDFs it appends a
  sanitized PDF filename stem to the `incuratorPdfAssetFolder` base folder when
  set, otherwise omits the flag. The per-source subfolder prevents generic
  extracted image filenames from colliding across differently named PDFs.
- `source register` returns `warnings: string[]` on success. Non-fatal
  maintenance failures, such as a skipped DB-native search-index refresh after
  L1 generation, must be surfaced there instead of being silently swallowed.
  Unexpected programming errors must still propagate to the CLI wrapper, which
  returns the normal `{ok:false,error}` envelope.

### 1.2 AssetSource model & status key (Plan G target, vNEXT)

The plugin currently resolves a source asset's path/identity ad hoc across many
call sites (`getPdfRefSourcePath`, `resolvePdfRefSourcePath`,
`resolveExternalPdfPath`, `resolveZoteroAttachmentPath`, `toAbsolutePath`,
`buildSyncedExternalPdfState`) and keys backend source-status inconsistently
(sometimes by `sourcePath`, sometimes by `zotero:<key>`). `AssetSource` (not
`PdfSource`) is the generic model — it covers PDFs, markdown notes, and external
image attachments (the asset-routing scope folded into Plan G). Plan G introduces
ONE model and ONE resolver.

```typescript
interface AssetSource {
  absPath?: string;      // resolved real file on disk
  relpath?: string;      // in-vault path/stub (Reference Mode)
  zoteroKey?: string;
  fileHash?: string;
  displayName: string;
  resolutionStatus: "resolved" | "path_unresolved" | "untracked";
}

// Single resolver. Prefers backend resolution (IncuratorClient) when available;
// keeps a thin local Zotero fallback ONLY when the backend command is offline.
function resolveAssetSource(input, deps): Promise<AssetSource>;

// Single canonical cache key for the backend source-status map. Used by BOTH
// the writer (post-ingest) and the badge reader, eliminating the
// path-vs-zotero:key mismatch (audit item 3).
function assetStatusKey(s: AssetSource): string;
```

Contract:
- `assetStatusKey` is derived deterministically from a `AssetSource` and is the only
  key used to read and write `incuratorStatusByPath`; the writer and reader MUST
  use the same key for the same logical source so the "Added"/"Queued" badge
  never desyncs (item 3).
- Zotero detection MUST NOT rely on `leaf.view.getState()` `as any` casts
  (item 4); the `AssetSource.zoteroKey` field is the discriminator.
- Registered source badge states: `isAddedState` recognizes `queued`, `running`,
  and `l1_ready..l4_ready` as already registered. `l1_ready..l4_ready` collapse
  to the **Added** label; `queued`/`running` keep their own labels
  (`Queued`/`Building...`) while remaining inert so they cannot re-trigger Add
  Source before the background build completes.
- `absPath` is runtime-only and authoritative only for the current open/read
  operation. It is never persisted. Zotero views persist
  `zoteroAttachmentKey`; generic external views persist `externalRef`.
- **Zotero runtime cache invalidation (required).** Backend-resolved
  `attachment_key → absPath` values may be cached only in memory to avoid
  repeated lookup on the hot path. That cache MUST be invalidated
  whenever the resolution inputs can change, so it never serves a stale/broken
  absolute path:
  - it is keyed by, and tied to, the workspace **configuration epoch** (the
    Zotero data-directory / linked-attachment-root settings + active workspace);
    a change to any of those clears the cache;
  - it is fully cleared on plugin reload / `onunload`→`onload` (the cache is
    in-memory only, never persisted to `data.json`);
  - a cached `absPath` whose file no longer exists at resolve time is treated as
    a miss and re-resolved (never returned as-is);
  - **device-portable**: absolute paths differ per machine/OS. The cache is
    memory-only and per-process. Persisted `externalPdfDocs`, Obsidian view
    state, plugin `data.json`, and `.curator/sessions.json` contain no absolute
    locator. Zotero restores by attachment key through the backend; generic
    external sources restore by `externalRef`. Persisted session context
    refs MUST NOT rely on `ContextRef.filePath` or
    `backendStatus.sourcePath/currentPath/candidatePath` as durable identity when
    those fields are absolute paths from another device; keep portable identity
    (`zoteroAttachmentKey`, `fileHash`, vault-relative relpath, page number) and
    re-resolve the physical path locally.

Backend responses may carry an absolute path for an immediate open operation.
The plugin keeps it outside persistable DTOs.

The plugin must not direct users to a backend path-migration command. Backend
source identity is assumed to use the current Zotero-key or named-root contract;
unsupported legacy device-local DB recovery is outside the plugin UI.

### 1.3 Internal module ownership and stable facades (v0.36.0)

The plugin may decompose large implementation files behind stable TypeScript
facades. The following import paths and their current public exports remain
compatible for the entrypoint, plugin consumers, and tests:

- `src/agent/llmClient.ts` — facade for `src/agent/llm/`
- `src/ui/chatSidebar.ts` — facade for `src/ui/chat/`
- `src/ui/externalPdfView.ts` — facade for `src/ui/pdf/`

Implementation behavior belongs in the owner directories. A facade may declare
stable constants/types or re-export owned symbols, but must not retain duplicate
or inert implementation text merely to satisfy a source-string test. Tests for
sandboxing, provider commands, PDF state, rendering, and chat orchestration must
inspect or import the module that actually owns that behavior. `plugin/main.ts`
remains the Obsidian lifecycle entrypoint and may consume either the stable
facades or explicit owner modules without changing command IDs, view types,
settings fields, persisted DTOs, or backend command envelopes.

### 1.4 Asynchronous lifecycle safety (v0.36.0, strengthened in v0.40.1)

- Every public provider request owns a locally captured `AbortController` for
  its complete lifetime. `streamChat` and `complete` accept an optional caller
  `AbortSignal`; surfaces that can overlap (including independent Quick Query
  popovers) must create and abort their own signal. Closing one surface must not
  abort another surface's request. A request with an explicit caller signal must
  not replace the legacy foreground pointer used by sidebar controls.
- `LLMClient.abort()` remains the foreground-control API for existing sidebar
  stop/dismiss actions. The foreground pointer selects an active request but is
  never the source of truth for another request's lifetime. When a newer request
  finishes, an older still-active request becomes foreground again.
- A provider request whose local signal is already aborted, including one
  cancelled during asynchronous context preparation, must settle before any
  HTTP or CLI transport launches. Provider-specific error classification must
  rethrow `AbortError` unchanged.
- Streaming and non-streaming CLI subprocesses bind to the request-local signal.
  Non-streaming CLI construction must use the per-call model override and the
  same GUI-safe augmented environment (`PATH` plus device-local CLI temp paths)
  as streaming CLI construction.
- Closing an External PDF view invalidates its render token before timer,
  observer, cache, and index cleanup. Any in-flight PDF render must discard its
  result instead of touching the closed view DOM.
- Optional child-process streams must be checked before writes. A missing MCP
  `args` array is normalized to an empty array during command preparation.
- **A request's teardown must run at completion, not at launch (v0.42.4).** A
  provider path that returns a promise from inside the request's `try` settles
  that block immediately, so the `finally` releases the request — detaching the
  owner's abort listener — while the transport is still running. Every such
  return must be awaited inside the guarded block.
- **Listeners must be detached from the target they were attached to
  (v0.42.4).** Surfaces that follow the active document across windows (popouts)
  must record the window an event listener was attached to and remove it from
  that same window. Removing against the currently-active window strands
  capture-phase listeners on the previous one. A surface must also tear down its
  existing UI before its active-document reference moves.
- **Device-local scratch shared between vaults is swept per entry, with an age
  guard (v0.42.4).** The CLI cache is scoped to the Incurator repository, not to
  a vault, so a second vault opening in another window shares it. A startup
  sweep MUST NOT delete the directory wholesale — it removes only entries older
  than the longest a single request can legitimately live. Per-request cleanup
  in the request's own `finally` remains the primary mechanism; the sweep exists
  only for crash leftovers.
- **A scheduler's `dispose()` must disarm queued follow-ups (v0.42.4).**
  Cancelling a debounce timer is not sufficient: a pass already in flight
  re-fires from its own completion handler when a follow-up was queued, which
  would start work after unload. Disposal sets a terminal flag that every entry
  point checks, and clears the queued flag.

#### 1.4.1 Leaf narrowing must not trust the view-type string (v0.41.1)

Obsidian 1.7.2+ restores workspace tabs as **deferred** views. A deferred
`leaf.view` answers `getViewType()` with the real registered type while being a
placeholder that carries none of the concrete view class's methods. A matching
view-type string is therefore **not** proof of class identity, and neither is it
proof after an in-place plugin update, which can leave a live leaf holding an
instance built from the previous bundle.

- Narrowing a leaf to `ExternalPdfView` MUST go through a capability-checked
  guard that verifies the methods the caller will actually invoke. A bare cast
  guarded only by the view-type string is a defect.
- A leaf that fails the guard degrades to the leaf's persisted state. It MUST
  NOT throw, and it MUST NOT be force-loaded as a side effect of assembling
  context — building context is a read-only observation of the workspace.
- This is a shared-path invariant, not a per-surface one: the leaf resolver
  feeds both active-context capture and the open-tab inventory, so one
  unguarded cast takes down the context pins, sidechat Send, and the Quick
  Query popover together.

#### 1.4.3 Long provider waits must show progress (v0.42.0)

A CLI-backed provider round-trip is dominated by the provider service
handshake, not by inference: measured on a development machine, `agy --print`
takes 8.2–12.2 s for a one-word answer regardless of model or effort, while the
CLI binary itself starts in 0.29 s and an Incurator backend round-trip is
0.20 s. `--print` also cannot stream — nothing arrives until the whole answer
is ready.

- Any surface that awaits a provider turn MUST show a progressing indicator
  (elapsed seconds), not a static label. A frozen "Thinking…" is
  indistinguishable from a hang for the entire wait, and that ambiguity has
  already caused a real crash to be misread as slowness.
- A streaming callback MUST NOT overwrite the progressing indicator with static
  text while it has no content to show.
- The indicator MUST stop on success, on error, and on surface teardown, and
  MUST stop ticking once its surface is gone.

#### 1.4.2 Page canvases are exclusive to one render task (v0.41.1)

External PDF page canvases are reused across zoom, scroll, and document swaps.
PDF.js rejects a second `render()` on a canvas whose previous task is still
in flight ("Cannot use the same canvas during multiple render() operations").

- Each page's in-flight render task MUST be retained and cancelled, and its
  promise awaited, before a new render claims that page's canvas.
- Document swap, reload-from-disk, and view close MUST cancel every in-flight
  page render. The render token alone is insufficient: it prevents work
  scheduled after the bump but cannot release a canvas already owned by PDF.js.
- A cancelled task rejects with PDF.js's cancellation exception. That rejection
  is the expected outcome and MUST NOT be surfaced as a render failure.

### Reference-Mode Source Identity (v0.48.3)

A Reference-Mode source stores the **vault-side stub** in `sources.relpath`
(`04_Resources/References/<title>.md`). The external PDF path is not the
source's identity and is not stored as `relpath`, so a status lookup by that
path matches nothing even when the source is registered and fully built.

Status checks for a Zotero-backed PDF MUST send the durable logical identity
`zotero:<attachment key>`, which `get_source_row` resolves via
`logical_source_id`. Sending it only when no local path is known is not enough:
the path being resolvable is exactly the case that produced a false `untracked`,
which renders "Add source" and lets an already-added source be submitted again.

### Distant Equation References (v0.48.1)

Numbered-equation references are probed at `currentPage ±2` first, because that
neighbourhood covers the common case (an equation continuing onto the next
physical page) at one page fetch each.

When that probe fails the resolver performs a **whole-document lookup** through
the backend, which indexes every page of a tracked PDF and returns a page number
per hit, and fetches the located page(s).

Without this step a reference to an equation far from the reading position fails
closed, no resolved-references block is attached, and the provider must find the
page itself. A headless CLI provider cannot prompt for tool permission, so the
turn produces **no output at all** rather than a degraded answer — the failure is
total and its message names a permission rather than the missing reference.

Bounds, all required:
- the document-wide lookup runs only after the adjacent probe fails;
- at most 3 located pages are fetched per reference;
- a locator error preserves fail-closed behaviour — a resolved-looking reference
  with no content is worse than an unresolved one.

### Vault File Events (v0.46.0)

The plugin subscribes to `vault.on("rename")` and `vault.on("delete")`. Before
v0.46.0 it subscribed to no vault file events at all, so a file moved after
import left every stored reference pointing at a path that no longer existed —
chat history keeps the path inside an `ai-agent-edit` block's message text, and
the only feedback was `File not found`.

- **Rename** records the move in a bounded rename journal and forwards it to
  `wiki plugin source relocate` so the backend reconciles its three path
  columns. The backend call is fire-and-forget: a rename must never block
  Obsidian's own file handling, and an unregistered file is the common case
  rather than an error.
- **Delete** forgets the path in the journal and calls
  `wiki plugin source missing`, which marks the source without retiring
  anything.
- **`resolveVaultFile` consults the journal only after every exact-path
  candidate fails.** It still refuses a basename fallback: a same-named file in
  another folder is a different note and retargeting an edit to it would
  silently corrupt the wrong file. The journal is not that fallback — it holds
  exact provenance from Obsidian's own rename event, so it can only resolve to
  the same file.
- The journal collapses chains on write (A→B then B→C means A resolves to C),
  drops an entry when a file returns to a path it is redirecting away from, and
  is bounded so a long-lived vault cannot grow it without limit.


## 2. Persisted Settings Schema

> **Logging is not a setting.** Plugin logs go through a namespaced logger
> (`src/utils/logger.ts`): `warn`/`error` always emit (prefixed `[Incurator]`),
> while verbose `debug`/`info` are gated by the per-device dev flag
> `localStorage["incurator-debug"]` (read once at load). There is **no**
> `PluginSettings` field for logging and it is never synced.

### 2.1 `PluginSettings`

Stored in `data.json` (Obsidian plugin storage). All fields required unless marked optional.

`sidechatKnowledgeEnabled` defaults to true, including older settings where it
is absent, and is captured at Send before asynchronous preparation. Off disables
automatic vault evidence, workspace-note consultation and PDF semantic
suggestions; selected/open/pinned context and explicit document references,
wikilinks and deliberate tool requests remain available. The base prompt must
not advertise automatic curator tools when off. The composer exposes a
native Knowledge select with Off, Search, Research and Discovery.
Allow the toolbar groups to wrap when the sidebar narrows on desktop.
The optional sidechatKnowledgeMode defaults to search on enabled installs.
Freeze it alongside the legacy boolean before asynchronous work. Bind
automatic lookups, Refetch and pending popup evidence to their owning
mode. The selection also controls response guidance. Search favors short
source lookup. Research separates observations, paper claims, conditions
and disagreements. Discovery checks existing work, labels hypotheses and
requests a discriminating test with a matched control, prediction and
rejection condition. Allow abstention. Keep Quick Query read-only and
selection-focused. Preserve fixed missing-primary and Discovery local
fallback notices in the provider pack even when evidence is clipped.
Keep arbitrary diagnostics on the trace. No implicit candidate promotion. Chat/Plan and its prompt addendum
are removed; a legacy stored `chatMode` key has no behavioral effect.

Evidence lookup runs concurrently with document preparation, with immediate
rejection handling. Workspace notes are consulted once per turn outside the PDF
loop, also for Markdown. With Knowledge on, the popover starts its existing four-second evidence
wait alongside reference preparation and retains the result for follow-ups;
this does not reduce the enabled retrieval quality or cap provider generation.
With Knowledge off, check the setting before reusing cached or pending popup
evidence. Keep document references, selected material, pins and follow-ups.
If an eligible automatic lookup fails or the popup still lacks a response
after its wait and document preparation, send a fixed `<incurator_lookup_status>`
notice in place of that evidence. Keep backend errors and failed items out
of the prompt. A successful empty result, a policy skip and disabled
Knowledge must not produce a failure notice.
This also applies to search failures reported in an otherwise successful
pack. Surface a fixed search or vector failure notice separately from any
usable evidence. Never forward exception details. Quick Query fits rendered
items at their actual boundaries, retains the closing tag and reports the
omission count when a partial pack fits. Omit the entire pack with a gap
notice if the remaining space cannot hold its framing.
Sidebar conversation messages are sent once, without a second recent-message
summary. Exclude empty assistant placeholders and generated thinking blocks
from replay and continuation requests without editing persisted messages.
Omit interrupted reasoning too. Preserve literal tags in Markdown code examples.
Included tabs retain their live text and path list. Skip duplicate
Markdown bodies and do not follow links automatically from an excluded tab.
For edits, including explicit bulk deletion, budget the source window before
adding the file path and selection. Keep the source lines unmodified for SEARCH.
Compare select-all against the original editor snapshot before clipping. Bound
long selection hints when the text is present or exceeds the source budget.

**Long Markdown questions (v0.82.12).** For sidebar reading turns reserve
room for system instructions, conversation replay, other provider input
and the reply. Share a conservative UTF-8 allowance across included editor
buffers, file attachments, pinned snapshots and Markdown selections. Return
unused space from short notes. Fit the body before adding focus boundaries.
Use the latest question to search the captured text locally, including long
lines and notes without headings. Preserve short highlights and label gaps.
When a selection itself is too long, search within it and keep its primary
status. Never use an excerpt to replace a stored editable range. Keep
historical chat records intact and refresh enabled pins on the next Send.
Choose an excerpt before saving a newly attached oversized Markdown file.
An incomplete live body cannot stand in for a different pinned revision.
Limit the length of Markdown outlines on both reading surfaces and
share outline space across included tabs. If a current Markdown line
reference outlives the editor highlight, use its path, original line and
literal text to locate the surrounding passage without changing its range.
Since v0.82.13, a failed original-line lookup can center reading evidence
on a unique exact match starting on the previous or next line of that
buffer. Count overlapping matches. Require a nonblank reference fitting
both the window and 2,048 UTF-16 units. No edit can use this fallback. Explicit
same-note links still resolve against the complete captured editor text.
Reserve the current nonblank focus ahead of historical file evidence.
Prefer a matching ATX heading to a table-of-contents mention. Share
identical complete same-source file bodies before dividing space. A Korean
question about a change stays on the reading path unless it asks for an edit.

**Whole Markdown and over-window replay (v0.83.0).** Use a complete
included editor or attachment snapshot for an explicit whole-document read.
Do not reconstruct it from a stored excerpt. Bind Quick Query to the
selection owner. Whole-note analysis does not turn on Knowledge or change
the edit protocol. Preserve ordinary replay when it fits. Before the final
stream, account for instructions, current question, images, earlier turns
and requested documents. Use a conservative UTF-8 allowance with output
reserve and a separate limit for Claude's command-line argument.
Process oversized textual input in ordered, labelled ranges with no gaps.
Keep recent turns when possible. Intermediate reads use the configured
provider with the ephemeral no-plugin-tools policy, an explicit owner
signal and no PDF reader. Check the selected provider and model across
asynchronous launch verification before sending any text. Combine oversized findings in bounded passes.
Reject empty, failed, reported partial or cancelled stages and nonprogress.
Never publish intermediate results as chat messages or apply edits from
them. Stop and switching sessions invalidate pending reads. Check growing
continuations too. The persistent session schema is unchanged.
Capture included sources before bundle verification can yield. A truncated
whole-note reply can retain its input in memory for manual continuation.
Never substitute a different active note if that input has expired.
Quoted commands, negative scope and how-to questions do not authorize
a whole read. Reject mixed file exclusions before dispatch. Bind each
multi-pass request and its live manual continuation to one provider,
model and, for Ollama, host, including between successive calls.
Keep original turn identities during compaction so duplicate pointers
cannot acquire a new target when an earlier exchange moves to a read pass.

**Question grounding (v0.82.14).** Keep the user's literal question for
routing and presentation. On a brief referential continuation, same-source
Markdown lookup can use a prior user topic. Never infer a topic from an
assistant answer. A new topic or explicit selection wins. With Knowledge on,
an included selection can contribute up to 600 UTF-16 units to project and
vault searches. Refetch uses the captured query and workspace. Render the
matching passage in the workspace note. Disabled Knowledge skips automatic
retrieval. Preserve original source labels and edit coordinates.
Only show latency and L3 completeness when the result includes those metrics.
Keep live traces and refetch requests local to their originating turn.
Keep the complete history and last truncation state while preparing a
manual continuation. Capture the selection source before the popup trigger
can outlive its original tab. Retain normalized workspace matches on the
matched line, including repeated terms and literal trailing dots.

Resolve fresh PDF references only against the captured matching document.
Historical attachments retain their text without a new page lookup. Keep
a popup tied to the source and workspace of its selection across tab
switches. Recheck viewer identity before relying on a local page reader.


```typescript
interface PluginSettings {
  // LLM provider selection
  provider: LLMProvider;           // "antigravity" | "claude" | "openai" | "ollama" | "deepseek"
  model: string;                   // model ID, validated against backend catalogue
                                   // (v0.23.0) NO `latexModel` plugin setting: the
                                   // region-extraction model is sourced from the
                                   // backend `llm.latex_extract_model`/`vision_model`
                                   // via the Dashboard runtime snapshot — see §2.6.
  sidechatKnowledgeMode?: "search" | "research" | "discovery";
  sidechatKnowledgeEnabled: boolean; // default true; automatic prior-knowledge lookup
  codexReasoningEffort: CodexReasoningEffort;  // ""|"low"|"medium"|"high"|"xhigh"|"max"|"ultra"
  claudeEffort: ClaudeEffort;      // ""|"low"|"medium"|"high"|"xhigh"|"max"
  agentEffort: string;             // Ollama/Antigravity reasoning-effort slot; empty = provider default
  antigravityPrintTimeoutSec: number;
  deepseekApiKey: string;          // device-local optional key; empty = use DEEPSEEK_API_KEY
  ollamaHost: string;              // default "http://localhost:11434"

  // Usage tracking (device-local)
  providerUsage: Record<LLMProvider, ProviderUsage>;

  // UI preferences
  diffMode: "inline" | "side-by-side";
  streamingEnabled: boolean;
  quickQueryEnabled: boolean;      // drag-to-select In-line Copilot popover (default true)
  maxContextLength: number;        // tokens

  // MCP configuration for external/non-Incurator tool servers
  mcpServers: MCPServerConfig[];

  // PDF viewer settings
  pdfCaptureMode: "text" | "image" | "both";
  pdfWindowRadius: number;         // pages ± current page
  pdfOutlineEnabled: boolean;
  pdfRagEnabled: boolean;
  pdfRagTopK: number;
  pdfVisionFallback: boolean;
  pdfFullDocumentIndex: boolean;

  // Incurator integration
  incuratorEnabled: boolean;
  incuratorBackendCommand: "wiki";          // sentinel; runtime resolves <repo>/.venv/bin/wiki
  incuratorBackendArgs: string[];           // default []
  incuratorRepoPath: "";                // no persisted device path; runtime discovery only
  incuratorDefaultDestination: string;   // vault-relative folder for reference stubs/copy imports
  incuratorDefaultImportMode: "copy" | "reference"; // reference creates a link stub
  incuratorPdfAssetFolder: string;       // vault-relative base folder for extracted PDF images of non-Zotero sources; each PDF gets a filename subfolder; "" = backend default 05_Assets/<slug>/
  incuratorStatusPolling: boolean;

  // Cross-device knowledge auto-sync over Syncthing (optional; undefined = enabled for older data.json)
  autoSyncEnabled?: boolean;       // master switch for all auto-sync behavior
  autoSyncOnLoad?: boolean;        // run autosync once when Obsidian opens
  autoSyncWatch?: boolean;         // watch peer snapshots; filter the known self snapshot (desktop only)
  autoSyncNotify?: boolean;        // toast only when peers actually delivered changes

  // Zotero integration
  zoteroBasePath: "";              // deprecated persisted field; backend cache owns roots
  // v0.30.0: zoteroProfiles/recentZoteroItems live in-memory on settings for
  // call-site compatibility but are ALWAYS persisted as [] in data.json; the
  // durable store is .curator/zotero_profiles.json (ZoteroProfilesFile below).
  zoteroProfiles: ZoteroImportProfile[];
  recentZoteroItems: string[];     // LRU item keys, newest first, max 50

  // Scroll position persistence (optional)
  lastMarkdownScrollPosition?: LastMarkdownScrollPosition;
  fileScrollPositions?: Record<string, FileScrollPosition>;
}
```

Rules:

- `provider` and `model` must be consistent. On load and refresh,
  apply only declared provider-specific replacements, retaining valid effort.
  Keep nonempty custom IDs. Empty selections use the provider default.
  Display the same resolved preset in dashboard provider and extraction rows.
  Codex chat and single completions both use stdin, preserving the native
  sandbox and omitting repository developer instructions.
- `codexReasoningEffort`, `claudeEffort`, and `agentEffort` are persisted
  provider-specific effort slots. Empty `agentEffort` means the active
  Ollama/Antigravity backend should use its provider default.
- `ollamaHost` is the plugin-side Ollama base URL. Empty or missing values fall
  back to `http://localhost:11434`.
- **Region extraction (v0.22.0, supersedes the v0.21.0 `latexModel` plugin setting)**:
  the dedicated vision models (`llm.vision_model` / `llm.latex_extract_model`) are
  configured in the Dashboard (§2.1.2) and are honored at the **backend `add source`
  ingest layer** and the plugin's interactive PDF extraction surfaces
  (SYSTEM_BEHAVIOR §26.2a). The plugin no longer persists a `latexModel` setting.
  The interactive PDF right-click **Convert to LaTeX** action calls
  `wiki plugin pdf transcribe`, which resolves
  `latex_extract_model → vision_model → (main chat model if vision-capable)` in the
  backend; its returned text MUST be normalized (one
  `<transcription>...</transcription>` block; explanatory prose, labels, and fences
  stripped) before the plugin copies or injects it. An Antigravity-backed
  extraction passes the complete transcription request as the `agy --print`
  prompt and the resolved model through `--model`. An explicit
  `latex_extract_model` or `vision_model` used by this action receives `low`
  effort when that model declares `low`; fixed/no-effort models omit
  `--effort`. If both explicit slots are empty, the final main-model fallback
  retains its user-selected effort. Stdin-only prompt transport or scratch-agent
  progress narration is not a successful transcription.
  **Cmd+Shift+X "Snip PDF Region to Chat" (v0.28.0)** routes by the *main chat
  model's* vision capability instead (SYSTEM_BEHAVIOR §26.2a): a vision-capable
  main model receives the crop image DIRECTLY via the interactive chat image
  channel (§2.1.3) with NO `wiki plugin pdf transcribe` round-trip; a non-vision
  main model falls back to `wiki plugin pdf transcribe` (text injected, image
  dropped). The pymupdf `regionText` is retained as a caption in both cases.
- `deepseekApiKey` is device-local secret material. It must not be written into
  shared vault config; backend config may instead reference `DEEPSEEK_API_KEY`
  through `llm.deepseek-api.api_key_env` or a local encrypted backend secret
  through `llm.deepseek-api.api_key_secret`.
- `providerUsage` is device-local and must not sync across Obsidian Sync.
- All plugin `data.json` writes MUST flow through one serialized settings
  writer (`persistSettings`). Direct call sites must not each invoke
  `saveData(_persistableSettings())`; scroll-position debounces, usage
  accounting, migrations, `saveSettings`, `updateSettings`, and unload all share
  the same writer so concurrent saves cannot clobber each other with stale whole
  settings snapshots.
- `autoSyncEnabled`, `autoSyncOnLoad`, `autoSyncWatch`, and `autoSyncNotify` are
  optional for older `data.json` files. Runtime reads use the `!== false`
  convention, so absent values are treated as enabled and only explicit `false`
  disables that auto-sync behavior. The desktop incoming-data watcher MUST
  register an error listener: directory deletion, rename, and permission errors
  are logged instead of surfacing as unhandled Electron exceptions, while the
  60-second safety poll remains available.
- The chat sidebar footer may expose provider/model as one compact selector.
  Selecting a model from another provider must update both `provider` and `model`.
- AI Provider settings must show model context-window information on the
  **Model** row, not as a separate setting row. Catalogue context windows are
  provider/CLI token capacities. The sidebar estimates space for Markdown
  questions from the assembled input. Other document guards use character
  limits. Neither method computes exact provider tokenization.
- `incuratorDefaultDestination` defaults to `"04_Resources"` for new installs.
- `incuratorDefaultImportMode` defaults to `"reference"` (no file copy).
- `incuratorPdfAssetFolder` defaults to `""` (v0.5.6). When empty the plugin
  omits `--asset-dir` and the backend uses its default `05_Assets/<slug>/`.
  When set it is the base folder for non-Zotero add-source PDFs; the plugin
  appends a sanitized PDF filename stem. Zotero-backed PDFs derive their asset
  dir from the matching Zotero import profile (Section 1.1).
- Incurator backend enablement must render its configured/disabled state as a
  compact status row directly below the Enable setting, not squeezed into the
  Enable row.
- The Dashboard must not expose a standalone Devices tab. Syncthing device
  information belongs in Overview as a compact mapping from device name to the
  shared Vault and Zotero folders. The current device must be marked in that
  list, including local fallback entries that Syncthing does not list as remote
  devices. The Overview System table must not duplicate device identity.
- Purple context pins may be removed down to zero for the current turn. Automatic
  visible context may be re-created on the next turn. The plugin MUST enumerate
  every eligible open Markdown/PDF leaf and record whether that leaf is currently
  visible in its split. Every unique `(view type, portable source/file identity,
  page when present)` context key renders a chip. Visible leaves default to
  eye-on; hidden tab-group leaves default to eye-off. Only eye-on or explicitly
  pinned/materialized refs may contribute to provider tab lists, bodies, outlines,
  continuity summaries, primary-context detection, or edit targets. Hidden
  identity-only PDF chips MUST NOT be sent with placeholder content; inclusion
  must first materialize the page or surface an actionable capture failure.
  Pinned purple chips must expose eye/eye-off prompt inclusion controls and
  excluded refs must not be sent to the provider. Tab open/close/layout changes
  must refresh this inventory in addition to active-leaf changes.
- Zotero data-directory configuration must have a single visible entry point:
  **Backend Zotero status > Open setup**. The setup dialog defaults to
  `~/Zotero`, displays home-directory paths with `~` instead of an absolute
  `/Users/...` prefix, and writes the backend-owned Zotero configuration.
- `incuratorBackendCommand`, `incuratorBackendArgs`, and `incuratorRepoPath` are
  per-device settings. The default command `wiki` is a sentinel for
  `<repo>/.venv/bin/wiki`; the plugin must not resolve a bare PATH `wiki`.
  When `incuratorRepoPath` is blank, the desktop plugin may use a memory-only
  local sibling repo hint such as `<workspace>/Incurator` when it contains both
  `setup.sh` and `.venv/bin/wiki`. That hint must not be persisted to plugin
  `data.json`. When `.cache/config/devices.json` has a non-empty
  `backend.repo_path` for the local device, that value overrides any synced
  `incuratorRepoPath` from plugin `data.json` at runtime. Saving settings
  refreshes the local device entry so a path edit is recorded immediately.
- **Setup/build fingerprint check:** `./setup.sh` writes a shared backend/plugin
  build manifest. The plugin compares its bundled build fingerprint with
  `wiki plugin version`'s backend build fingerprint and displays a setup/rebuild
  banner only when those fingerprints are missing or mismatched. Semantic
  backend/plugin version labels alone are not enough to show an update banner
  when the fingerprints prove both sides came from the same local setup run. If
  the backend package has no generated build manifest, `wiki plugin version`
  still returns `build.backend_version`, `build.plugin_version`,
  `build.git_commit`, and `build.schema` fallback fields so the update check has
  a stable JSON shape. If `incuratorRepoPath` is set, clicking the banner executes
  `cd <incuratorRepoPath> && ./setup.sh`; it must not force `git pull`.
  The runtime MUST also compare its own bundled build identity with the plugin
  bundle installed in the active vault. A disk/runtime mismatch means a newer or
  different bundle has been copied but not loaded; sidechat provider launch MUST
  stop before credential/provider startup and expose a reload action. The update
  action may offer renderer reload only after every required plugin artifact has
  copied successfully; a partial copy must remain an error and must not reload.
- `mcpServers` carries **one Incurator entry plus any external servers**
  (amended v0.53.0). The original wording said the field was for
  "external/non-Incurator MCP servers" only, which never matched the plugin:
  chat has always gated its curator tools on
  `mcpServers.some(s => s.enabled && s.name.toLowerCase().includes("incurator"))`,
  so an Incurator-named entry is exactly what enables the knowledge base. The
  spec is corrected to describe that, and `wiki mcp install obsidian` is the
  supported way to write it.
- **The prohibition that remains** is the one the original sentence was really
  protecting: Incurator's own plugin integration must not require MCP tool
  discovery for **static metadata such as model choices**. Model lists, provider
  config, and settings-tab content are read through the backend CLI
  (`wiki plugin ...`) and must keep working with no MCP server configured. Only
  knowledge-base retrieval — `curator_query`, `curator_fetch_context`,
  `search_curator`, `curator_get_pdf_toc`, `curator_get_pdf_context` — may
  depend on it.
- On desktop startup and settings save, the plugin may read local Syncthing
  config files and refresh `.cache/config/devices.json` with the current device's
  launcher settings. This removes the need to run `wiki devices sync` for normal
  Obsidian use.
  The current device should be identified from Syncthing REST `myID` when
  available, then from per-device `incuratorRepoPath`/backend launcher metadata,
  before falling back to hostname matching.
  During refresh it preserves entries for devices still present in the active
  shared-folder snapshot and prunes stale device ids that no longer appear.
  Dashboard device lists must render every processed registry device, including
  Syncthing-only remote devices with no local backend launcher. Device names
  come from Syncthing/registry metadata. Platform text is shown only when a
  real `platform.system` or equivalent synced fact exists; otherwise the UI
  should label the platform as unknown.
- `recentZoteroItems` stores Zotero item keys only. The plugin updates it after
  successful Zotero imports and may use it to rank search suggestions, but it
  must not duplicate Zotero metadata in settings.
- **Zotero profile storage (v0.30.0).** The durable store for import profiles
  and the recent-item LRU is `.curator/zotero_profiles.json`:

  ```typescript
  interface ZoteroProfilesFile {
    profiles: ZoteroImportProfile[];
    recentItems: string[];        // LRU item keys, newest first, max 50
  }
  ```

  Contract:
  - On plugin load (after settings and session load), the plugin reads the
    file and mirrors it into `settings.zoteroProfiles` /
    `settings.recentZoteroItems` so existing call sites are unchanged.
  - **Read and parse are distinct failure modes.** Only a missing file triggers
    legacy migration. An unreadable file, a file that contains invalid JSON
    (corruption, truncation) **or a structurally unrecognizable payload** (not
    an object carrying both `profiles` and `recentItems` arrays — the exact
    shape the plugin writes) MUST NOT — post-migration the legacy fields are
    blank, so that fallback would load an empty list and the next save would
    silently overwrite the recoverable file. In both cases the plugin keeps
    profiles read-only for the session (the load guard stays unset so no write
    can occur), logs the error, and surfaces a Notice telling the user to
    repair or delete the file. Entry-level damage inside the arrays still
    normalizes and counts as loaded.
  - A profile entry is valid only if its `name` is a string; `{}` or name-less
    junk entries are dropped during normalization. An empty-string name remains
    valid (the settings UI allows blanking a name and renders a `Profile N`
    fallback), so real profiles are never destroyed by normalization. The
    remaining required string fields (`templatePath`, `outputFolder`,
    `outputSubfolder`, `outputFilename`, `assetFolder`, `assetSubfolder`,
    `bibliographyStyle`) are coerced to `""` when missing or non-string —
    field-level damage must not delete the profile — and unknown/deprecated
    keys (e.g. `imageFolder`) are preserved for the asset-folder migration.
    `lastUsedAt` is kept only when numeric.
  - If the file is missing and legacy profiles exist in `data.json`, the plugin
    migrates them non-destructively: write the new file first, then persist
    settings (which blanks the legacy fields). The migration is best-effort —
    an I/O failure is logged and retried on the next load; it never aborts
    plugin onload.
  - `data.json` persists `zoteroProfiles: []` and `recentZoteroItems: []` —
    the vault file is the single durable store — but **only after the store
    has loaded/migrated** (the load guard is set). Before that point the
    legacy values pass through persistence unchanged: `loadSettings()` may
    persist its own migrations before `loadZoteroProfiles()` runs, and
    blanking then would destroy the only copy of the legacy profiles if the
    subsequent store write failed.
  - Writes go through `saveZoteroProfiles()` (invoked from `saveSettings()`),
    guarded so a write can never happen before the initial load (which would
    wipe the synced file with empty in-memory state).
  - For an existing canonical file, a serialized write parses, validates,
    merges, and serializes the exact current text supplied to the synchronous
    `DataAdapter.process()` callback. Local same-name profiles win while
    peer-only profiles, recent keys, and timestamped deletion tombstones
    survive. The merge boundary normalizes both operands, so a partially
    damaged runtime payload with missing `profiles` or `recentItems` treats
    that property as an empty array instead of throwing. The plugin installs
    in-memory state only from the committed string returned by `process()`.
    Typed structural corruption blocks writes without changing canonical
    bytes; a generic process failure rejects that save but does not permanently
    misclassify otherwise valid data as corrupt.
  - Initial creation when the canonical file is genuinely missing may use a
    sibling temporary file and rename, with cleanup after partial temp-write or
    rename failure. The portable adapter exposes no create-if-absent/CAS
    contract, so simultaneous first creation is not claimed as conflict-free.
    `ZoteroImportProfile` contains only vault-relative paths, so the file is
    portable across Linux/macOS.
- Zotero-managed PDFs registered from the sidechat/purple-pin flow use
  Reference Mode. A failed backend import/register payload must surface as an
  error state and show a user-visible failure notice instead of silently
  returning to the previous chip state. Successful registration should return a
  queued or ready source state, and the generated `04_Resources` reference stub
  should identify the attachment with portable Zotero metadata rather than a
  device-local PDF path. When the plugin supplies both its resolved local path
  and `zoteroAttachmentKey`, the backend must retain the key as the portable
  source identity and must not require the path in generic
  `external.path_roots`.
- Zotero path settings may contain a data directory or a direct
  `zotero.sqlite` file path. Backend PDF resolution must normalize direct
  sqlite paths to their parent data directory before checking Zotero `storage/`
  or linked-attachment roots.
- Zotero PDF resolution failures must be structured. `wiki plugin zotero
  resolve-pdf` returns `state=db_missing` when no readable Zotero database is
  found, `state=attachment_key_missing` when the DB has no requested attachment
  key, and `state=attachment_file_missing` when the DB has an attachment path
  but no readable PDF exists in any configured data or linked-attachment root.
  The response should include checked roots/paths where available so the plugin
  can show repair-oriented UI without guessing filesystem locations itself.
- Plugin Zotero repair UI should be centralized. Settings, Dashboard, Zotero
  link failures, and sidechat Add-to-Incurator failures should open the same
  Zotero setup/repair dialog instead of each inventing separate status,
  save-root, or repair handling.
- When backend Zotero responses include checked roots or checked attachment
  paths, the shared repair dialog should present them as candidate roots that
  can populate the data-directory or linked-attachment-root field. The plugin
  should not require the user to manually copy long filesystem paths from an
  error message.
- The latest chat request carries one language bridge. It must instruct the
  model to use English as the internal
  working language for every question: translate the latest user request to
  English for reasoning, search terms, MCP/tool arguments, and synthesis, then
  postprocess the final answer back into the original input language unless the
  user explicitly requests another output language.
- When MCP tool output for `curator_query` is rendered into the chat transcript,
  the plugin may compact the visible tool-result block, but it must preserve
  parseable `fallback`, `error`, and `trace` fields so the Sources & Trace panel
  can link the answer to its source evidence and query trace.
- Curator DAG pages live under the hidden `.curator/Collections/` folder, which
  Obsidian's `metadataCache` never indexes, so curator-layer wikilinks
  (`[[<layer>/<ID>]]` for `01_Contexts/CTX-`, `02_Atoms/ATM-`, `03_Concepts/CON-`,
  `04_Synthesis/SYN-`) are not natively resolvable. The plugin MUST register a
  single markdown post-processor that rewrites these rendered links — accepting an
  optional `.curator/Collections/` prefix and an optional `.md` suffix, and
  preserving any `#` subpath — into clickable links that call
  `workspace.openLinkText(".curator/Collections/<layer>/<ID>.md", "", false)`. The
  rewrite MUST apply on every surface that renders curator markdown (chat sidebar
  answer, quick-query popover answer, and the reading view of an opened DAG page),
  MUST mark a link whose target file does not exist with an `is-missing` class
  instead of opening a nonexistent page, and MUST NOT alter non-curator internal
  links, external links, real-vault embeds, or `[[PHASE:…]]` edit-loop markers.
  The rewrite is navigation-only: it does not register these hidden nodes in the
  native Graph view or Backlinks pane.
- Chat-sidebar assistant answer links that encode an explicit vault block target
  (`<note>#^<block_id>`) or render as a source locator label
  (`<note> > ^<block_id>`) MUST open through
  `workspace.openLinkText("<note>#^<block_id>", "", false)`. The parser MUST be
  conservative: ordinary local links without a block anchor and external URLs
  keep their normal behavior.
- All sidechat providers MUST receive the same grounded vault-link instruction
  from the shared base system prompt. The provider should emit
  `[[vault/relative/path|label]]` only when an exact existing target path is
  present in included open/pinned context, a usable ContextService locator, or a
  provider tool result. Markdown targets omit `.md`; non-Markdown suffixes are
  preserved; known `#heading` and `#^block_id` subpaths are retained, with an
  explicit block id taking precedence over a heading. The prompt MUST prohibit
  invented paths and use plain text when the target is uncertain.
- Prompt-included `ContextRef` values MUST retain their `filePath` identity when
  present. A safe vault-relative Markdown/PDF ref exposes that identity as one
  completed `vault_link_target` literal (including a known PDF page), without a
  competing raw `.md` path, so weaker providers copy rather than reconstruct
  it; absolute, external, or unsupported file paths retain a plain file-path
  label only. ContextService
  provider formatting MUST expose a `vault_link_target` only for vault-backed
  locators with a non-empty relative path and a usable `exact` or
  `fallback_file` status. The declared source kind and file suffix MUST agree
  (`vault_pdf` with `.pdf`; Markdown kinds with `.md`). External, stale,
  unavailable, duplicate-anchor, source-fallback, mismatched, or otherwise
  ambiguous locators MUST NOT become vault-link targets.
- The provider can receive a plain `pdf_excerpt` line for a fresh,
  source-supported L1 passage with one matching span ID. Require an exact
  `vault_pdf` locator, a registered source, a positive PDF page, a canonical
  Zotero attachment target and a safe Markdown stub under `04_Resources/`.
  Emit only the escaped leaf name without `.md` as `reference_label` and
  the verified physical page as `indexed_page_number`. A section marker
  alone cannot verify a page. Keep this metadata in the item budget.
  The label identifies the reference and makes no claim about the formal
  publication title. Never forward the URI, key, folders or a fabricated
  link. Preserve the original locator for Sources & Trace.
- Ordinary visible-vault wikilinks in assistant Markdown remain owned by
  Obsidian's native renderer and navigation. The plugin MUST NOT scan the full
  vault for prompt candidates or regex-rewrite arbitrary answer prose after
  generation. Hidden Curator links, PDF page/section links, and explicit block
  locators retain their existing scoped handlers.
  Sidebar and Quick Query display Markdown MUST protect unescaped alias
  separators in table wikilinks without modifying stored answers or code.
  Resolved Markdown note titles and aliases MUST NOT trigger PDF page or
  section inference. Explicit block locators keep their own navigation.
  From v0.61.0 it also returns `state=attachment_file_denied` when the file is
  present and the backend is not permitted to open it. This is distinct from
  `attachment_file_missing` and must not be presented as a missing file; the
  payload carries `path` and `grant_folder`. Plugin UI must handle it
  explicitly rather than falling through to a default that shows the raw
  state string. See SYSTEM_BEHAVIOR §12.3.
  From v0.80.0 it likewise returns `state=attachment_file_not_downloaded` when
  the attachment is a cloud placeholder whose bytes are not on this machine.
  It is distinct from BOTH of the above: nothing was deleted and nothing was
  refused, so the payload carries `path` and an EMPTY `grant_folder` — there is
  no folder whose granting would help. Plugin UI must handle it explicitly.
  Ingest must NOT degrade to the reference stub on this state, for the same
  reason it must not on a denial: the source would silently become a few lines
  of frontmatter instead of the document it points at.

### 2.1.1 Zotero Import Profiles

Saved Zotero import profiles define the note template, output folder,
subfolder, filename, asset folder, and bibliography style used by the import
wizard. Each profile carries an optional `lastUsedAt` epoch-ms timestamp
(v0.23.0), stamped when the profile is used for an import or when a new profile is
created. The wizard presents profiles **most-recently-used first**: the Import
Profile dropdown is ordered by `lastUsedAt` descending (profiles never used sort
last, preserving their insertion order; ties stable), and the wizard opens with
the most-recently-used profile loaded so the user's current working profile is at
the top without manual re-selection. Sorting operates on a copy
(`sortProfilesByRecency`); the persisted `zoteroProfiles` insertion order is not
mutated by rendering.

**Profile editing must write through to the live stored profile (v0.42.1).**
Persisting profiles replaces `settings.zoteroProfiles` with objects re-read from
the merged on-disk store, so any object reference captured when the editor was
rendered is detached as soon as the first edit saves. A settings editor
therefore MUST resolve the profile it mutates at write time (by index into the
current `settings.zoteroProfiles`) rather than holding a captured reference;
writing to a stale reference silently discards every edit after the first while
still showing the typed value in the field. The profile editor exposes no Save
button, so each field MUST also commit on blur — `onChange` alone leaves the
final keystroke's write racing the store swap.

Successful Zotero note imports MUST stamp the originating profile name into note
frontmatter as `zotero_profile`. The reload command MUST prefer the matching
profile by that stamp for template rendering and annotation asset localization,
falling back to `zoteroProfiles[0]` only for older notes without a valid stamp.

The reload command MUST resolve the Zotero **item key** before re-rendering. A
`citekey` is not a Zotero item key (`get_zotero_item_metadata` queries
`items.key`), so when no item key can be parsed from `zotero_app_url` the reload
MUST NOT rewrite the note from a citekey-derived empty-metadata result: if the
backend returns empty metadata, reload MUST abort with a clear error and leave
the note unchanged.

The deprecated `imageFolder` profile field is retired from stored profiles by a
one-time load-time migration: on load, any profile still carrying `imageFolder`
is normalized to `assetFolder`/`assetSubfolder` (same mapping as
`resolveProfileAssetSpec`) and `imageFolder` is deleted, then settings are
persisted. New code MUST read `assetFolder`/`assetSubfolder`.

The Zotero item search modal must request empty-query suggestions when it opens.
Empty-query suggestions come from the backend's recent Zotero results; returned
results may then be re-ranked by `recentZoteroItems` so recently imported items
float to the top.

Output subfolders, filenames, and asset subfolders are rendered through the
plugin's Nunjucks `TemplateRenderer`. The renderer supports the same base item
metadata used by note templates plus path-oriented filters such as `pathSafe`,
`firstAuthorLast`, `authorLast`, and `joinTags`. Rendered path segments must be
sanitized before writing files into the vault.

The import writer MUST preserve exact-path update behavior. If creation fails
because a case-insensitive filesystem already contains the same vault path with
different letter case, it MUST resolve exactly one case-insensitive existing
file, read that file as the template's existing content, re-render, and modify
the existing file. This user-triggered import refreshes the selected item's
current Zotero links/keys while preserving persisted template regions. It MUST
NOT swallow non-collision creation failures or guess a match beyond the output
path.

### 2.1.2 Vision/PDF Extraction Model Rows (Dashboard, v0.22.0)

The Dashboard **LLM Provider** card exposes TWO rows for the backend vision
extraction models (SCHEMA §2.5; SYSTEM_BEHAVIOR §26.2a), mirroring the
Primary/Fallback rows and persisting through `wiki config set llm.<key>`:

- **PDF ingest model (full-page)** → `llm.vision_model`. A dropdown of
  **vision-capable** catalogue models (`supportsVision === true`) plus
  "— (disabled, use pymupdf4llm)". Status shows the model + health (installed/
  exceeds-RAM for Ollama; reachable for cloud).
- **LaTeX/region extract model (light)** → `llm.latex_extract_model`. The same
  vision-only dropdown plus "— (use PDF ingest model)". When empty, the row's
  status MUST show the EFFECTIVE resolved model (e.g. "↳ using <vision_model>") so
  the fallback is visible, never implicit.

DeepSeek Flash supports plugin chat images only. Neither extraction row offers
DeepSeek for new selections. Show a saved ID missing from the extraction
options as unavailable and preserve it when applying unrelated changes.

These are backend config values, set in the Dashboard and consumed by the backend
`add source` ingest path. Both rows filter to vision-capable models so a text-only
model cannot be selected via the UI; the backend additionally validates vision at
use and raises on a configured-but-non-vision model. (The plugin's interactive
region surfaces consuming these values is a planned follow-up — see the §2.1
region-extraction rule.)

### 2.1.3 Interactive chat image channel (v0.28.0)

When a chat turn carries an image (Cmd+Shift+X crop, pasted image, or PDF-page
capture) and the active provider runs via CLI (`shouldUseCli` → antigravity,
claude, codex; Ollama/DeepSeek use the HTTP image-block path), `LLMClient` MUST:

- **Write** each image content part to `<repo>/.cache/cli/chat_images/<run-id>/`.
  If the repository path cannot be resolved, fail visibly; there is no vault
  fallback. This is the only allowed temp/cache root for plugin-created chat
  images. Reference the image in
  the CLI prompt by absolute path (e.g. "Read the image file at <path> …"),
  mirroring the backend `vision.describe_image_via_cli` pattern. Containment remains active: Codex uses its native sandbox directly; other
  CLIs retain the OS wrapper (§13.6).
- **Enable scoped `Read` for image-bearing turns ONLY**: drop `Read` from the
  claude `--disallowedTools` denylist and add `--add-dir <chat_images dir>`;
  antigravity reads natively under `--add-dir`. Codex gives the current
  image directory its own native workspace root (§13.6). DB-scoped MCP curator tools stay
  available (denylist mode — NOT `--allowedTools`, which would drop MCP). The gate
  is "any message in the assembled `LLMMessage[]` payload carries an image part": a
  **text-only turn MUST keep the hardened denylist that lists `Read`** and MUST NOT
  add the image dir.
- **Confined claude Read scope.** claude is the only provider whose `Read` is
  denied by default, so it is the only one re-enabling `Read` on an image turn.
  For that turn the claude `--add-dir` MUST be confined to JUST the `<chat_images
  dir>` — NOT the broad allowed roots (vault + Zotero) — so the re-enabled `Read`
  cannot reach arbitrary vault/Zotero files (claude has no blanket permission
  bypass, so an out-of-add-dir `Read` would prompt/deny). This preserves the
  v0.23.0 no-vault-read hardening for image turns. Antigravity retains its broad add-dir set. Codex grants WRITE access
  only to sidechat vault/cache roots, including the active image directory.
- **Cleanup robustness.** Cleanup (below) MUST also run if pre-spawn setup
  (`getCliCwd`/`buildCliCommand`) throws synchronously before any child spawns, since
  no `close`/`error` event fires in that case.
- **Cleanup.** Temp PNGs are removed in the outermost `finally` of the CLI/stream
  call (success, error, AND abort); the per-run subdir is removed; stale
  `chat_images/*` dirs are swept on plugin load. No temp image survives a completed
  send.

`ContextRef.pendingCropBase64` (a crop awaiting deferred handling) is resolved at
send-time by `materializeContextRefs`: a **vision-capable** main model KEEPS
`imageBase64` (so it flows through this channel) and retains `content`/`regionText`
as a caption; a **non-vision** main model calls `transcribePdfCrop` and replaces
`content` with the LaTeX (dropping `imageBase64`). The flag is cleared either way.
The materialize step runs AFTER the assistant "Thinking…" message is rendered, so
Send is never blocked by transcription/image work.

### 2.2 `SessionData`

The v0.88.0 lifetime contract adds versioned full diagnostic capsules per saved
session and exact assistant/turn identities. Every trace-producing chat launch
is bound to a durably saved turn. Backend producers publish complete diagnostic
receipts before releasing live ownership; the receipt appears as an inspectable
attachment even if a CLI omits its full tool result. Session/turn validation is
repeated under the shared local session lock at receipt publication.

Plugin and backend session read/merge/write use matching kernel locks, including
first creation and immediate CLI pruning. Native lock artifacts are installed
with the plugin, verified before mutation, and never replaced while loaded.
The pre-v0.88 updater copies only three files. The first upgrade requires
the full installer for each vault. If the native runtime cannot load, disable
chat persistence and direct the user to reinstall the plugin without touching
the chat store. A runtime installation failure is distinct from invalid JSON.
The Python backend is not required merely to save an existing reply offline.
External synchronization still requires complete session conflict merging and
does not participate in the local kernel lock.

Only the winning session/turn grants effective diagnostic ownership. Independent
receipt bytes remain through turn replacement for recovery by a later valid
revision and become physically reclaimable at terminal session deletion.
Full conversation replay and thumbnails remain unchanged; diagnostic capsule
metadata is not injected into provider prose. A view saves using its own loaded
session ID, never a replacement selection, and rebases edits newer than an
in-flight save's mutation epoch before adopting the committed state.
Bind the view to the timestamp and revision key of the session it loaded.
An unrelated save can install a newer revision under the same ID. Before
advancing the timestamp, continuing a reply or saving streamed output,
check this binding and rebind to a changed winner with the draft intact.
Track local revisions through queued saves and restore the previous binding
on a failed Send that still owns the same snapshot.

For an Incurator server in the Codex configuration, the per-launch diagnostic
override must recognize a `wiki` command regardless of the order of keys
within the server table. A command under a different table does not qualify.

Stored in a separate `sessions.json` file. It must never be merged into
`data.json`.

The implementation must tolerate `sessions.json` being synchronized between
devices. For an existing file, it parses and merges the exact current text
supplied inside Obsidian's atomic `DataAdapter.process()` callback. Sessions are
merged by `ChatSession.id`, keeping the copy with the newest `updatedAt`
timestamp. This prevents a Linux save from deleting a distinct macOS session,
or vice versa, when a sync peer updates the canonical file near the commit.
All read/merge/write operations are serialized in one process so overlapping
save requests cannot commit from the same stale disk snapshot. Backend
`wiki reset` must not delete this shared durable file.

Canonical session reads MUST distinguish `missing`, `valid`, `corrupt`, and
`unreadable`. Only `missing` may enter legacy/default migration. `corrupt` or
`unreadable` state MUST preserve the existing file, surface a recovery notice,
and block ordinary writes for that plugin run; the same fail-closed rule applies
if invalid state appears between load and save. Existing valid writes MUST use
the synchronous atomic process callback for strict parse, merge, sanitization,
and serialization, then install only the returned committed text. A generic
process failure rejects the current save without reclassifying valid bytes as
corrupt. Initial creation may use a sibling temporary file plus rename; a failed
temp write or rename MUST leave any previous target intact and remove the
temporary file. The adapter has no portable simultaneous create-if-absent/CAS
guarantee, so that first-create limitation is explicit.

After a valid load or successful creation, ordinary saves go directly to
`process()` without a separate directory check, file lookup or history read.
The callback validates the current file on every save. Its sanitized candidate
can be reused only if the adapter confirms exactly the serialized candidate.
If the adapter returns different text, validate and install that text. If the
adapter fails before the callback runs, diagnose invalid state with a typed
read. A vanished file must never be recreated from stale in-memory history.
Initial creation and migration retain directory setup and the typed preflight.

Each dispatched save owns one immutable JSON snapshot. Reconcile a pending
batch with the completed commit before notifying the view. Apply tombstones
from both sides, keep newer sessions and prefer a surviving local active id.
Keep winning local objects intact so a failed queued Send can roll back its
own message. The next batch still merges against current disk state.

Send checks a detached receipt of its own batch before consuming the draft.
The receipt captures only the active id and the ordered message ids, roles
and contents of that conversation. Joined callers share the same immutable
receipt. Later edits to live state cannot change it. The receipt stays in
memory and adds no fields to the synced file.

```typescript
interface SessionData {
  chatSessions: ChatSession[];
  activeChatSessionId?: string;
  deletedSessionIds?: string[];  // tombstones so synced deletes do not reappear
}

interface ChatSession {
  id: string;           // UUID
  title: string;
  createdAt: number;    // unix ms
  updatedAt: number;    // unix ms
  messages: ChatMessage[];
}

interface ChatMessage {
  id: string;           // UUID
  role: "user" | "assistant" | "system";
  content: string;
  timestamp: number;    // unix ms
  contextRefs?: ContextRef[];
  isStreaming?: boolean;
  diffAutoOpened?: boolean;  // true once this message's edit diff was auto-opened
}
```

Rules:

- `chatSessions` is local plugin history. It is not sent to the backend.
- `diffAutoOpened` is set once, when a completed assistant answer that proposes
  `ai-agent-edit` blocks has its diff auto-opened. It makes the immediate diff
  open at-most-once per message and prevents re-opening on history re-render.
- When synchronized, separate sessions from different devices must be preserved.
  Concurrent edits to the same session are last-writer-wins by `updatedAt`.
- `activeChatSessionId` is the session currently visible in the sidebar.
- A Send owns the input revision, raw value, session and captured attachment
  identities. Commit the question before consuming those inputs. Preserve
  newer edits, including retyped identical text, and new or pinned chips.
  A failed start remains retryable without a duplicate question or model
  request. Skip standalone saves of an empty assistant placeholder. Finish
  with a visible error or stopped state on interruption and report write
  failures without discarding the draft or a completed answer.
- Sidebar chat titles are display summaries derived from the first assistant
  answer after the first user question. Until that answer exists, the first user
  question is the temporary title. Session rows display relative last activity
  from `updatedAt`.
- Sessions containing pinned `ContextRef` items with `backendStatus` must not
  assume that status is still current on next load; re-poll via
  `wiki plugin source status`.
- Every `sessions.json` write, including first-write and legacy-migration
  paths where no previous file can be merged, must pass through the sync
  sanitizer. Device absolute paths in `ContextRef.filePath` and runtime-local
  `backendStatus` fields must not be persisted as durable session identity.

Zotero profile storage follows the same typed-read, fail-closed, serialized,
commit-time atomic process rule for an existing file. Profile deletion records
a timestamped tombstone keyed by profile name; a peer-only stale profile cannot
be unioned back after deletion.

### 2.3 `MCPServerConfig`

```typescript
interface MCPServerConfig {
  name: string;
  command: string;
  args: string[];
  env?: Record<string, string>;
  enabled: boolean;
}
```

The persisted current-schema field remains required. Runtime command
preparation nevertheless normalizes malformed or legacy missing/null `args` to
`[]` so a damaged setting cannot crash plugin startup before validation or UI
repair.

For HTTP-provider tool injection, model-facing MCP function identifiers are a
sanitized transport detail. Each exposure pass must build an explicit,
collision-free map from the exposed identifier to the original `(serverName,
toolName)` pair; dispatch must never reconstruct original names by splitting or
unsanitizing model text. If two original pairs sanitize to the same identifier,
both remain callable under deterministic unique exposed names.

MCP process shutdown rejects and removes every pending JSON-RPC request before
clearing runtime state. It then waits for graceful exit, sends `SIGTERM` after a
bounded grace period, escalates to `SIGKILL` if necessary, and waits for a final
bounded completion. Late exit events from an old process generation must not
clear a restarted server's process or ready state. Request timeout handles are
cleared on response, exit, and shutdown so each Promise settles exactly once.
Each generation starts with an empty newline-delimited JSON buffer, and stdout
from a child that is no longer current must be ignored.

## 3. Model Catalogue

### 3.1 Source of Truth

The plugin must not maintain a divergent hard-coded cloud model list.
The canonical catalogue is `backend/src/curator/data/models.json`.

The plugin must not ship a parallel handwritten cloud model list. At build time,
it imports and bundles the backend `models.json` file directly. At runtime,
settings, chat sidebar controls, and the Incurator Dashboard LLM Provider card
read the bundled catalogue synchronously; they must not wait for MCP startup or
tool discovery to populate model names.

The backend may still expose `get_available_models` for external MCP agents, but
the Obsidian plugin's model dropdown must not depend on that MCP tool.

### 3.2 `ModelOption` (Plugin Representation)

```typescript
interface ModelOption {
  id: string;
  label: string;
  supportsVision: boolean;
  contextWindow?: number;
  efforts?: string[];
  defaultEffort?: string;
}
```

The plugin UI uses `efforts` as the sole reasoning-control authority. An absent
or empty array hides the effort control and causes command construction to omit
the provider effort argument. On an explicit model change the effort resets to
`defaultEffort` (or the first declared effort); load-time migration preserves a
still-valid stored effort and otherwise normalizes it. There is no parallel
`supportsThinking` flag or fictional "tier" transmitted from the backend.

DeepSeek appears in the catalogue under plugin provider key `deepseek` and maps
to backend key `deepseek-api`. The plugin must call the API directly with a
Bearer key from `deepseekApiKey` or `DEEPSEEK_API_KEY`; it must not attempt a
CLI/OAuth login flow for DeepSeek. Both streamed and single-response calls send
the model's selected `reasoning_effort` with thinking enabled. On a tool round,
replay DeepSeek's `reasoning_content` separately from assistant `content` within
the same request loop. Never embed the displayed thinking markup in tool replay.

## 4. Source Status Schema

### 4.1 `IncuratorSourceState`

```typescript
type IncuratorSourceState =
  | "unknown"           // status not yet fetched
  | "untracked"         // not registered in backend
  | "l1_ready"          // registered and L1 is usable, but L2/L3 are not ready
  | "l2_ready"          // L2 Atoms exist, but L3 Concepts are not ready
  | "queued"            // registered, L2/L3 job pending
  | "running"           // L2/L3 job in progress
  | "l3_ready"          // L3 complete (concept-grounded answers available)
  | "l4_ready"          // L4 Synthesis complete
  | "stale"             // content hash changed since registration
  | "missing"           // registered but file not found at stored path
  | "moved"             // file path changed, hash matches a known source
  | "hash_drift"        // path unchanged but content hash changed
  | "moved_and_hash_drift"  // both path and hash changed
  | "error";            // last ingest attempt failed
```

Rules:

- `"l1_ready"` corresponds to `l1_status='done'` while L2/L3 are incomplete.
- `"l2_ready"` corresponds to `l2_status='done'` with at least one authoritative
  verified serving unit while L3 is incomplete.
- `"l3_ready"` corresponds to `l3_status='done'` while L4 is incomplete or
  `l4_status='skipped'` because no eligible shared synthesis exists.
- `"l4_ready"` corresponds to `l4_status='done'`.
- `"error"` wins over all ready states when any active layer reports `error`.
- `"running"` must expose `runningLayer` ("l1"|"l2"|"l3"|"l4") to show progress.
- `"untracked"` must trigger the "Add to Incurator" action prompt, not silent import.
- Dashboard layer badges must render `l4_status='skipped'` explicitly as
  `Skipped`, not as an empty/unknown status.
- Dashboard Knowledge Graph counts are DB-serving counts: L1 done sources,
  serving L2 units, live L3 community reports, and current L4 synthesis nodes.
  The plugin must not count disposable Collection Markdown files.
- `l3_ready` requires a live report grounded in that source. An exception-free
  global pass with no eligible report is `skipped`, not `l3_ready`.

### 4.1.1 "Added" badge for built sources (v0.5.6)

- The four ready states — `l1_ready`, `l2_ready`, `l3_ready`, `l4_ready` —
  render as a single non-clickable **"Added"** badge in the chat context chip.
  Clicking it is a no-op (it must NOT fall through to the re-ingest modal or
  Zotero auto-register). The badge tooltip still exposes the underlying layer
  state (e.g. `Incurator: l2_ready`).
- This is a label + click-guard only. There is no `added` backend state and no
  new DB status; the status poll keeps returning the layer states above.
- A subsequent refresh that re-derives `stale`, `missing`, `moved`,
  `hash_drift`, `moved_and_hash_drift`, or `error` makes the badge actionable
  (clickable) again with its existing label and behavior.
- `queued` and `running` keep their existing labels and informational click
  behavior (job notice), unchanged.

### 4.2 `IncuratorSourceStatus`

```typescript
interface IncuratorSourceStatus {
  state: IncuratorSourceState;
  sourceId?: number;
  sourcePath?: string;
  destinationRelpath?: string;
  contextId?: string;       // CTX-<UUID8> when L1 complete
  pageCount?: number;
  currentPath?: string;     // for "moved" state
  candidatePath?: string;   // for "moved" state
  requiresRebind?: boolean;
  message?: string;
  updatedAt?: number;       // unix ms of last status poll
  runningLayer?: string;    // "l1"|"l2"|"l3"|"l4" when running
  l1Complete?: boolean;
  l2Complete?: boolean;
  l3Complete?: boolean;
  l4Complete?: boolean;
}
```

## 5. Curator Query Schema

### 5.1 `wiki plugin query` Contract

The plugin calls `wiki plugin query` for sidebar-style concept-grounded answers.
The backend may expose the same behavior through MCP for external agents, but
the local Obsidian plugin path must not require Incurator MCP startup.

Command input:
```json
{
  "question": "What are the main contributions of this paper?",
  "input_language": "English",
  "english_query": "What are the main contributions of this paper?",
  "final_output_language": "English",
  "workspace_path": "/absolute/path/to/workspace",
  "force_new": false
}
```

JSON output:
```typescript
interface CuratorQueryResult {
  ok: boolean;
  answer?: string;
  question: string;
  input_language?: string;       // detected original language, e.g. English/Korean
  english_query?: string;        // query actually used for internal search/reasoning
  final_output_language?: string;// language required for final user-facing answer
  trace?: CuratorQueryTrace;
  error?: string;
}

interface CuratorQueryTrace {
  matched_concepts: string[];    // CON-<UUID8> IDs
  source_ids: number[];
  source_paths: string[];
  section_ids?: string[];        // toc sN IDs when section provenance exists
  synthesis_node_ids?: string[];
  community_report_ids?: string[];
  memory_path_ids?: string[];
  insight_candidate_ids?: string[];
  prompt_trace_ids?: string[];
  source_span_ids?: string[];
  trace_id?: string;             // QTR-<UUID8>
  route?: "local" | "global" | "explore" | "source-section";
  pack_id?: string | null;       // PACK-<UUID8> for ContextService-backed routes
  snapshot?: Record<string, unknown> | null;
  budget?: Record<string, unknown> | null;
  latency_ms: number;
  l3_complete: boolean;          // whether full concept graph was available
}
```

Rules:

- For ordinary workspace/domain questions without a primary selected context on
  the latest user turn, the Obsidian sidechat must call
  `wiki plugin context fetch` by default and inject the formatted evidence pack
  into provider context. It must not inject the backend synthesized answer by
  default.
- For L3-complete ContextService-backed answers, `wiki plugin query` MUST return
  the same `pack_id`, `snapshot`, `budget`, prompt trace ids, and provenance
  arrays at the additive result level and inside `trace`. L3-incomplete degraded
  fallback may omit these fields until it is migrated to ContextService.
- Expected provider failures return `ok=false` and the existing `error` field
  while preserving the available QTR/PTR ids, warnings, ContextService metadata,
  and retrieval provenance at the additive result level and inside `trace`.
  The hidden command must print this one parseable JSON object and exit 1; it
  must not emit a traceback or report exit 0. Unexpected runtime/storage defects
  remain exceptions rather than being relabelled as provider failures.
- `wiki plugin query` remains the explicit backend-synthesis JSON surface. It is
  not the default sidechat grounding path once `wiki plugin context fetch` is
  available.
- The Obsidian sidechat must send structured language metadata with plugin
  queries: `input_language`, `english_query` when already known, and
  `final_output_language`. For non-English input, the backend may compute
  `english_query`, but the JSON response must expose the resolved
  `english_query` so the English internal query is auditable.
- The plugin detects `input_language` with a deterministic Unicode-script
  classifier (Hangul → Korean; Han without Kana → Chinese; Hiragana/Katakana →
  Japanese; Cyrillic → Russian; Arabic/Devanagari/Thai/Greek/Hebrew/…; default
  Latin → English), run fresh per request. A single canonical detector is shared
  by the curator-query path and the plain-chat path. `final_output_language`
  always equals the freshly detected `input_language` unless the latest request
  explicitly asks for another output language.
- The three language fields are response/trace-only. They appear in this JSON but
  are never written into generated node frontmatter.
- Backend query search, intent classification, and synthesis context must use
  `english_query` as the internal working query. The final answer must target
  `final_output_language`, not a language inferred from earlier chat turns.
- The plugin must skip `wiki plugin query` when the latest turn is focused on
  user-selected text, an editable line range, a PDF page reference, or a
  selected crop/image. Those turns are answered from the selected context rather
  than from a workspace-wide dynamic curation query.
- PDF-focused turns use adaptive routing. Visible local PDF.js context is always
  preferred and does not require source registration. When local context is
  unavailable, the plugin may request read-only backend PDF context: unregistered
  PDFs receive an ephemeral parse, and registered L1-complete PDFs receive durable
  CTX sections. Vault evidence retrieval is not gated on L3 (v0.62.3); only the
  concept-grounded *framing* of the answer is. Passive chat must never import or
  register a PDF.
- The backend does not save query answers as generated Exhibitions. Each query is
  a sessionless curation answer with a `QTR-` trace over selected DB-native search
  and graph evidence.
- When the latest chat turn is not inside a workspace folder, the plugin sends an
  empty `workspace_path` so the backend resolves `workspace_id=default`. The
  plugin must not bind an arbitrary workspace (e.g. the first `curate.yml` in the
  vault) to a conversational chat.
- If `fallback="l3_incomplete"` and `trace.l3_complete=false`, do not present
  the response as concept-grounded. Show that the document is still being
  processed and fall back to `fetch_document_section` or local PDF context.
- The returned answer text may be used to call `wiki plugin promote` after user
  approval.
- The plugin must display `trace` in a "Sources & Trace" panel when available.

### 5.2 `wiki plugin promote` Contract

Command input:
```json
{
  "question": "What should we preserve from this answer?",
  "answer": "The reviewed answer text to promote.",
  "workspace_path": ""
}
```

JSON output:
```typescript
interface PromoteAnswerResult {
  ok: boolean;
  promoted_to?: string;      // vault-relative path in 02_Wiki/
  error?: string;
}
```

Rules:

- The plugin must request explicit user confirmation before calling
  `promote_answer`.
- After promotion, the plugin should refresh the status of any pinned context
  referencing the source.
- Promotion must not be called automatically; it always requires a human action.

## 6. PDF Context Schema

### 6.1 `ContextRef` (Chat Context Attachment)

```typescript
interface ContextRef {
  type: "file" | "selection" | "line-range" | "pdf-page" | "text" | "image";
  label: string;
  content: string;
  isPinned?: boolean;
  sourceViewType?: string;
  imageBase64?: string;
  backendStatus?: IncuratorSourceStatus;
  windowPages?: PdfWindowPage[];
  outline?: PdfOutlineItem[];
  pageLabels?: string[];       // PDF PageLabels, 0-based physical page -> printed label
  ragHits?: PdfRagHit[];
  textQuality?: PdfTextQuality;
  isScannedLike?: boolean;
  filePath?: string;
  lineStart?: number;
  lineEnd?: number;
  pageNum?: number;
}
```

### 6.2 PDF Quality Fields

```typescript
interface PdfTextQuality {
  score: number;            // 0.0–1.0
  charCount: number;
  wordCount: number;
  lineCount: number;
  brokenCharRatio: number;
  whitespaceRatio: number;
  isScannedLike: boolean;   // true if OCR or low text density
  source: PdfTextSource;    // "pdfjs" | "obsidian-text-layer" | "dom" | "none"
  reason?: string;
}
```

Rules:

- `isScannedLike=true` must trigger vision fallback if `pdfVisionFallback=true`.
  Text-mode capture must not set `isScannedLike=true` when the viewer exposes
  substantial selectable DOM text; usable PDF.js/DOM text remains the fast path
  and must not be replaced by image fallback.
- PDF context must never be written to `.curator/` without explicit user approval.
- PDF viewer chat and durable PDF knowledge refinement are separate workflows.
  Normal chat over an open PDF must use viewer-local page/selection/crop context
  first and must not require source registration. Purple context chips and
  `Add to Incurator` are the durable refinement controls: they register the
  source, create instant L1, and queue L2/L3 build jobs.
- The Incurator PDF viewer must keep scroll work lightweight: lazy page rendering
  and current-page detection are coalesced through `requestAnimationFrame` so a
  burst of raw scroll events schedules at most one page calculation/render trigger
  per frame. Pending scroll frames are cancelled when the view closes.
- Provider-context assembly must never import/register an untracked PDF as a
  side effect. Passive viewing and read-only backend fallback leave source rows,
  reference stubs, CTX pages, assets, and ingest jobs unchanged.
- Backend PDF context responses expose
  `context_source="durable_l1_projection"|"ephemeral_parse"` and may expose a
  `degraded_reason`. Durable L1 projection serving requires a registered source,
  `l1_complete=true`, and a readable CTX projection. The CTX projection is
  derived/disposable; SQLite remains authoritative for source/L1 status and
  source-span locators.
- Queued L2/L3 jobs are executed only by an explicit worker path such as
  Dashboard Jobs `Run queued`, `wiki jobs run`, or an active backend worker. The
  Add-source chip must not wait for L2/L3 completion.
- In sidechat prompts, user-added context references such as line references,
  selected text, explicit text snippets, and PDF snips are the primary focus for
  the current turn, including when those explicit snippets are pinned. Pinned
  whole files/pages and automatically visible context are background grounding.
  Context chips may be toggled invisible/excluded; excluded chips remain visible
  in the UI but must not be included in model prompts, continuity summaries, or
  primary-context detection.
- A PDF snip (`Cmd+Shift+X`) must capture the text **scoped to the cropped
  rectangle** — the text-layer lines whose boxes fall inside the snip — and use
  that region text as the crop's primary-focus content. It must not inject the
  whole page text (or its RAG hits) into the primary focus, and it must not
  discard the region text entirely. The crop image is first transcribed through
  the backend-resolved PDF extraction model; when that succeeds, the transcription
  replaces the text-layer region text and the crop image is not forwarded to the
  main chat model. When extraction fails and the cropped region has no selectable
  text (e.g. a scanned page), the crop falls back to an image-only reference that
  is still marked as primary focus.
- Selected-context sidechat turns should include current page/document structure
  as supplementary grounding when available: Markdown headings as a compact
  outline and PDF outline/window context for PDF tabs. These outline/page blocks
  must not replace the selected text, line range, or crop as the primary answer
  target.
- If selected PDF text/crop or the latest PDF-focused user request is itself a
  cross-reference pointer (for example `Section A4.2`, `p580`, `Figure 19.1`,
  `Eq. (19.6)`, `수식 (10)`, or a bare dotted equation label such as `(19.11)`),
  the plugin may add a `<resolved_cross_references>` block ahead of generic page
  background. Each reference entry should identify the label, resolved target
  page when known, section title when known, confidence, and the fetched target
  text/snippet. Pointer resolution first uses local PDF outline/window/index/search
  evidence. For an exact equation label in the latest request that is missing
  from the loaded window, the plugin may fetch a small ordered adjacent-page set
  through read-only backend PDF context (`page_num=<candidate>`, `radius=0`), next
  page first, and must stop at the first exact label match. If that bounded scan
  exhausts without an exact label, any loose same-number search hit must remain
  unresolved and must not be serialized into `<resolved_cross_references>`.
  Latest-request resolution runs only for the active PDF or an explicit primary
  PDF context ref with the same canonical document identity; visible,
  pinned-background, and merely prompt-included PDF tabs do not qualify. This
  fetch requires a resolvable current-device source identity, never registers
  the PDF, and never broadens a provider's native filesystem roots or tool
  permissions. Pointer resolution failures must not silently turn the current
  page into the answer target; the prompt must tell the provider when the
  referenced target could not be located. Concretely, every extracted reference
  the plugin could not deliver target text for must be named in an
  `<unresolved_cross_references>` block carrying a `note` attribute that (a)
  states the text could not be retrieved from the material available, (b)
  directs the provider to answer from the context already supplied and say
  plainly that it could not retrieve the referenced item, and (c) forbids the
  provider from opening, reading, or searching the source file itself. Omitting
  the block is a contract violation, not a graceful degradation: a prompt that
  names neither the target nor the failure reads as though nothing was asked,
  and a provider running headless will attempt a tool call it cannot be granted
  permission for — the runtime auto-denies it and the user receives no answer
  at all. The block carries labels only and never a snippet, so failing closed
  on content is preserved.
- The `note` must claim only that retrieval failed, never that the item is
  verifiably absent from the document. How exhaustively the plugin searched
  varies by call site — the quick-query popover supplies no whole-document
  locator at all, and where one is supplied it yields nothing when the backend
  is offline — so "confirmed absent" would direct the provider to state a
  falsehood with confidence. That is the same wrong-context failure the
  fail-closed rule exists to prevent, merely relocated from the snippet into
  the note.
- A reference whose page text was folded into a nearby sibling reference must
  appear in NEITHER block. Hint transfer marks such a reference internally as
  unresolved purely to suppress a duplicate render; it is resolved, and its
  text is already quoted under the sibling's entry. Serializing it into the
  unresolved block would assert that a page the provider can read in the same
  prompt could not be retrieved. Implementations must therefore distinguish
  "no target text" from "target text delivered elsewhere" rather than
  overloading a single resolution state for both.
- Whatever prompt block is emitted last — the recency anchor at the position of
  strongest provider attention — must carry the unresolved-reference rule too,
  not only the resolved-target rule. An anchor that names solely
  `<resolved_cross_references>` re-asserts a partial contract at the exact
  point where it overrides everything earlier, which in a long session can
  steer the provider back into the auto-denied tool call.
- Theorem-family pointers (`Theorem`, `Lemma`, `Corollary`, `Proposition`,
  `Definition`, `Result`, `Claim`, `Conjecture`) accept letter-prefixed
  appendix numbering (e.g. `Result A4.1`), and their line-anchored definition
  sites (a line beginning `Result A4.1. …`) participate in the caption/
  definition index exactly like figure and equation captions. Outline titles
  of the form `Appendix 4 …` additionally answer to the aliased number `A4`
  so appendix-numbered anchors can locate their owning outline range; the
  alias is additive and never shadows the plain chapter entry in document
  order.
- Explicit printed-page locators (`p581`, `p. 581`, `page 581`) resolve to a
  physical PDF page through an ordered evidence chain: (1) PDF `pageLabels`
  when present; (2) a front-matter offset inferred from printed header/footer
  numbers visible in already-known page texts — the modal `physical − printed`
  delta is accepted only with at least two supporting pages and a strict
  majority of candidate-bearing pages, ties failing closed; (3) a direct scan
  of known page texts for a page whose extracted printed header equals the
  requested number; (4) an identity guess (physical = printed) that is kept
  only while unverified — the moment the identity page's own extracted header
  names a different printed number, the locator flips to unresolved instead.
  A contradicted identity page must never be serialized into
  `<resolved_cross_references>` (fail closed: no context is always preferred
  to wrong-page context). During async resolution the plugin may run a small
  bounded number of fetch rounds (≤3): a contradicted identity page yields a
  header-derived repair candidate (`printed + observed delta`) that the next
  round fetches and accepts only through the printed-header scan, and headers
  on fetched pages feed back into offset inference so resolution converges.
- Attached PDF/image snips must be sent to vision-capable models as image parts.
  For non-vision models, the prompt must explicitly state that image details are
  unavailable instead of silently dropping the crop. A primary-focus reference
  that carries an image but no text (an image-only crop or dragged image) must
  still emit a `<primary_focus_selection>` anchor naming the attached image as
  the core subject, so the image is never buried under background page context.
- When the active PDF viewer already provides local page text, nearby window
  text, or image/crop context, provider context assembly must skip backend
  whole-PDF context and PDF RAG calls for that turn. Local PDF.js text/image
  context is the fast path; backend PDF window/outline and RAG are fallback
  paths when local viewer context is unavailable.
- For a PDF-focused turn, the plugin must not **present** an answer as
  concept-grounded unless the relevant source is L3-complete — but L3 must not
  gate whether vault evidence is **retrieved** (v0.62.3). Framing is already
  governed by the `fallback="l3_incomplete"` rule above; withholding retrieval as
  well made duty 2 unreachable. Measured on a live vault: `l3_status='done'` for
  **0 of 44 sources**, so the retrieval never ran while any PDF tab was focused,
  and the same query returned `route: local` with 30 evidence items across 6
  sources while `community_report_ids` was 0. L1 section serving and L3 concept
  framing remain separate capabilities.
- If the latest user message includes an editable Markdown line-range and asks
  to fix, rewrite, polish, translate, or otherwise modify the selected text, the
  assistant must propose an `ai-agent-edit` SEARCH/REPLACE block. Ordinary
  questions about selected text must answer normally without proposing edits.
- **A primary selection suppresses vault retrieval only for an EDIT request**
  (v0.62.3). Asking to rewrite, fix, translate or reformat the selection skips
  the vault query; asking a *question* about the selection does not. The earlier
  rule skipped it for any selection at all, which disabled the retrieval that
  duty 2 depends on — "I selected this; what else have I written about it?" is
  the case that needs it most.
- **The plugin's provider key is persisted OUTSIDE the vault** (v0.62.4). It is
  still stripped from `data.json` — that rule does not change — but it is now
  handed to `wiki plugin secret set`, which encrypts it under the machine-local
  `.cache/config/secrets/`. The plugin bridge invokes that command with
  `--value -` and writes the actual key through the child process's stdin; the
  credential MUST NOT appear in argv, logs, or process diagnostics. Restoring at
  load prefers `process.env`, then the store. Without the second path the key was
  memory-only, and a GUI-launched
  Obsidian has no shell environment, so **every plugin update lost it**;
  reproduced deterministically, and it blocked the acceptance test twice.
  **The plugin's key and the backend's own are separate by design** — possibly
  different accounts or tiers — so the plugin stores under
  `obsidian-deepseek-api-key` while `wiki config provider` uses
  `deepseek-api-key`. They share the encryption, never the value.
  **Signing out MUST reach the store, not just the settings object** (v0.71.0).
  Because the key lives in two places, clearing `settings.deepseekApiKey` is only
  half a sign-out: `restoreDeepseekKeyFromStore()` reads the encrypted store at
  every load, so a sign-out that stops at the settings object is silently undone
  by the next restart while the UI still reports the key as cleared. `wiki plugin
  secret rm --name <name>` is the other half, and the sign-out button calls it.
  Deleting an absent key is `ok: true, deleted: false`, never an error — the user
  can sign out with nothing stored, or twice — and a backend that cannot be
  reached must not abort sign-out, since the local half is already cleared.
  Removal is per-name, so signing the plugin out leaves the backend's own key
  (`deepseek-api-key`) untouched, consistent with the two being separate by
  design.
  **The key is deliberately per-device and MUST NOT travel** (decision,
  2026-08-22). `.cache/config/secrets/` is repo-local, git-ignored, and its
  Fernet key is generated per machine, so each device is configured once. Two
  alternatives were considered against a stated requirement that the key follow
  the user across devices, and both were rejected:
  (a) **persist it in `data.json`** — on the reference vault this is already
  excluded from both git and Syncthing, so it would work today, but the
  protection then rests entirely on per-device ignore rules that regress
  silently (Syncthing ignore patterns are per-device, so one new or re-imaged
  device leaks the key), and `data.json` also carries device-specific backend
  paths (`incuratorBackendCommand`, `incuratorRepoPath`) that MUST stay local —
  which is why `.stignore` excludes it in the first place;
  (b) **move it to the synced `.curator/settings.yml`** — that file does sync and
  is git-ignored, so it satisfies the requirement, but it leaves the key in
  plaintext at rest on every device, and encrypting it is meaningless once the
  decryption key must travel alongside it. One entry per device is the accepted
  cost; the guide states this so the behavior does not read as the update bug it
  resembles.
- **With Knowledge on, the popover's vault evidence is bounded and cached** (v0.62.4). It waits at
  most 4 s — measured, the fetch takes 59–99 s — and shares a pending or
  successful fetch for the same mode and backend launcher. A timeout keeps
  the fetch pending. Only a failed fetch that still owns the cache clears
  it, allowing the next eligible question to retry. An edit request skips it entirely, matching the
  sidechat. Evidence is a bonus, never the gate on an answer.
- **With Knowledge on, the popover resolves vault evidence BEFORE the turn** (v0.62.3,
  §4.2). It issues one backend context fetch for the question, formatted by the
  same `formatCuratorContextPack` the sidechat uses, and injects it as
  `<incurator_evidence_pack>`. This adds **no tool rounds** and grants the popover no
  tools — the zero-MCP guarantee is unchanged. The popover previously assembled
  only from the selection, the current file's outline, pinned refs and citation
  resolution, so it could never surface the reader's other notes.
- **Localized-question edit-affordance suppression (v0.23.0).** A `Cmd+Shift+L`
  line-range (and any other primary-focus selection) is BOTH a primary-context
  ref and an editable ref, which previously injected the `<editable_selection>`
  affordance and the `<edit_review_loop>` contract into the very same payload that
  the recency anchor told to "answer only, do not modify the document" — a direct
  contradiction that let long, edit-heavy sessions drift back to whole-file edits.
  The contract is now: when the latest turn carries a primary-focus selection AND
  is NOT itself a Markdown edit request (`shouldSuppressEditAffordances`), the
  plugin MUST omit both the `<editable_selection>` block and the
  `<edit_review_loop>` contract so the recency anchor is unopposed. The suppression
  is UNCONDITIONAL with respect to prior turns — it does not consult
  `priorAnswerOpenedEditLoop`, because the reported failure case is exactly a fresh
  localized question following an earlier whole-document edit. Genuine edit turns
  are unaffected: any edit-phrased request flips the latest turn back to an edit
  request and restores both affordances.
- If the latest request uses selected PDF/text context as an example for a
  Markdown-file edit, the selected region is a pattern clue, not the sole edit
  target. Provider context must include the full content of open Markdown edit
  targets so the assistant can search the whole file for similar occurrences,
  preserve HTML as HTML and Markdown as Markdown, and return SEARCH/REPLACE
  hunks that are reviewed in the Markdown editor before mutation.
- SEARCH location must be resilient and ambiguity-safe. A single shared matcher
  (`utils/editMatch.findSearchBlock`) is used by every apply and preview path. It
  tries `exact` → `line-trim` (same line count, per-line trimmed equality, for
  indentation/whitespace drift) → `anchored` (≥3-line blocks, first/last non-blank
  trimmed lines as anchors). It returns the REAL file span (callers splice the
  file's own text). When two or more spans are plausible, or an anchored span
  balloons past 3× the search size, it returns `null` and the UI reports "could
  not find" — it never applies a guessed/ambiguous edit. The preview diff is built
  with the same matcher, so the shown diff equals what apply writes.
- Proposed edits must never flood the chat transcript with raw SEARCH/REPLACE
  code. While streaming, all `ai-agent-edit` content (from the first edit marker)
  is collapsed behind a single placeholder; once finalized, each proposal renders
  as a compact diff-review pill. Orphan markers (`<<<<`/`====`/`>>>>`) left by a
  malformed/partial block are stripped from the RENDERED message only (fence-aware,
  evidence-gated); stored `ChatMessage.content` is never mutated, so copy stays
  faithful.
- Immediate diff (safe-gated): on answer completion, if the proposals target a
  single existing file AND that file is the active `MarkdownView` (or no Markdown
  note is focused), the plugin opens the in-editor `DiffViewer` automatically,
  once per message (`diffAutoOpened`); it never force-opens a background tab or
  steals a different focused note — those keep the clickable Review-Diff pill.
  This runs only from the generation-complete path, never on history re-render.
- A non-blocking notice warns when a single replacement rewrites a very large
  region (model-independent guard against whole-answer-as-one-REPLACE scope drift).
- There is NO on-disk diff artifact. The previous `00_System/Agent Diffs/` note
  feature and its `editArtifactEnabled` setting were removed in v0.5.0; the
  in-editor `DiffViewer` is the single source of truth. (Pre-existing artifact
  files in users' vaults are left untouched.)
- **Accept-All cursor (v0.14.1)**: after `Accept All`, the cursor is restored to
  the FIRST changed hunk's line (cached when the diff opened), not the end of the
  rewritten region. A whole-file review must not teleport the caret to the bottom
  of the document.
- **Toolbar anchoring (v0.14.1)**: before computing the floating toolbar
  position, the DiffViewer scrolls the first hunk into view and recomputes
  `coordsAtPos` on the next frame, so the Accept/Reject bar anchors near the hunk
  even when it opened off-screen. The screen-top fallback is only used when
  coordinates remain unavailable after the scroll.
- **Review serialization (v0.14.1)**: opening a diff for an edit proposal is
  serialized behind a single in-flight guard. Because the `DiffViewer` is a
  singleton, a second review click cannot re-point it mid-open; concurrent
  review requests are ignored until the current open settles.
- **Derived proposal status (v0.14.1)**: each edit-proposal pill shows a status
  derived at render time from the LIVE file content via the shared
  `findSearchBlock` matcher — never from persisted state:
  - `reviewable` — the SEARCH block still matches the file (or it is a new-file
    proposal); the pill opens the Diff Viewer.
  - `applied` — the SEARCH no longer matches and either the REPLACE block has one
    unambiguous match in the file, or the proposal is a deletion with an empty /
    whitespace-only REPLACE block; the pill is shown as already applied (clicking
    will not re-run a doomed match).
  - `not_found` — neither matches; the pill reports it honestly instead of
    surfacing a confusing "could not find" only after a click.
  This is self-healing across re-render, session reload, and the
  propose→accept→next-turn cycle (no `ChatMessage` schema field is added).
- **Path resolution fallback (v0.14.1)**: `resolveVaultFile` adds a final
  case-insensitive, whitespace-trimmed full-path scan over the vault's Markdown
  files before reporting a file as not found. It does not fall back to basename
  matching, because a same-named note in another folder is a different target.

### 6.1 Edit-Loop State Machine Contract (v0.14.0, demoted to a hint in v0.24.0)

The four-phase loop is an **observable quality hint, not a hard gate** (v0.27.0).
A valid, matchable `ai-agent-edit` proposal is ALWAYS reviewable regardless of
whether the model emitted the `[[PHASE:…]]` markers. The earlier hard gate
suppressed the diff entirely when the markers were missing or mis-ordered, which
made the feature unusable on token-limited and low-instruction-following models
(they would describe an edit, emit a valid SEARCH/REPLACE block, but get no
diff). The contract below still shapes a *conforming* answer's presentation; a
non-conforming answer now renders the diff pills plus a soft, non-blocking hint.

- **Canonical phase markers.** When the agent proposes any `ai-agent-edit`
  block, the response MUST contain the four phases, in order, each introduced by
  a stable sentinel token on its own line:
  - `[[PHASE:ANALYSED]]` — what the agent understood and the concrete gap to close.
  - `[[PHASE:REVIEWED]]` — critique of its own plan *before* editing.
  - `[[PHASE:UPDATED]]` — the `ai-agent-edit` SEARCH/REPLACE block(s).
  - `[[PHASE:REVIEWED]]` — self-check that the edit closes the gap, and a clear
    statement that the edits are **proposed and pending the user's review/Accept
    in the Diff Viewer** (v0.14.1). The agent MUST NOT claim the edits are already
    applied or saved — nothing is written to disk until the user accepts.
  Markers are English and machine-parseable; phase *body* text follows the user's
  language. The sentinel form (`[[PHASE:LABEL]]`) is chosen so it cannot collide
  with note content or model headings and survives the existing thought-block and
  `ai-agent-edit` stripping passes. The first `REVIEWED` precedes `UPDATED`; the
  second follows it.
- **Prompt contract (`getEditLoopContract()`).** A single composable system-prompt
  block gives the fenced SEARCH/REPLACE example and instructs the agent to
  emit the markers. The base keeps only a compact syntax fallback and bars
  direct file edits. The detailed block is anchored as the LAST system
  block (strongest attention) and is appended whenever a turn is likely to produce
  a mutation: the latest message is a Markdown edit request, OR an editable
  line-range selection exists, OR an open Markdown edit target exists, OR the
  prior assistant turn already opened an edit loop (multi-turn edit continuation).
  **Override (v0.23.0):** none of these conditions apply when the latest turn is a
  localized question (a primary-focus selection present and the turn is not a
  Markdown edit request). In that case `shouldSuppressEditAffordances` is true and
  the contract block is NOT appended, regardless of `priorAnswerOpenedEditLoop`.
- **Runtime validator (`context/editLoopContract.ts`).** `validateEditLoop(content)`
  returns `{ ok, missing, hasEdits }`. The contract is required ONLY when
  `hasEdits` is true (the content contains at least one `ai-agent-edit` block). A
  response containing edit blocks but missing or mis-ordering the four phases is
  `ok: false`. A pure Q&A response with no edit blocks is never gated.
- **Soft hint (v0.24.0, replaces the old hard gate).** When `validateEditLoop`
  returns `ok: false` for an edit-bearing response, the diff is STILL reviewable:
  `maybeAutoOpenDiff` proceeds under its normal safe-focus gate, and the render
  path shows the edit pills plus a non-blocking note
  (`.ai-agent-edit-loop-hint`) with an optional **Re-run with review** button.
  There is no longer a blocked banner, no "Override & review anyway" escape
  hatch, and no `editLoopBlocked`/`editLoopOverridden` message state — a valid
  edit is never a dead end on any model.
- **Observable UI.** A conforming response (markers present AND valid) renders each
  phase as a distinct, labeled, collapsible section
  (`.ai-agent-edit-phase[data-phase]`), reusing the thought-block styling
  vocabulary; the inline diff/review pill is anchored inside the `UPDATED`
  section. The contract does not expose private chain-of-thought — the phases are
  deliberate, user-facing work products.

### 6.2 Output-Token Truncation Recovery (v0.27.0)

Token-limited providers (Gemini's `MAX_TOKENS`, OpenAI/Ollama `length`, Claude
`max_tokens`) frequently cut an answer off mid-stream — often inside an
`ai-agent-edit` block, leaving a broken proposal and no diff.

- **Normalized signal.** `StreamChunk` carries `finishReason`
  (`stop | length | tool_calls | content_filter | error`) and a derived
  `truncated` boolean. Each provider adapter's `extractDelta` maps its native
  field: Antigravity `finishReason==="MAX_TOKENS"`, OpenAI/DeepSeek/Ollama
  `finish_reason==="length"`, Claude `message_delta.stop_reason==="max_tokens"`.
  `SAFETY`/`RECITATION`/`content_filter` terminate the stream but are NOT
  treated as truncation (continuing cannot help).
- **Auto-continue.** On a truncated finish the chat layer issues up to **3**
  continuation requests (`buildContinuationPrompt`), each appending the partial
  as an assistant turn + a "resume exactly where you stopped" user turn. When the
  cut happened inside an edit block, the prompt tells the model to finish the
  SEARCH/REPLACE body and close the fence rather than re-open a new block. The
  loop stops on a clean finish, the cap, or a zero-delta round (stuck model).
- **Fence-safe stitch.** Continuations are spliced with longest-overlap
  suffix/prefix de-duplication (minimum overlap `MIN_STITCH_OVERLAP` so a lone
  backtick/newline is never trusted) and a repair pass that collapses a doubled
  ` ```ai-agent-edit ` marker created at the seam.
- **No premature finalization.** A `done && truncated` chunk does NOT flip the
  message out of `isStreaming`; the edit pills and `maybeAutoOpenDiff` fire only
  after truncation is fully resolved (or the cap is hit), never on an in-flight
  partial. If still truncated after the cap, the message persists `truncated`
  and renders a manual **Continue** affordance (`.ai-agent-truncation-continue`);
  reloading an old session never re-triggers auto-continue.

### 6.3 Diff Viewer Robustness (v0.27.0)

- **Focus-gated shortcuts.** The Diff Viewer's keyboard shortcuts
  (Enter=Accept-All, Y/N, Tab/Esc) fire ONLY when focus is inside the diff's own
  CodeMirror editor or its floating toolbar (`shouldHandleDiffShortcut`). The
  previous document-global handler applied edits when the user pressed Enter in
  the chat input while a diff was open. `DiffViewer.show` calls `cmView.focus()`
  on open so a pill-click review (focus in the sidebar) still gets working
  shortcuts.
- **Typed open result.** `DiffViewer.show` returns `{ opened, reason }`
  (`no_changes | editor_not_ready`); callers surface the exact reason as a Notice
  instead of returning silently.
- **Order-independent multi-edit.** Multiple proposals for one file are matched
  against the ORIGINAL text (not the running result) and composed as
  non-overlapping splices, so applying one edit can no longer break another's
  SEARCH. Skipped proposals are reported as either "not found" or "overlapping",
  and a same-target re-entrant Review request coalesces silently instead of
  raising "a diff review is already opening".

## 7. Backend Access Contract

Static metadata such as the model catalogue must not go through MCP; it is
bundled from backend `models.json` at plugin build time. Plugin-local backend
operations should use shared runtime snapshots for read-only status and
`wiki plugin ...` JSON commands for plugin-specific backend logic.

Current local dynamic methods for v0.2.2:

| Method | Backend command |
|---|---|
| `getSourceStatus(path/hash)` | `wiki plugin source status` |
| `ingestPdf(request)` | `wiki plugin source import` → `wiki plugin source register`; accepts file path or Zotero attachment key; passes `--asset-dir` to `register` when the plugin resolves a PDF asset folder (Section 1.1) |
| `rebindSource(args)` | `wiki plugin source rebind` |
| `getPdfContext(args)` | `wiki plugin pdf context` |
| `getPdfRagHits(args)` | `wiki plugin pdf search` |
| `checkBackendVersion()` | `wiki plugin version` |
| `curatorQuery(question, opts)` | `wiki plugin query` |
| `promoteAnswer(args)` | `wiki plugin promote` |

Rules:

- All methods must return `null`/empty gracefully when `incuratorEnabled=false`
  or when the backend command cannot return JSON.
- Plugin-local Incurator calls must use backend JSON commands only. They must
  not discover or call Incurator MCP tools as a fallback.
- The vault-local backend runner applies a command-class resource policy. Normal
  metadata/search/config commands have a 2-minute timeout and 16 MiB combined
  stdout/stderr limit. Long pipeline/import/model/job commands have a 60-minute
  timeout and 64 MiB combined limit. Exceeding either bound fails visibly,
  terminates the subprocess, escalates to a forced kill after a bounded grace
  period, and settles the caller exactly once. Long commands must not inherit
  the normal-command bounds.
- Decode stdout and stderr as independent continuous UTF-8 streams under
  the shared raw byte limit. Bind automatic sidebar evidence fetches to
  the initiating turn's cancellation signal. On Stop or session replacement,
  terminate the owned command and detach the UI from any late response.
  No canceled search may populate trace actions or launch generation.
- Keep independent UTF-8 decoding state per stream and child for MCP
  initialization checks and tool calls, including process restarts.

## 8. Current Rules

- v0.2.2 plugin source-status normalization must treat missing
  `l2_complete`/`l3_complete` fields as `false`.
- The plugin must not maintain `MODEL_OPTIONS` as a cloud-model fallback. Use
  the bundled backend `models.json` catalogue for model controls. MCP
  `get_available_models` is for external agents, not plugin dropdown hydration.
- Plugin settings written in v0.2.0 format (missing `incuratorStatusPolling` etc.) must
  be migrated on load by applying `DEFAULT_SETTINGS` as defaults.
- `SessionData` separated from `PluginSettings` is a v0.2.1 change. Old `data.json`
  files with embedded `chatSessions` must be migrated to `sessions.json` on first load.
The sidechat final answer is generated by the plugin-selected provider/model.
Incurator backend calls provide retrieved context, source status, PDF windows,
or backend synthesis blocks only when the plugin explicitly calls those backend
commands. Provider context must not carry a stale `final_output_language` from a
previous backend query; the latest user message language controls the final
answer language.

PDF crop images are temporary chat context. They may be sent as image parts to
vision-capable models or represented as text fallback for non-vision models, but
chat crop context must not leave durable images under `05_Assets`. Any temporary
crop file used for backend transcription must live under
`<repo>/.cache/vaults/<vault-key>/pdf_crops/` and be removed in a `finally` block.

The Zotero linked attachment root is only the base path for Zotero
`attachments:` linked-attachment records. Normal Zotero storage attachments use
the data directory `storage/<KEY>/...` path and do not require this root.

---

# v0.3.2 Curation-Native Plugin Contract

The sections above (1–8) define the inherited v0.2.2 plugin contract. The
sections below define the plugin payloads and panels for the v0.3.1
curation-native rebuild and the v0.3.2 search/trace dashboard additions. Backend contracts live in
`docs/specs/system_behavior/SYSTEM_BEHAVIOR.md` §15–§20 and
`docs/specs/curator_schema/SCHEMA.md` §11.

## 9. v0.3.2 Local Plugin Commands

The hidden `wiki plugin …` namespace (§1) gains these commands. They return JSON,
call shared backend services, and never go through MCP for same-device flows:

```text
wiki plugin curate plan --workspace-path PATH --json
wiki plugin prompt trace --trace-id ID --json
wiki plugin insight list --workspace-path PATH --json
wiki plugin insight show --insight-id ID --workspace-path PATH --json
wiki plugin insight promote --insight-id ID --workspace-path PATH --json
wiki plugin insight reject --insight-id ID --workspace-path PATH --reason TEXT --json
wiki plugin trace list --workspace-path PATH --limit N --json
wiki plugin trace show --trace-id QTR-... --workspace-path PATH --json
wiki plugin synthesis list --workspace-path PATH --limit N --json
wiki plugin synthesis show --synthesis-id SYN-... --workspace-path PATH --json
wiki plugin models ollama --workspace-path PATH --json
wiki plugin models pull --model ID --json
wiki plugin correction propose --node-id ID --correction TEXT --previous TEXT --workspace-path PATH --json
wiki plugin git status --json
wiki plugin git log --limit N --json
wiki plugin git diff --stat --json
wiki plugin git history --file-path PATH --query TEXT --limit N --json
wiki plugin git push --json
wiki plugin git commit --message TEXT --json
```

`wiki plugin models ollama` returns
`{ ok, host, ram_gb, models: [{ id, label, vram_gb, supports_vision, installed,
fits_ram }] }` — the `data/models.json` Ollama catalogue merged with live
`ollama list` (`installed`) and a `vram_gb <= detected RAM` (`fits_ram`) flag.
`wiki plugin models pull --model ID` runs `ollama pull ID` and returns
`{ ok, model, error? }`. The dashboard LLM Provider card uses these to recommend
models, badge install/RAM status, and offer a one-click **Pull**.

Client method mapping (`plugin/src/agent/incuratorClient.ts`):

| Method | Backend command |
|---|---|
| `getCuratePlan(workspacePath)` | `wiki plugin curate plan` |
| `getPromptTrace(traceId)` | `wiki plugin prompt trace` |
| `listInsightCandidates(workspacePath)` | `wiki plugin insight list` |
| `getInsightCandidate(insightId, workspacePath)` | `wiki plugin insight show` |
| `promoteInsight(insightId, workspacePath)` | `wiki plugin insight promote` |
| `rejectInsight(insightId, workspacePath, reason)` | `wiki plugin insight reject` |
| `listQueryTraces(workspacePath, limit)` | `wiki plugin trace list` |
| `getQueryTrace(traceId, workspacePath)` | `wiki plugin trace show` |
| `listSynthesisNodes(workspacePath, limit)` | `wiki plugin synthesis list` |
| `getSynthesisAudit(synthesisId, workspacePath)` | `wiki plugin synthesis show` |
| `proposeCorrection(nodeId, correction, previous, workspacePath)` | `wiki plugin correction propose` |
| `getGitStatus()` | `wiki plugin git status` |
| `getGitLog(limit)` | `wiki plugin git log` |
| `getGitDiffStat()` | `wiki plugin git diff --stat` |
| `getGitHistory(filePath, queryText, limit)` | `wiki plugin git history` |
| `pushGitChanges()` | `wiki plugin git push` |
| `commitGitChanges(message)` | `wiki plugin git commit` |

Rules:

- These methods return `null`/empty gracefully when `incuratorEnabled=false` or
  when the backend cannot return JSON, like all other plugin-local methods (§7).
- `promoteInsight` requires explicit user confirmation before it is called, the
  same rule as `promoteAnswer` (§5.2). It writes only to `02_Wiki/` backend-side.
- Plugin-local Incurator calls must use backend JSON commands only; they must not
  discover or call Incurator MCP tools as a fallback.

### 9.1 Git Plugin Commands

Git operations use the local `git` binary via backend JSON commands. There is
**no** GitHub CLI (`gh`) dependency and the plugin stores no GitHub tokens;
HTTPS-push authentication, if used, is handled by the user's git credential
helper outside the plugin.

`wiki plugin git status --json` returns a structured repository state:

```typescript
interface GitStatusResult {
  ok: boolean;
  repo: {
    is_repo: boolean;
    root: string;
    branch?: string;
    upstream?: string;
    ahead?: number;
    behind?: number;
    remote_url?: string;
  };
  working_tree?: {
    clean: boolean;
    staged: number;
    unstaged: number;
    untracked: number;
    conflicted: number;
  };
  warnings?: string[];
  error?: string;
  message?: string;
}
```

`wiki plugin git history` accepts an active Markdown file path and optional
selected text. It must reject paths outside the vault root. With selected text it
uses a short normalized excerpt for exact pickaxe-style lookup first; if no exact
match exists it falls back to recent file history and marks the result as
`exact_match: false`. Returned patches/snippets are capped.

`wiki plugin git push` must refuse unsafe pushes: not a git repository, missing
upstream/remote, conflicted working tree, branch behind or diverged from
upstream, or missing `git`. It must not merge, rebase, or create commits
implicitly. This supports vaults that already create commits through scheduled
jobs. `wiki plugin git commit` is a guarded explicit fallback only; if used, it
stages files according to `.gitignore` and must not add ignored files.

Sidechat must call these backend commands through `IncuratorClient` for explicit
status, push, and selected-text/file-history requests. It must not depend on
provider-native shell/tool behavior to guess Git commands.

## 10. v0.3.2 Query Result And Trace Payloads

`wiki plugin query` (§5.1) returns the curation-native fields additively. `CuratorQueryResult`
gains:

```typescript
interface CuratorQueryResult {
  // ... fields from §5.1: ok, answer, question, input_language, english_query,
  // final_output_language, trace, error ...
  route?: "auto" | "local" | "global" | "explore" | "source-section";
  trace_id?: string;              // QTR-<UUID8>
  pack_id?: string | null;        // PACK-<UUID8> for ContextService-backed routes
  snapshot?: Record<string, unknown> | null;
  budget?: Record<string, unknown> | null;
  prompt_trace_ids?: string[];    // PTR-<UUID8>
  source_span_ids?: string[];     // SPAN-<UUID8>
  community_report_ids?: string[];// REP-<UUID8>
  memory_path_ids?: string[];     // MPATH-<UUID8>
  insight_candidate_ids?: string[];// INS-<UUID8>
  warnings?: string[];
}
```

On `ok=false` provider results, these additive fields remain populated whenever
the ContextService/QTR already selected them. MCP compaction and plugin
normalization must not discard top-level `prompt_trace_ids`, `warnings`, or the
failure reason. Sources & Trace renders the concise `error` alongside the
retained trace instead of treating the request as an empty successful answer.

New trace and evidence interfaces (`plugin/src/types.ts`):

```typescript
interface IncuratorPromptTrace {
  traceId: string;        // PTR-<UUID8>
  promptId: string;
  promptVersion: string;
  family: string;
  validatorStatus: "ok" | "repaired" | "failed" | "pending";
  validatorErrors: string[];
  modelProvider?: string;
  modelName?: string;
}

interface IncuratorEvidenceTrace {
  route: string;
  traceId: string;             // QTR-<UUID8>
  promptTraceIds: string[];
  sourceSpanIds: string[];
  communityReportIds: string[];
  memoryPathIds: string[];
  insightCandidateIds: string[];
}

interface IncuratorCuratePlan {
  planId: string;              // PLAN-<UUID8>
  workspaceId: string;
  curateSpecHash: string;
  route: string;
  promptProfile: string;
  selectedSources: string[];
  excludedSources: { path: string; reason: string }[];
  allowedModes: string[];
  knownGaps: string[];
  validationErrors: string[];
}

interface IncuratorInsightCandidate {
  id: string;                  // INS-<UUID8>
  classification: "correction" | "contradiction" | "derived_insight"
    | "style_only" | "promotion_request" | "ambiguous";
  statement: string;
  status: "pending" | "accepted" | "rejected" | "promoted" | "needs_review";
  affectedNodeIds: string[];
  confidence: number;
}
```

## 11. v0.3.1 Trace Panel Rendering

The chat "Sources & Trace" panel (`plugin/src/ui/incuratorQueryTrace.ts`) renders,
when the fields are present:

- a **route badge** (`auto`/`local`/`global`/`explore`/`source-section`);
- the active workspace and `curate.yml` spec hash;
- **source spans** cited by the answer (id + preview, grouped by source);
- **community reports** used (id + title);
- **prompt trace links** (prompt id/version + validator status), each opening the
  full `IncuratorPromptTrace` via `getPromptTrace`;
- a **memory-path summary** for explore answers (the hop chain);
- **insight candidates** with their classification and a promote action that calls
  `promoteInsight` after explicit user confirmation.
- a **Save to 02_Wiki** action, when the caller provides an `onPromote` callback,
  bound to the answer's own trace and `source_span_ids`.

Rules:

- The panel must degrade gracefully: missing curation-native fields render nothing rather
  than erroring, so an older/partial backend response still shows the v0.2.2 trace.
- Insight-candidate promotion and any backprop action are explicit user actions;
  the panel must not auto-promote or auto-patch.
- Promoting a historical answer must use that answer's embedded trace. If the
  trace has no explicit question, the chat sidebar falls back to the user message
  immediately preceding that answer rather than the newest user message globally.
- Historical trace panels may keep locator navigation and Save to 02_Wiki
  promotion available, but mutating context-pack controls (expand, verify,
  refetch, feedback) must render only for the latest active answer so old panels
  cannot mutate the live query state.
- The curation panel surfaces `IncuratorCuratePlan.validationErrors` and
  `excludedSources` so the user sees why sources were dropped, rather than the
  plugin silently inventing workspace scope (the §5.1 no-arbitrary-workspace rule
  is retained).

## 12. v0.3.2 Dashboard Trace And Insight Click-To-Use

The Dashboard gains first-class Trace and Insights surfaces. These surfaces are
read-only by default and mutate durable backend state only through explicit hidden
backend commands.

### 12.1 Query Trace Commands

```ts
type QueryTraceSummary = {
  traceId: string;          // QTR-<UUID8>
  workspaceId: string;
  route: "local" | "global" | "explore" | "source-section";
  warnings: string[];
  createdAt: string;
  latencyMs?: number;
};

type TraceListResult = {
  ok: boolean;
  traces: QueryTraceSummary[];
  error?: string;
};

type QueryTraceDetail = {
  ok: boolean;
  traceId: string;
  workspaceId: string;
  route: "local" | "global" | "explore" | "source-section";
  routeReason: string;
  sourceSpanIds: string[];
  communityReportIds: string[];
  synthesisNodeIds: string[];
  memoryPathIds: string[];
  promptTraceIds: string[];
  insightCandidateIds: string[];
  retrievalTrace?: {
    expansions?: unknown[];
    ftsCandidates?: unknown[];
    vectorCandidates?: unknown[];
    rrf?: unknown[];
    rerank?: unknown[];
    degraded?: string[];
  };
  warnings: string[];
  latencyMs?: number;
  createdAt: string;
  error?: string;
};
```

`wiki plugin trace list` returns `TraceListResult` for the currently open
Obsidian vault because the plugin backend runner executes with the vault root as
its working directory. `wiki plugin trace show` returns `QueryTraceDetail`.
Dashboard Trace UI is vault-local, not tied to `01_Workspaces/` directories;
external workspace folders are backend/domain concepts and must not be inferred
by the plugin dashboard. Trace rows may be partial when only prompt-run joins
exist, but the plugin must render partial rows rather than failing.

### 12.2 Synthesis Audit Commands

```ts
type SynthesisSummary = {
  id: string;                 // SYN-<UUID8>
  title: string;
  confidence: number;
  sourceSpanIds: string[];
  communityReportIds: string[];
  promptRunId?: string;
  updatedAt: string;
};

type SynthesisListResult = {
  ok: boolean;
  synthesis: SynthesisSummary[];
  error?: string;
};

type SynthesisAuditReport = {
  ok: boolean;
  kind: "synthesis" | "report" | "answer";
  id: string;
  synthesis?: {
    id: string;
    title: string;
    statement: string;
    confidence: number;
    sourceSpanIds: string[];
    communityReportIds: string[];
    promptRunId?: string;
  };
  communityReports: unknown[];
  entities: unknown[];
  relations: unknown[];
  knowledgeUnits: unknown[];
  sourceSpans: unknown[];
  promptRuns: IncuratorPromptTrace[];
  queryTrace?: QueryTraceDetail;
  dependencyWarnings: string[];
  warnings: string[];
  error?: string;
};
```

`wiki plugin synthesis list` returns recent L4 synthesis nodes for the currently
open vault. `wiki plugin synthesis show` returns the read-only L4→L1 audit chain
for one `SYN-` id. The plugin must not attempt to compute this chain itself from
SQLite; it must render the backend JSON and degrade gracefully if only partial
evidence is available.

### 12.3 Insight Detail And Review Commands

`wiki plugin insight list` returns candidates for the currently open Obsidian
vault. `wiki plugin insight show` returns the current insight-candidate fields
plus:

- `evidence`
- `sourceEventId`
- `promptRunId`
- `createdAt`
- `updatedAt`

`wiki plugin insight reject` marks a candidate rejected with a reason. `wiki
plugin insight promote` remains the only promotion path and writes only to
`02_Wiki/` after explicit user confirmation.

### 12.3 Correction Proposal Command

`wiki plugin correction propose` accepts `node_id`, correction text, optional
previous text, and workspace path. It calls the backend correction classifier and
returns the classification, recommended action, any created insight candidate id,
and whether human review is required. The plugin must never overwrite generated
nodes directly.

### 12.4 Safety And Boundary Rules

- Dashboard Trace and Insights tabs call hidden local `wiki plugin ... --json`
  commands via the plugin's vault-local backend command runner, not MCP tools and
  not `01_Workspaces/` paths.
- Dashboard Trace and Insights tabs must use a list/detail flow: list commands
  render summaries, and selecting a row loads the backend detail payload before
  exposing follow-up actions such as promote/reject.
- Runtime snapshots remain backend-owned local read models. The plugin reads
  them but never writes them, and it must let the local backend refresh them
  before treating dashboard status or source rows as current.
- Runtime snapshots can contain machine-local absolute paths because they live
  only in the current device's repo cache.
- Dashboard must not edit repo-cache `state.sqlite`, `.curator/Collections/`,
  `03_Notes/`, `04_Resources/`, or `06_Archives` directly.
- Prompt trace UI does not expose raw prompt input/output bodies by default in
  v0.3.2; ids, hashes, model, route, validator status, evidence ids, and warnings
  are sufficient.

## 13. In-line Copilot Quick Query (v0.4.0)

**Evidence reuse and follow-ups (v0.82.11).** Resolve links in the question
and selection first. Restrict incidental discovery to a bounded local section
or paragraph of a uniquely anchored selection. Keep the full note available
for explicit heading lookup. Center long unheaded context on the selection.
A single source span can serve multiple identical references on the same PDF
page. Preserve labels, provenance, suffixes and clipping state. Allocate
the last three exchanges newest first within 4,000 characters and the overall
prompt budget. Emit the retained exchanges in chronological order.

The plugin provides a drag-to-select quick query surface ("In-line Copilot") for
one-off questions about a selected passage. It is gated by
`PluginSettings.quickQueryEnabled` (default `true`).

### 13.1 Trigger And Surface

- On a non-empty text selection anywhere in the workspace (Markdown editor,
  reading view, or PDF), the plugin shows exactly one floating trigger button next
  to the selection. No toolbar or multi-button cluster is rendered.
- Activating the button — or invoking the `quick-query-selection` command
  (default hotkey `Cmd+Shift+K`) while text is selected — opens one persistent
  popover containing only a free-text query input and a submit control. No
  preset/quick-action buttons are present.
- Multiple quick-query popovers may coexist. Opening a new quick query for a new
  selection must not remove existing popovers; each popover owns its own
  selected passage, answer, title/minimized state, drag position, and follow-up
  memory.
- Once spawned, the popover is detached from selection scroll tracking. It is
  positioned once near the selection, then remains fixed relative to its owner
  window unless the user drags the header.
- The header title updates to the latest submitted question. A minimize control
  collapses the body while preserving the answer, input, and follow-up state.
- Selections made inside the plugin's own button/popover must not re-trigger the
  surface.

### 13.2 Context And Follow-ups

- The selected passage is always supplied as the current turn's
  `<primary_focus_selection>`.
- The plugin should refresh active Obsidian context before each quick-query
  request and may include the active Markdown/PDF page, nearby PDF window pages,
  and available Markdown/PDF outline as background context. Background context
  must be marked as supplementary and must not override the selected passage.
- If the selected PDF passage is a pointer with an explicit page locator (for
  example `Section 11.1.2, p281`) or a bare numbered object (for example
  `(3.5)`) and the Incurator PDF viewer is open, quick query may fetch distant
  candidate pages on demand even when they are outside the nearby page window.
  The fetch path must match sidechat: try backend PDF context first using the
  richest available portable identity (`source_id`, file hash, vault relpath, or
  Zotero attachment key; a local absolute path is only a per-device call hint),
  then fall back to the open PDF.js viewer. To keep the popover responsive, the
  resolver must use exact ToC section matches before wider chapter fallbacks,
  fetch outline candidates in small batches, and stop as soon as the referenced
  target is found. The fetched target text is supplied in
  `<resolved_cross_references>` and must remain higher priority than generic
  current-page background.
- Follow-up questions asked in the same popover may include a short in-memory
  trace of prior quick-query turns from that popover only. Coexisting popovers
  must not share this trace. These turns are ephemeral and are not the
  chat-sidebar session history.
- Quick query must not run workspace-wide `wiki plugin query` merely because
  background context is present; it answers from the selected passage plus
  current page/outline background.

### 13.3 Answer Rendering

- On submit, the input row is hidden while the model answer streams; the chat
  bubble layout is not used. After the answer completes, a compact follow-up
  input may return in the same popover.
- The answer streams as plain text while generating and is rendered as Markdown
  (math/LaTeX included) once the stream completes. Provider thinking/status
  scaffolding (`<thinking>`, `<think>`, `<thought>` blocks) is stripped from the
  displayed answer.
- CLI providers may emit progress on stderr. Antigravity `agy` stderr lines that
  are recognizable as progress/status must stay in the thinking/status block. If
  `agy` exits successfully with empty stdout and stderr contains non-status
  answer text, that text is recovered as the assistant answer rather than
  leaving the UI on `Thinking...` or producing an empty message.
- The answer container keeps text selectable/copyable and is size-capped
  (`max-height`/`max-width`) with internal scrolling for long answers.
- Rendered assistant links that parse as page/section targets (`#page=N`,
  `p.N`, `#section=A4.2`, `Section A4.2`, or `§A4.2`) should navigate the open
  Incurator PDF viewer to the resolved page. Section targets resolve through the
  active PDF outline. Printed page targets (`p.N` / `page N`) resolve through
  the PDF's native PageLabels array when available; explicit `#page=N` targets
  remain physical page numbers. Links that do not parse as page/section targets
  retain normal Obsidian/Markdown behavior.

### 13.4 Ephemerality And Boundaries

- The popover is a temporary session-local surface. Closing it (close button or
  `Escape`) discards that popover's exchange. Outside clicks must not close an
  open popover; they may only dismiss the floating trigger button. It must never
  be written into `SessionData` or the chat sidebar history and must not persist
  across Obsidian restarts.
- The query is issued through the standard `LLMClient` using the active
  provider/model. No prior chat-sidebar turns are appended.
- An in-flight quick query is aborted when its popover is dismissed.

### 13.5 Tool Isolation & Shared Prompt Registry (v0.19.0)

The popover is a read-only reading assistant. It MUST NOT be able to run scripts,
create files, or traverse the filesystem.

- **Tool policy on the wire.** `LLMClient.streamChat(messages, onChunk, opts?)`
  accepts an optional `{ toolPolicy }`. The default is `"auto"`
  (the chat sidebar's behavior, unchanged). The single decision helper
  `shouldInjectMcpTools(toolPolicy, hasMcpManager, useCli)` governs MCP
  injection: it returns `false` whenever the policy is not `"auto"`, when the
  provider routes through a CLI, or when no MCP manager is present. When MCP
  injection is refused the request body carries **no** MCP entries and
  `mcpManager.getAllTools()` is never invoked on that path. The
  non-streaming `complete()` path already injects no tools.
  **v0.41.0 amendment**: the policy union is now
  `"auto" | "none" | "local-only"`, and the popover moved from `"none"` to
  `"local-only"`. `shouldInjectMcpTools` returns `false` for both `"none"` and
  `"local-only"`, so the popover's zero-MCP guarantee is unchanged **for the
  providers whose tools the plugin injects** (see the v0.77.0 amendment below —
  it does NOT hold for a CLI provider, which loads its own registry); the new
  value additionally admits the plugin-executed local PDF reader defined in
  §13.7. Every consumer of `ToolPolicy` MUST handle the union exhaustively
  (a `never`-typed default), so adding a future value is a compile error
  rather than a silent grant.
- **Shared prompt registry (`src/context/promptRegistry.ts`).** Security-critical
  prompt blocks are defined once and consumed by both surfaces so they cannot
  drift:
  - `SurfaceProfile` = `{ surface: "sidechat" | "popover", toolPolicy, allowEdits }`,
    with exported `SIDECHAT_PROFILE` (`auto` / edits-on) and `POPOVER_PROFILE`
    (`local-only` since v0.41.0, previously `none` / edits-off).
  - **v0.77.0 amendment — the prompt states what the PROVIDER gives, not what the
    policy intends.** `ToolPolicy` says what the plugin means to hand out; that is
    not the same as what the model ends up holding, and until v0.77.0 the popover
    prompt stated the intent as fact, wrongly in two directions at once:
    - It promised a page reader. `shouldInjectLocalTools` returns `false`
      whenever `useCli` is true — for EVERY policy — and every provider except
      ollama and deepseek routes through a CLI. On those surfaces the tool was
      never there.
    - It declared "NO MCP tools". True for API providers, where the plugin
      decides injection. FALSE for `agy`, which loads its own registry:
      `syncAgyMcpConfig()` runs unconditionally in the antigravity branch and the
      ephemeral flag only empties `--add-dir`.

    A model promised an absent tool reaches for the nearest substitute, and the
    nearest substitute was a URL reader outside the allow-list — auto-denied,
    turn empty, while the answer sat in the open document. Reported 2026-08-31.

    `SurfaceToolReality` = `"plugin-injected" | "cli-registry"` now selects the
    wording, resolved by one function that mirrors `shouldUseCli` and lives beside
    the text it governs. It is a REQUIRED parameter on both `boundaryConstraints`
    and `RecencyAnchorOptions`, so a missed call site is a compile error rather
    than a prompt that quietly lies. The popover emits the full boundary once,
    in the final pinned anchor. Its brief system role identifies a read-only
    reading task even before untrusted document content is attached.

    The popover's zero-MCP guarantee therefore holds for API providers and does
    NOT hold for CLI providers. Documenting that is the contract; there is no
    per-invocation way to scope an agy spawn's MCP registry (verified by static
    inspection: no `--mcp-config` flag exists, and the registry is one global file
    every invocation reads at startup).

  - **v0.77.0 — pointer instruction is chosen by document kind.**
    Both `contextPriorityInstruction` and `buildRecencyAnchor` take the
    pointer kind, provider tool reality and automatic knowledge state. Reserve
    PDF rules for PDF material. On Markdown turns use `resolved_wikilinks`.
    Omit workspace-note guidance when automatic knowledge is off. The
    popover names pins, follow-ups and vault evidence only when present.
    The final anchor always preserves focus, surface scope and edit policy.

  - **v0.77.0 — a note's `[[link]]` is a pointer, and is resolved before the
    turn.** `wikilinkResolver.ts` follows plain, aliased, sectioned, same-note
    (`[[#Heading]]`) and embedded forms, skips non-prose targets (an image read as
    text puts its bytes in the prompt), delivers the named section rather than the
    whole note, and is bounded at 4 links x 2,400 chars. Both surfaces MUST call
    it: a resolver nobody calls fixes nothing, and this repo shipped that shape in
    v0.75.0. An unresolvable link is dropped, never raised — a failed pointer must
    not cost the turn.

  - **v0.77.0 — one turn budget, and the selection is pinned.** Optional blocks
    used to carry independent caps that nothing summed, which measured a
    102-character selection inside a 53,032-character turn. `fitTurnBudget` fits
    them against one ceiling in priority order — what the reader highlighted, what
    they pointed at, the document around it, what the vault volunteered — with the
    selection, the question and the invariants pinned. Dropped blocks MUST be
    named at the first omission so the final anchor still comes last.
    Omit instructions for optional blocks the budget fully removed.

  - **v0.77.0 — truncation cuts from the middle, not the end.** The assembled
    system prompt is built with its attention-critical material last, so a
    head-keeping slice removed exactly what was placed there to survive attention
    decay. `truncateSystemPrompt` keeps both ends. Individual file contexts still
    cut from the head, where losing one document's tail is the lesser harm.

  - `boundaryConstraints(profile, reality, pointers)` — the canonical filesystem/tool boundary text.
    For `toolPolicy: "none"` it declares zero tools and zero filesystem access;
    for `"local-only"` it forbids filesystem, shell and MCP use and permits
    only available local PDF readers on supported turns (§13.7). For `"auto"`
    it limits access to the allowed roots (vault, configured Zotero folder,
    Zotero library). The popover MUST source the boundary from this function
    without a second copy in its system prompt.
    This text is **documentation of** the boundary, not the enforcement of it:
    per §13.7 the enforcement is behavioral and independently tested.

    It also carries no universal suffix. v0.53.2 appended one to every profile
    telling the model to ignore injected IDE metadata; v0.54.1 removed it once
    both CLI spawn sites scrubbed `ANTIGRAVITY_*` (see below), because the
    metadata no longer reaches the model. A rule appended to every surface
    regardless of profile is by construction wrong for most of them, and
    naming the exact strings to ignore primes the behaviour it forbids.

- **CLI spawns MUST NOT inherit the host IDE's `ANTIGRAVITY_*` variables
  (v0.54.1).** When Incurator runs inside the Antigravity IDE, the host exports
  `ANTIGRAVITY_*` pointing at its local daemon. A spawned `agy` that inherits
  them reconnects to that daemon and answers from the IDE's active-tab state
  instead of the prompt it was given. **Both** spawn paths must scrub the
  prefix before building the child environment — the plugin's
  `LLMClient.getAugmentedEnv` and the backend's `curator/llm.py`
  `_repo_temp_env`. Scrubbing one and not the other leaves the hijack live on
  the unscrubbed path, which is what shipped between v0.53.2 and v0.54.1.

  The scrub MUST run **before** caller-supplied overrides are applied, never
  after, so that a caller which deliberately sets an `ANTIGRAVITY_*` value still
  gets it. **No caller sets a `*_TRUST_WORKSPACE` any more** — the backend's
  `AntigravityCliClient` did until v0.76.0, which is the case this ordering rule
  was originally written for. The ordering still holds for any other deliberate
  `ANTIGRAVITY_*` override.

  **The two spawn sites now have the same containment (v0.76.0).** They still
  have different triggers, and the table records that:

  | | §13.6 (plugin) | here (backend) |
  |---|---|---|
  | Spawner | `LLMClient.buildCliCommand`, for the popover/sidechat surfaces | `curator/llm.py` CLI clients, for the ingest/synthesis pipeline |
  | Trigger | a chat turn, over content the user may not have read | a `wiki` command the user ran on their own vault |
  | Containment | OS sandbox; agy REFUSED if it cannot be OS-sandboxed | **the same** — `llm.os_sandbox_prefix`, raising `SandboxUnavailableError` rather than spawning uncontained |
  | `*_TRUST_WORKSPACE` | **REMOVED** — see §13.6 | **REMOVED** (v0.76.0) |
  | `--sandbox` | PASSED — it does not contain agy, it stops `-p` mode halting at a permission prompt | **the same** (v0.76.0) |
  | Writable CLI state dirs | only the running provider's (`~/.gemini` + `~/.antigravity` for agy) | **the same** (v0.76.0) |

  `--sandbox` and `*_TRUST_WORKSPACE` are not interchangeable and MUST NOT be
  traded for one another. The first stops agy halting at a permission prompt it
  cannot display under `--print`; the second asks it to skip its own guardrails
  outright. The backend historically had the second and not the first, so
  removing `*_TRUST_WORKSPACE` alone would have put it in a configuration neither
  surface has ever run — a 900 s stall on every ingest call. Both sites now pass
  `--sandbox` and neither sets a trust variable.

  Per-provider scoping of the writable state directories is required at both
  sites, for the reason v0.25.5 gave: a contained CLI granted every provider's
  directory can overwrite the auth state of CLIs it does not run. An unrecognised
  provider MUST be granted none of them; defaulting to all of them is the bug.

  Both spawn `agy` over material the user has not necessarily read — the backend
  runs it across *ingested source documents* — so the trigger difference never
  justified the containment difference. It survived only because the read
  permission was broken and the exposure was therefore latent; v0.56.1 fixed the
  permission and left the gap. The removal in §13.6 MUST NOT be read as
  permission to reintroduce `*_TRUST_WORKSPACE` at either site. The backend's
  own trust model is in `SYSTEM_BEHAVIOR.md` §26.8.
  - `buildRecencyAnchor(profile, options)` — a `<critical_invariants>`
    block appended LAST in the payload (recency-effect position) that re-asserts:
    answer only about `<primary_focus_selection>` (deferring to the existing
    pointer / `<resolved_cross_references>` rule), the read-only edit ban for
    surfaces with `allowEdits: false`, and the surface boundary. The chat sidebar
    appends this to the latest user turn and the popover appends it after the
    question. This fixes long-session attention decay where a localized
    `Cmd+Shift+L` selection was overridden by earlier whole-document tasks.

### 13.6 CLI Tool-Scope Sandbox (v0.23.0)

**Developer instructions.** The plugin runs under `<repo>/.cache/cli`.
Exclude regular instruction files from that repository root only, after
verifying the resolved cache location and keeping the vault separate.
Antigravity auto-discovers AGENTS.md and GEMINI.md even without tool calls.
Hide those exact files via Seatbelt literal read denies or read-only Linux
binds of `/dev/null`. Claude Code uses per-launch `claudeMdExcludes` for
CLAUDE.md and AGENTS.md. Omit absent files and symlinks. Keep global
preferences, user vault rules, and existing write grants unchanged.

**Native CLI answer streams.** Codex assistant items have independent IDs;
completed messages must not be sliced by the length of an earlier item. Repeated
snapshots of the same item are deduplicated. The last-message output file is
reconciled with the last item so an edit proposal is emitted intact exactly once.
Non-answer JSON events are never used as fallback answer prose. Diff auto-open
compares the resolved vault-relative target with the active note.

Antigravity chat and completion use `--input-format stream-json` and
`--output-format stream-json` (verified on agy 1.2.11). Send one UTF-8
newline-terminated `{"event":"user","message":{"content":"…"}}` on stdin,
then EOF. Encode the full request as a single JSON string including embedded
newlines. Omit `-p` so long document context stays out of argv. Disable slash
command expansion and retain the CLI sandbox, OS containment and timeout.
Use native response deltas and tool status events. A timeout or failed result retains any
already-visible answer and reports the incomplete turn; it is never treated as a
completed answer or automatically retried. Completion callers reject incomplete
results. Each agy invocation monitors its own temporary CLI diagnostic log for
an explicit runtime `RESOURCE_EXHAUSTED` / `Individual quota reached` failure.
That provider-reported refusal stops the invocation promptly instead of waiting through
the CLI's exponential retries. Answer text and generic 429/capacity mentions
cannot trigger this log guard. Native-stream stderr is diagnostic text, not a
quota verdict: bare 429/quota substrings cannot kill an answer or override a
successful native result. Errors attribute the provider's report without
asserting actual account depletion; empty output does not imply quota failure.
The same rule excludes quoted login/authentication phrases from native failure
detection. agy requires a valid final SUCCESS result, even on exit 0; missing or
malformed results preserve visible text but cannot complete an edit. Explicit
caller cancellation disposes the log watcher and precedes unsettled diagnostics.
Timeout detection matches complete native agy diagnostic lines only on agy
invocations; ordinary quoted timeout prose is not a failed turn.
Watchers and temporary logs are removed on every
terminal path. The invocation prioritizes supplied context. Sidechat permits
native reads of requested documents and attached images and permits MCP
research under the supplied knowledge policy. Ephemeral prompts restrict
answers to supplied context and attached images. Both forbid shell use, file
writes and transcript recovery. This instruction does not claim to remove native tools:
the existing narrow permission grants and OS containment remain enforced.
The invocation policy preserves each caller's response format: Sidechat follows
its edit-proposal contract, while inline replacements and JSON completions keep
their supplied formats. The runtime log poll uses Node timers in the Electron
renderer so unreferenced timer cleanup does not depend on browser timer handles.

§13.5 closed the HTTP/MCP-injection path, but **CLI providers were uncontrolled**:
`toolPolicy` never reached `buildCliCommand`, so a CLI-backed popover/sidechat
inherited the CLI agent's NATIVE tools (agy ran `--dangerously-skip-permissions`,
the `find_mvg_text.py`-style exploit). This section governs the CLI path.

- **`toolPolicy` threads into the CLI builder.** `streamChat`/`complete` pass
  `toolPolicy` through `streamChatViaCli`/`completeViaCli` into `buildCliCommand`.
  The popover's CLI calls run with `toolPolicy: "none"`.
- **Per-provider tool control (verified flags; NEVER a blanket permission-skip):**
  - **agy** — its own `--sandbox` is INEFFECTIVE (it still creates files) and it
    has no tool-disable flag. `--dangerously-skip-permissions` + `*_TRUST_WORKSPACE`
    are REMOVED. Containment is the OS sandbox (below); agy is REFUSED if it cannot
    be OS-sandboxed. Antigravity CLI 1.1.3+ soft-denies a tool that would require
    an interactive confirmation during `-p`/headless execution. Before launching
    agy, the plugin MUST atomically merge its required rules into
    `permissions.allow` in the CLI-owned
    `~/.gemini/antigravity-cli/settings.json`: the read rule `read_file(*)`
    and the scoped spawn rule `command(wiki)`.
    **Rule syntax is load-bearing (v0.53.1).** Antigravity validates that list,
    silently prunes entries it does not recognise, and deletes an emptied
    `permissions` object outright. The `$`-wrapped form `$read_file$()` shipped
    from the rule's introduction until v0.53.1 is NOT recognised, so the grant
    survived zero CLI invocations and every headless tool call was auto-denied
    ("jetski: no output produced"). Measured: `read_file()` and `command(wiki)`
    survive; `$read_file$()`, `$command$()`, and `run_shell_command()` are
    pruned.

    **Surviving is not granting (v0.56.1).** v0.53.1 fixed the shape and
    verified persistence, and the bug outlived that fix by three releases:
    `read_file()` sits in the file indefinitely and authorizes nothing.
    Re-measured against agy 1.1.13 by writing each rule and then asking the
    model to read a real PNG — `read_file(*)` reads the file, while
    `read_file(/tmp/exact.png)`, `read_file(/tmp/*)`, and `read_file()` are all
    auto-denied. **For reads, only the wildcard is honoured: a path-scoped rule
    is not a narrower grant, it is no grant.** `command(wiki)` was measured the
    same way and does work scoped, so the narrow command grant stays and only
    the read rule is forced wide by the CLI's parser.

    **`mcp(*)` is required too, and it is wildcard-only for the same reason
    (v0.71.0).** Calling any MCP tool needs its own `mcp` permission. Measured
    against agy 1.1.22 with the server correctly registered and the model asked
    to call `fetch_url`: `mcp(incurator_fetch)` auto-denied, `mcp(fetch_url)`
    auto-denied, `mcp(*)` ran the call and returned a live value. So `mcp` joins
    `read_file` on the wildcard-only side, and `command` remains the lone rule
    that works scoped. Until this rule existed, **every** MCP tool was denied in
    headless mode — including the whole curator surface that `command(wiki)`
    exists to spawn.

    **`mcp(*)` is a class-wide wildcard, and the spec MUST NOT describe it as
    scoped.** Exactly as with `read_file(*)`, the wildcard covers the whole
    permission class: it authorises calls into every server in agy's registry,
    including servers the user registered themselves — which the merge behaviour
    below deliberately preserves. It stays narrower than the CLI's blanket
    permission-skip flag, which this codebase refuses (that approves every tool
    class including the shell, while this approves no class but MCP), and the
    scoped forms grant nothing, so there is no narrower option that works.

    **The permission is useless unless the server is registered where the CLI
    reads it (v0.71.0).** `~/.gemini/settings.json` is NOT that place. The plugin
    wrote only there and the backend wrote there plus
    `~/.gemini/antigravity/mcp_config.json`; the CLI's own registry, the one
    `agy mcp add` writes and `agy mcp list` reads, is
    `~/.gemini/config/mcp_config.json`, and it was empty. Both writers MUST
    register there. **Neither merging nor replacing is correct on its own**:
    replacing wholesale deletes servers the user registered with `agy mcp add`,
    while merging leaves a server the user DELETED or disabled in the plugin
    registered and callable indefinitely, `env` credentials included. So the
    writer MUST record the server names it manages and, on each sync, remove
    exactly those it no longer has — pruning its own retirements and nothing
    else. The plugin keeps that list in
    `~/.gemini/incurator/managed_mcp_servers.json`; losing it costs a future
    prune, never a wrong deletion. This was the
    root cause behind three consecutive permission fixes that granted nothing:
    the grants were fine, nothing was ever registered where the CLI looked.

    A test MUST pin the rule *format*, and pinning the format is still not
    enough on its own — asserting a string was written is what let v0.48.4 ship
    undetected, and asserting the string persists is what let v0.53.1 ship the
    same defect. The authorizing effect has to be measured against the CLI.

    **Retired rules MUST be removed on upgrade.** A form this function shipped
    and has since measured to be inert (`read_file()`, `$read_file$()`) is
    dropped rather than left beside its replacement, where a dead grant reads as
    configured access. Only the function's own retired output is removed; rules
    the user or another tool added are preserved untouched.
    `command(wiki)` exists because spawning the configured MCP server is a
    command, and is deliberately SCOPED: a bare `command()` is the blanket
    bypass this section forbids and MUST NOT be written. It MUST preserve unknown top-level
    keys, unknown `permissions` keys, and existing allow entries, and MUST refuse
    to overwrite malformed JSON or a non-array `permissions.allow`.
    The plugin MUST NOT install `--dangerously-skip-permissions` or approve
    write, shell, or network tools.

    **This approval DOES grant paths, and that is a posture change recorded
    here rather than buried (v0.56.1).** The previous text said "this approval
    does not grant a path: non-ephemeral path visibility remains the separate
    `--add-dir` set". That was wrong twice over. `--add-dir` is the *visibility*
    set, not the read boundary — reads bypass it — and the OS sandbox profile is
    `(allow default)` + `(deny file-write*)`, which never restricted reads
    either. The CLI's own approval gate was therefore the only thing gating
    `read_file`, and while the rule was malformed that gate was closed by
    accident, not by design.

    Making it work opens it. `read_file(*)` is the only form agy honours (an
    exact path is refused), so the read grant cannot be narrowed at this layer.
    Two consequences follow and MUST be weighed before this rule is written:

    1. The grant is **global and standing** — one file under `~/.gemini`, shared
       by every later `agy` invocation on that account, not scoped to the plugin
       or to one call.
    2. The **backend** `AntigravityCliClient` is the client that processes
       ingested source material, which is untrusted by definition. A standing
       read grant on that path is a prompt-injection surface: content in an
       ingested PDF can ask the model to read an unrelated file.

       Until v0.76.0 that client also had no OS sandbox at all and set
       `*_TRUST_WORKSPACE`. Both are fixed — it now goes through the same
       containment as the plugin's spawn and sets neither variable. **That
       narrows the blast radius; it does not remove this consequence.** The
       sandbox denies writes, not reads, so a standing read grant is still a
       standing read grant on the path that handles untrusted material.

    A vision provider reached over an API takes image bytes directly and needs
    no filesystem grant at all. Configuring one for
    `llm.latex_extract_model` / `llm.vision_model` avoids this trade entirely,
    and is the recommended posture where image transcription matters.
    The active-bundle gate above applies before this boundary: an installed
    permission hotfix does not count as active until the running bundle identity
    matches the installed bundle. Once active, the invocation-time atomic merge
    remains the compatibility boundary for Antigravity releases that require the
    explicit headless read approval.
    Pass the selected non-empty model through `--model`. Normalize
    `--effort` for the model used on that invocation. A per-call model
    override uses that model's default. Omit the flag for custom IDs,
    fixed variants, and families with no declared effort dimension.
  - **claude** — controlled by its tool surface (no deny-without-prompt dir sandbox):
    popover `--tools ""` (no tools); sidechat `--disallowedTools Bash Read Write Edit
    WebFetch` (only the DB-scoped MCP curator tools remain; the plugin's
    `ai-agent-edit` loop performs vault edits, so native fs tools are unnecessary).
    Image-bearing turns are the one exception (§2.1.3): `Read` is re-enabled but
    `--add-dir` is confined to the per-run `chat_images` dir, so the read grant
    cannot reach the broad allowed roots.
  - **codex (v0.87.4)** — execute directly with a fresh native
    [permission profile](https://developers.openai.com/codex/permissions)
    per request. Never wrap this executable in Seatbelt/bwrap. Nested macOS
    sandbox application can fail before reads run.
    This includes DeepSeek/Ollama CLI fallbacks using the same executable.
    Keep the `obsidian` settings profile and pin `approval_policy="never"`.
    Define `default_permissions` and its matching `permissions` entry on
    the command line. Each profile has a unique name because Codex merges
    identically named profiles across configuration layers. Use the real vault,
    CLI cwd and current image directory as workspace roots. Sidechat can
    write there, including the cache-local TMPDIR. Ephemeral calls grant
    only reads. External Zotero PDFs are readable without a write grant.
    Omit the legacy `--sandbox` preset and `--add-dir` grants. No global config
    changes, full-access mode, or unsandboxed retry. A Zotero directory nested
    inside the vault overlaps its existing write grant; it is not an external
    read-only root. User-configured MCP services retain their trust boundary.
- **OS-level sandbox (`src/agent/sandboxWrapper.ts`)** wraps Antigravity and
  Claude subprocesses, generated from the allowed roots — REQUIRED for agy
  (its flags don't contain it), defense-in-depth for Claude:
  - macOS: `sandbox-exec -p <profile>` (Seatbelt) — the profile is passed INLINE on
    the command line (no temp file → no multi-vault / concurrent-call collision). It
    denies `file-write*` everywhere, then re-allows write ONLY to: the **vault**, the
    plugin's own CLI dir (`<repo>/.cache/cli/`, see below), the CLIs' OWN narrow state
    dirs (`~/.gemini`, `~/.antigravity`, `~/.claude`, `~/.codex`), and the user's
    SPECIFIC `$TMPDIR`. The **Zotero library is NOT writable** — it is an external
    read-only reference, so granting write would let a prompt-injected agent corrupt
    or delete the user's research data; it stays readable (reads are allowed) but
    never writable. The profile does NOT grant the broad `~/.config`, `~/.cache`,
    `~/Library/Caches`, or the `/private/var/folders`/`/private/tmp` roots — those
    would let the agent drop a `~/.config/autostart` script or overwrite another
    app's config. Validated to block nested-child writes + the `~/.config/autostart`
    persistence attack. Reads are allowed (security-critical harm is creation/writes;
    read-restriction breaks the CLI).
  - Linux: `bwrap` — `--ro-bind / /` + `--tmpfs /tmp` + `--bind-try <write-root>` per
    writable root (vault + CLI dirs; NOT Zotero). `/tmp` is NEVER re-bound over the
    tmpfs (that would expose the host `/tmp` read-write). If `bwrap` is absent, **agy
    is REFUSED** with a one-line install hint (`apt/dnf install bubblewrap`); Claude
    is NOT refused — see the degradation rule below. Codex uses its native sandbox. Windows: out of scope.
  - **Unavailable-sandbox degradation** — when no OS sandbox is available (Linux
    without `bwrap`, macOS without `sandbox-exec`, Windows/other): **agy is refused**
    (its own `--sandbox` is ineffective, so it would have ZERO containment), but
    **Claude proceeds under its own flag-based containment** (tool
    denylist / `--tools ""`). Codex does not enter this wrapper or degradation path. This is a
    WEAKER posture than the OS write-deny floor (notably Claude's denylist can be
    bypassed by a tool not on the list), so the plugin emits a `console.warn` when it
    drops the OS layer. This degradation is the explicit trade-off for keeping
    Claude usable on platforms without an OS wrapper.
  - **Plugin CLI dir** — device-local CLI byproducts (codex output, generated
    `claude_mcp.json`, temp images) live in `<incuratorRepoPath>/.cache/cli/`.
    If the repo path is unavailable, the operation fails visibly. They never
    fall back to the vault, OS temp dir, or `~/.incurator`. CLI subprocess
    `TMPDIR`/`TEMP`/`TMP` are pointed at that
    same CLI cache root's `tmp/` directory.

- **Antigravity settings migration.** The plugin does not use Gemini CLI's
  user-writable TOML policy directory to configure Antigravity. If the obsolete
  `~/.gemini/policies/incurator-read.toml` created by Incurator v0.36.3 exists,
  the plugin may remove it only when its bytes begin with the exact
  Incurator-generated marker. A same-named user-authored file is preserved.
  - **Automatic** — the plugin generates the profile/binds with no manual user setup.
    For Antigravity/Claude the READ/visibility set (`--add-dir`) is `allowedRoots()` = realpath-resolved
    vault + Zotero + `storage/` (empty/undefined dropped — never `--add-dir ""`); the
    WRITE set (`sandboxWriteRoots()`) is the vault only, plus the plugin CLI dir.
- **Roots** — READ/visibility = vault + configured Zotero folder + its `storage/`
  (CLI tools may read these). WRITE = the vault only (+ the plugin CLI dir for the
  CLI's own output). The agent cannot create files or run scripts outside the write
  set, and cannot modify the Zotero library at all.
- External user-configured `mcpServers` are the user's own trust boundary and are
  NOT sandboxed by this mechanism (documented limitation).

#### 13.6.1 Codex transcript isolation (v0.87.4)

Direct shell reads are independent of Knowledge retrieval. Apply the same
denials to Off, Search, Research and Discovery, including calls from transient
surfaces. Deny the vault's `.curator/sessions.json`, temporary and conflict
copies, sync version directories, `.curator/runtime` and `.obsidian` storage
including device variants. Also deny the actual `Vault.configDir` and the
installed plugin directory, resolving linked targets at launch. Treat
Obsidian paths literally, preserving spaces and avoiding environment
substitution. Refuse a configuration that contains a granted workspace
root, since a narrower grant could reopen private files.
Exclude provider transcript storage, previous
repository cache artifacts, CLI answers, diagnostics and sibling image runs.
The active conversation travels through the assembled prompt and active
image directory. Ordinary notes, `.curator/Collections`, `index.md` and
linked papers remain available to direct searches.

Check the generated profile with `codex sandbox` against a disposable vault.
Test direct reads, hidden recursive search, a symlink to the session file,
ordinary note edits, an external read-only paper and current versus stale
images. The policy protects these locations. Independently exported copies
elsewhere and user-configured MCP servers remain separate boundaries.
Codex on Linux and Windows expands deny globs at process start. An exact
rule also covers the primary session path. A new conflict copy created
during a running process may only be matched on its next launch.

### 13.7 Local PDF Reader Tools (v0.41.0)

§13.5 and §13.6 closed every path by which a reading surface could reach the
filesystem, the vault, or a script. They also left the model unable to *act* on
what it already knows: the document outline is injected into the prompt with
page numbers (`formatOutline`, ≤80 entries), so the model can reason "that is in
Appendix 4, around p.617" but has no way to obtain that page. Its only remaining
move is to tell the user to navigate there, which defeats the purpose of the
reading assistant. §13.7 supplies the missing actuator without reopening any
boundary closed by §13.5/§13.6.

- **Relationship to deterministic resolution.** These tools are a *fallback*,
  never the primary path. The v0.40.3 deterministic resolver — printed→physical
  page mapping, outline-bounded range fetch, caption/definition index, BM25 over
  seen pages, adjacent-equation probing, fail-closed verification — runs first
  and unchanged. The tools exist for the four cases it structurally cannot
  cover: multi-hop chains discovered only after a page is read; targets named in
  the question rather than the selection (the popover resolves the selection
  before the question is known); the fail-closed residue that v0.40.3
  deliberately produces instead of wrong context; and unnumbered/prose
  references that no pattern in the closed regex table matches.

- **Closed tool set.** Exactly three names may ever be exposed:
  `fetch_pdf_page(page_number)`, `read_pdf_page_image(page_number)`, and
  `search_pdf_anchor(query)`. They are plugin-executed local tools, NOT MCP
  tools: they are never registered with an MCP server and never routed through
  `mcpManager`. Execution wraps only the existing page-fetch, page-render, and
  document-index accessors, scoped to the PDF the user already has open.

  **What the model can reach is an integer, not a path.** Every argument in the
  closed set is a page number or a search string, bounds-checked against the
  captured context before execution. No tool takes a path, a command, or a
  glob, so nothing the model emits can name a file, escape the open document,
  or reach the vault or the Zotero library.

  That is the guarantee — not that no byte touches disk.
  `read_pdf_page_image` transcribes through the same backend round-trip the
  manual `Cmd+Shift+X` snip uses, which writes the rendered PNG to a temp
  directory under the machine cache and spawns the `wiki` CLI to read it. Both
  the path and the command are constructed entirely by the plugin. Earlier
  wording here claimed local tools "never reach the filesystem or a shell";
  that was written for the two text tools and was false the moment the image
  read landed.

- **`read_pdf_page_image` is the pixel escape hatch (v0.55.0).** A PDF page can
  carry content that is present to the eye and absent from every text-layer
  path: a displayed equation emitted as a raster image, a figure whose labels
  live in the artwork, a scanned insert, and the reader's own handwritten
  margin notes. `fetch_pdf_page` returns the text layer, so for that content it
  returns text that is confidently complete and silently missing the answer.
  This tool renders the requested page off-screen and transcribes the pixels
  through the same vision model the manual region-snip already uses.

  Three properties are contractual:

  1. **Model-invoked, never heuristic.** Routing MUST NOT be driven by the
     page-level `isScannedLike` verdict. That verdict is a whole-page aggregate
     and cannot see a picture region on a text-dense page: measured on the
     motivating paper, the page carrying the rasterized equation reports 4,193
     text characters and 14 image draw operations against a prose control
     page's 5, so any page-aggregate test classifies it as an ordinary text
     page. The model asking the question is the only party that knows the
     answer it needs is not in the text it received.
  2. **Renders off-screen, so any page is reachable.** The render MUST NOT
     depend on an on-screen page element, which exists only for pages the user
     has scrolled to. Reading a page the user never opened is the point of the
     tool, not an edge case.
  3. **Separately budgeted from text reads.** A render plus a vision
     round-trip is the escalation of last resort, not a browsing mode. The
     image budget is charged even when a read fails, because an unreadable page
     fails identically on every retry and a free failure would let one turn
     retry it indefinitely.
  4. **The prompt stack MUST NOT argue against it.** Exposing the tool is not
     the same as making it reachable: a model told to "work from the blocks
     given" will do that instead of calling it. Three sites carry the
     obligation — `boundaryConstraints("local-only")`, the pointer paragraph in
     `contextPriorityInstruction`, and `crossReferenceResolver`'s
     `UNRESOLVED_NOTE`. The last is the load-bearing one: it fires on exactly
     the condition the tool exists for ("commonly a rasterized equation or
     figure"), so a note that ends the search there makes the feature inert in
     its own headline case. Each site must name the image read and must not
     instruct the model to settle for the supplied blocks.

     On API PDF turns, name `read_pdf_page_image` literally at these
     three sites and in the final `buildRecencyAnchor`. Make use conditional
     on actual availability. A generic instruction to read a page as an image
     can send a headless provider to an unrelated file tool, as seen in the
     v0.48.4 empty-answer failure.

     CLI launches do not receive the local reader. Omit its invocation from
     the CLI boundary, pointer instruction and anchor, grounding unresolved
     targets in supplied evidence. The provider-independent
     `UNRESOLVED_NOTE` inside source data remains conditional on having
     the named tool. A prompt cannot grant a missing capability.

- **Identity pinning covers the image read too (v0.55.0).** The rule below is
  not limited to text fetches. `readPageImage` crosses **two** awaits — the
  page render and the vision round-trip — so it pins the view and its document
  id before the first await, refuses on mismatch, and re-checks after the
  render because the vision call is the longer of the two. A pinned view
  reference alone is insufficient: the same `ExternalPdfView` instance is
  reused across documents via `setState`.

- **Emission preconditions (fail closed).** Local tools are emitted only when
  the captured request context reports an active PDF, a known positive page
  count, and a stable document identity. If any is missing, no local tool is
  emitted at all — an unbounded or unscoped fetch tool is strictly worse than no
  tool. A markdown-only turn therefore never sees a PDF tool.

- **`search_pdf_anchor` is conditional, not general.** It is emitted only for a
  document *proven* to have no embedded outline (common for papers), where the
  model has no map and cannot know which page to request. A document whose
  outline is merely not yet parsed counts as having an outline, so the tool is
  withheld. It MUST NOT be presented as a general search surface: BM25, the
  caption index, and outline resolution already run deterministically.

- **Typed failures, never thrown turns.** Out-of-range page numbers,
  unparseable arguments, an exhausted page or image budget, and a mid-request document
  identity change each produce a typed `role: "tool"` error message that the
  model can answer around. No local tool failure may abort the turn, and a
  document identity change MUST NOT be resolved against the new document.

- **Identity pinning is the CALLER's obligation (v0.42.2).** The backing page
  fetcher only enforces identity when the caller supplies an expected document
  id — the check is opt-in by construction, so omitting it silently disables it.
  **Every** surface that fetches PDF pages across an await MUST read the
  document identity ONCE before its first await and pass that pinned id to each
  fetch, including surfaces outside the local-tool loop (the Quick Query
  cross-reference resolver is one). A surface that also writes fetched text into
  a search index MUST use the same pinned id for the index it writes into;
  otherwise text from a document the user switched to is attributed to the
  document they switched away from, contaminating that document's index for
  later queries.

- **Budgets.** Rounds remain bounded by the existing tool-loop recursion limit,
  which continues to drop tools on the final turn to force an answer. A separate
  per-request page-fetch budget caps the total pages fetched across all rounds;
  exhaustion is a typed error, not silence.

- **CLI providers are excluded.** Providers routed through a CLI agent
  (Antigravity `agy`, Claude, Codex) receive neither MCP nor local tools; they
  keep the deterministic path only. This preserves §13.6's sandbox contract
  unchanged.

- **Enforcement is behavioral, not textual.** The popover's zero-MCP guarantee
  MUST be locked by tests asserting that MCP injection is refused for the
  popover policy under every combination of MCP-manager presence and CLI
  routing, and that a popover tool array contains only the three local names
  above. Prompt wording (§13.5 `boundaryConstraints`) documents the boundary;
  it does not enforce it.

  **v0.77.0 scope correction.** Those tests assert what the PLUGIN injects, which
  is a narrower claim than the one this bullet used to make. A CLI provider reads
  its own MCP registry, so "the popover has no MCP tools" was never true on that
  path however green the injection tests were — the guarantee is real for API
  providers and is documentation, not enforcement, for CLI ones. There is no
  per-invocation way to scope an agy spawn's registry (no `--mcp-config` flag
  exists, and the registry is one global file read at startup), so the honest
  contract is the scoped one, not a broader claim the tests cannot reach.

- **One policy source per surface.** A surface MUST pass its `SurfaceProfile`'s
  `toolPolicy` to `streamChat`/`complete` rather than repeating a literal, and
  both its streaming and non-streaming paths MUST agree. A literal that drifts
  from the profile is a silent failure in both directions: it can strand a
  capability the system prompt advertises (the model is told it has a page
  reader it was never given, and may fabricate having consulted a page), or it
  can grant a surface more than its profile allows.

- **Every `ToolPolicy` gate is exhaustive.** Three decisions key off
  `ToolPolicy`: MCP injection, local-tool injection, and the CLI-sandbox
  `ephemeral` flag of §13.6 (which governs `--add-dir` roots, Claude's
  `--tools`/disallowed-tools, and Codex's native filesystem permissions). All three MUST be
  exhaustive over the union with a `never`-typed default, so a newly added
  policy value is a compile error rather than a silent grant. `"local-only"`
  is ephemeral for §13.6 purposes: the local reader is plugin-executed and
  hands a CLI agent no native tools and no filesystem roots.

- **Document identity is pinned across every await.** The active PDF view and
  its document id MUST be resolved once, before any await, and re-verified
  before use — the viewer fallback must never re-resolve whichever document
  happens to be active after a backend round-trip, since page bounds were
  validated against the original document. Likewise the outline state that
  gates `search_pdf_anchor` MUST be written under the viewer's render-token
  guard, so a resolution completing after the user navigated away cannot make
  the gate prove the wrong thing for the current document.

---

### 13.7a Page Text Is Read By Column (v0.56.0)

**Scope: this governs the plugin's own pdf.js/DOM extraction path only.** A
tracked PDF is served by the backend by default (`shouldUseBackendPdfContext`
returns true unless an image context or already-loaded local text preempts it),
and that path extracts through `pymupdf4llm` / `fitz`, which never reaches
`layoutTextItems`. Measured on the same References page: `fitz` produces 28
entry-leading lines and **zero** welded lines, so the backend path does not have
this defect and is unchanged here. The local path — the fallback, and what the
external PDF viewer uses — did, and is what follows. That function grouped items by
vertical position and sorted by horizontal position, which is correct for one
column and wrong for two. On a two-column page each reconstructed line welded
the left column onto the right:

    [1] Hichem Abdellali, Robert Frohlich, Viktor Vilagos, and [18] Daniel
    DeTone, Tomasz Malisi...

Two unrelated bibliography entries, one line. This corrupted **every**
two-column paper, for every consumer, silently — nothing downstream could tell
a welded line from a real one.

- **A page with a detected gutter MUST be read one column at a time**, left
  column fully, then right. `LayoutTextResult.text` is therefore in *reading*
  order, not in raster order, and `LayoutTextResult.lines` is grouped by column
  rather than globally sorted by y. A consumer that requires global y-ordering
  must sort for itself.

- **Detection is conservative by construction, and MUST stay that way.** A
  false positive reorders a single-column page — a correctness regression for
  every reader. A false negative merely leaves the page interleaved, which is
  the prior behaviour. A candidate gutter qualifies only when:

  | condition | threshold | why |
  |---|---|---|
  | items on the page | ≥ 40 | two lines of two columns is a table row, not a layout |
  | items straddling the band | ≤ 1 | tolerates one full-width rule or caption; more means no gutter |
  | share on the thinner side | ≥ 25% | a marginal note or line-number column is not a column |
  | band width | ≥ 4% of page width **AND** ≥ 1.5 × median glyph height | see below |
  | candidate positions | middle half of the page only | a gutter is central; scanning the edges splits margins off |

  **Both width floors are load-bearing.** The page-fraction test alone passes on
  ordinary inter-word spacing — an implementation carrying only that floor
  sliced single-column pages into ribbons. The type-relative floor is what
  distinguishes a gutter (several characters wide) from a word space (under
  one).

- **Page furniture keeps its raster position.** A running head and a
  page-number footer sit outside the vertical band where both columns carry
  text, and are emitted before and after the columns respectively. Bucketing
  them by horizontal position instead put a footer left of the gutter at the end
  of the LEFT column — the middle of the page's text — which silently broke
  `printedHeaderCandidates`, the printed-page-number inference that reads the
  first and last three lines. That regression hit exactly the two-column papers
  this rule exists to help.

- **Known gap: region crops still cross columns.** `extractRegionTextFromSpans`
  (the drag/lasso crop path) sorts its own hits top-to-bottom then
  left-to-right, which is the same welding this section fixes for full pages. A
  crop box spanning both columns still concatenates them. Unfixed as of
  v0.56.0.

- **A single-column page MUST produce byte-identical output to the
  pre-detection path.** This is asserted directly, by laying the same items out
  with detection on and off and comparing, so a future threshold change cannot
  quietly alter ordinary pages.

### 13.7b Citation Resolution (v0.56.0)

A reference like `[8]` names a paper. Resolving it happens in the same pre-turn
pass as §13.7's cross-references, on the same fetcher, so the model receives the
bibliography entry in its first prompt and spends no tool round chasing it.

- **The bibliography is the disambiguator, and a citation without a match is
  DROPPED — not reported unresolved.** A bare `[N]` collides with footnote
  markers (`[^8]`), markdown reference links (`[text][8]`), and array indices
  (`arr[8]`). Reporting an unmatched number as an unresolved reference would put
  noise in front of the model on every code-bearing page. This is a deliberate
  asymmetry with §13.7, which *does* report what it could not find: there,
  "not found" means retrieval failed; here it almost always means "not a
  citation".

- **Collisions are rejected structurally, not by heuristic confidence.** A
  bracket bound to the token before it (`\w`, `)`, or `]` immediately
  preceding) is an index or a reference link. A bracket inside a code span or
  fence is code. Both are dropped before any bibliography lookup.

- **A known References outline page is tried first; otherwise the scan is a
  bounded window at the END of the document.** The window is 10% of the
  authoritative document page count, with a floor of 6 and ceiling of 40 pages,
  walked in ascending order. Continuation is bounded to 3% of the page count,
  with a floor of 5 and ceiling of 20 pages. The native viewer's maximum rendered
  page is not proof of the document's full length.

  **The bound is a real limit and is stated here rather than discovered later:**
  a bibliography outside that window without a known outline target may not be
  found. Coverage records distinguish successfully read and failed pages; they
  never imply that the whole document was searched. Widening the window trades
  directly against fetch cost on every first citation question.

- **A bibliography spans pages and prints its heading once.** The heading is
  required on the page that *starts* the section and MUST NOT be required on
  the pages that continue it — the motivating paper carries the heading and
  entries 1–28 on one page, then 35 and 32 more entries on the next two with no
  heading at all. Continuation stops when a page adds nothing, or when its
  numbering restarts below the highest already seen, which is what prevents an
  appendix using bracketed enumeration from being absorbed.

- **Cache coverage includes document extent and References outline anchors.**
  A newly discovered larger page count or changed outline invalidates earlier
  positive and negative results before reuse.
- **Native popover scans bypass bibliography cache reads and writes.** A path
  does not identify a content revision, so same-path replacements with unchanged
  extent/outline must be read again. Stable followup identity is retained;
  backend page caching remains available. External registered-document results
  retain their existing reload invalidation.
- **For registered external documents, the result is cached after every requested read succeeds,
  including a fruitless search.** Failed or unavailable pages and incomplete
  continuation reads are retried on later questions. Native scans repeat these
  bounded reads because no reliable content revision is available. A selection containing no resolvable bracket triggers no fetch
  unless the question explicitly asks about the bibliography.

- **Explicit bibliography questions receive actual heading-anchored page
  excerpts even for author-year or plain-numbered lists.** Typed reference
  numbers are matched before the 40-entry general-list limit. Excerpts retain
  physical PDF page labels and source-specific clipping markers; a clipped page
  7 is not evidence that an unreturned page 11 was clipped. Known following
  section headings stop raw bibliography excerpts. Same-document popover
  followups retain bibliography retrieval intent and source evidence; previous
  assistant claims never establish that another page was read.
  For a single unambiguous number, a complete heading-anchored entry and its
  physical page can replace the raw bibliography block. Keep excerpts for
  ambiguous or incomplete evidence and for broader requests.

### 13.7c Workspace Notes Are Consulted, Never Ingested (v0.57.0)

Duty 2 of §13.8 — remind the reader what they have already written — was not
achievable from the knowledge graph alone. Measured on the reporting vault: 137
markdown files on disk, 36 ingested, and **75 of the gap are research notes
inside a single workspace**.

Those notes stay out of the DAG. `01_Workspaces/<project>/` is the Artist Space:
project studios holding `curate.yml`, agent scaffolding, and notes bound to one
project. Promoting them into a vault-wide graph mixes project-local working
state into shared knowledge, which is the separation the vault topology exists
to maintain. So they are reached by **retrieval at answer time**, and the two
mechanisms MUST NOT be conflated.

- **Nothing here writes.** No L1–L4 node, no `state.sqlite` row, no
  `.curator/` file. The index is in-memory for the session and is rebuilt from
  the notes themselves.

- **Scoped to the ACTIVE workspace, with no vault-wide fallback.** A
  conversation outside a project consults nothing. Falling back to the whole
  vault would reintroduce the ephemeral vault-wide index plan 05 §4.7 rejected
  on measured grounds, and would surface an unrelated project's working notes.

- **Agent scaffolding is excluded.** `.agents/`, `CLAUDE.md`, `AGENTS.md`, and
  `GEMINI.md` inside a workspace are instructions to a tool, not the reader's
  thinking. Quoting the agent's own plans and relay state back as "notes you
  wrote" is worse than surfacing nothing. Measured: 13 of the reporting
  workspace's 88 markdown files are under `.agents/`.

- **Built in bulk, never per call.** The index is built once per workspace with
  `upsertDocument` and reused until the workspace's files change, detected by a
  path+mtime signature that costs only the listing. A rebuild-per-call shape
  measured 331x the bulk path elsewhere (26,881 ms against 81 ms), which is
  precisely why §4.7 rejected the design that had it.

- **Explicit Markdown references take priority.** In the original question,
  resolve whole `.md` filenames, project-relative paths and vault-relative
  paths within the active workspace. Use NFC for comparison and retain the
  original spelling for display. Determine ambiguity from the full eligible
  listing, including unreadable or empty notes. Promote only readable,
  nonempty pages, once each in mention order. A selection can inform content
  ranking but cannot name a priority note. Skip URLs, Markdown links,
  wikilinks and embeds when assigning this priority. Never shorten a foreign
  path to its filename. A separately quoted name is independent of an
  earlier slash in prose. Prefer a complete filename over overlapping
  references to its parts. Preserve BM25 passage anchors for named notes
  with a body match. For named pages only, omit resolved reference spans
  and attached particles when selecting content anchors and excerpt windows.
  Preserve the original topic for path-only requests. Score pages from the
  full query as before, then select named positives and the highest remaining
  scores before building any line previews. PDF queries retain their normal
  score, exclusions, tie order and cutoff.
  The per-page anchor uses the first matching term group from the question,
  selected hint and original full query. Use that same group for clipped
  line recovery. Punctuation alone cannot displace a filename-only match.
  In Search and legacy calls fill remaining slots in body BM25 order, keeping the
  four-note default and 1,200-character excerpt limit. No filename enters
  the indexed body.

- **Research and Discovery compare project evidence (v0.87.0).** Keep the
  same scope and excerpt budget. After named notes, prefer positive body
  matches with an ISO filename date requested in the original question
  (ISO or Korean month/day). Otherwise keep the strongest content match
  and make room for a recent dated match and a complementary undated
  match within the top 16 candidates scoring at least half the strongest
  remaining BM25 score. When the reader explicitly asks for recent or
  latest evidence (including 최근에, 최근의 and 최신의), consider dated hits beyond the first 16 for that one
  slot, retaining the same score floor. Fill open slots by relevance. Reorder before line
  previews. File modification time serves only cache invalidation.
  Korean questions in these two modes retain exact and particle-stripped
  terms for preview line matching. Return the original lines. This leaves
  indexed text, Search rankings and PDF previews unchanged.
  For long workspace notes in any Knowledge mode, prefer a compact passage
  containing several distinct question terms across nearby lines. Skip the
  index's stop words and fold accents for comparisons only. Take offsets
  from the original text even when a combining mark changes the length of
  a normalized word. Keep the existing window when evidence is sparse. Preserve original text,
  named-note focus, per-note allowance and BM25 scores.
  In a multi-sentence request, prefer a cluster in the opening question
  before instructions about output or citations. Keep surrounding text
  together for a strong cluster containing standalone numbers so that a remote incidental
  word cannot replace half a measurement table. Digits within method names
  and other identifiers are not measurements. In prose keep the existing
  second window available for a distinct term from that opening question.
  Include one-based Markdown line ranges
  on each consulted note, computed from source offsets before adding any
  omission markers. Report disjoint excerpts separately. These are
  locations in the consulted snapshot and are not edit targets.
  Retrieved project notes stay out of backend search queries.

- **The block says whose words these are.** `<workspace_notes>` carries a note
  stating the content is the reader's own working notes and must be attributed
  to them rather than presented as established fact. That distinction changes
  what a correct answer looks like: quoting the reader back to themselves is
  duty 2 working; laundering their draft thinking into fact is not.

- **Consultation is additive and MUST fail soft.** A failure to read or index
  notes degrades to "no notes consulted" and never costs the reader an answer.

### 13.8 The Reading Assistant's Role (v0.54.0)

Every rule from §13.1 to §13.7 says what the reading surfaces may not do. None
of them said what the surfaces are *for*. That omission was not neutral: a model
given only a boundary optimises for staying inside it, and the measured result
was a prompt stack in which the assistant's third job had no instructions at
all.

**The measurement.** Sentences in the assembled prompt, classified by which duty
they served (`A_prompt_role_audit.md`, 2026-08-09):

| duty | enabling | limiting |
|---|---|---|
| 1 — read and explain the document | 32 | 13 |
| 2 — remind the reader of their own notes | 6 | 3 |
| 3 — help them find new value | **4** | 0 |

Duty 3's four "enabling" hits were MCP *tool descriptions* — no sentence
anywhere stated that finding new value is part of the job. Both duty-2
sentences cancelled themselves inside the same clause ("…connect it to the
user's existing notes, **but avoid**…"; "…**but you MUST NOT** explain the
background context itself"), while three unhedged prohibitions elsewhere said
answer ONLY about the selection. The model obeyed the prohibitions. The user
reported precisely that behaviour.

- **The prompt MUST open by stating the role, before any constraint.** The
  three duties, in order: read alongside the reader — papers, books, and PDFs,
  including pages and figures they have not opened; remind them what they have
  already written, surfacing their own notes when those bear on the question;
  and help them get somewhere new — an implication, a tension, a connection
  they had not stated.

- **Duty 3 is qualified, not mandated.** Answer the question first; add the
  connection when there is a real one. A manufactured insight is worse than
  none. A prompt that *requires* an insight per turn produces filler, which is
  the failure mode opposite to the one being fixed.

- **Direct Knowledge answers (v0.85.7).** When automatic Knowledge is on,
  the sidebar asks for the result first. For a direct question, show the key
  equation once when relevant, explain why the result holds, state essential
  assumptions and cite the exact supplied links that support the answer.
  Two to four sentences usually suffice. The reader's requested depth and
  format take precedence. Give full detail for proofs, complex cases and
  conflicting evidence as needed. This guidance appears once in the sidebar
  role and imposes no output cap. Preserve the selected model, reasoning
  effort, tools, evidence and edit workflow. Keep Knowledge-off and Quick
  Query instructions unchanged.

- **A duty sentence MUST NOT cancel itself.** "Surface the reader's notes, but
  avoid…" instructs nothing. Where a genuine limit applies, it belongs in its
  own sentence, so the duty and the limit can each be read on their own.

- **Prohibitions are written as descriptions of the wanted behaviour.**
  Negative instructions prime the behaviour they forbid; "do NOT open the file"
  sat beside a model that would not stop trying to open files. Each constraint
  states what to do instead. This is a drafting rule, not a ban on the words
  "not" or "never" — §13.5's boundary language is deliberately absolute and
  stays that way.

- **The role and its budget are gated by tests, not by review attention.**
  `promptRoleBudget.test.ts` asserts all three duties are present, caps the
  assembled prose at **17,000 characters** and **23 negative constructions**,
  and fails if a narration mandate reappears. The ceilings are budgets, not
  targets: a prompt that grows without bound dilutes every instruction in it,
  including the ones that matter. Wording may change freely underneath them;
  only drift back toward a wall of prohibitions fails.

- **Measure rendered overhead as well as source text.** Synthetic Markdown,
  PDF and document-free requests exercise both surfaces. Keep role, explicit
  document references and read-only boundaries without repeating static prose
  or shortening a reader's selection, question or history to hit the limit.
  Use a short `note` attribute to identify linked content, citation entries,
  unverified reader drafts and unresolved references. Keep the text of
  source excerpts intact.

- **The assistant does not narrate its own retrieval state.** What was or was
  not loaded, which blocks arrived, and whether something came from the
  document or from general knowledge are not part of an answer. Three prompt
  sites once *instructed* the model to announce those things; `noContextNarration.test.ts`
  now pins their absence. The honest purpose that mandate served — letting the
  reader tell paper-content from model-knowledge — is met structurally by
  §13.9, which a model cannot argue itself out of mid-turn.

### 13.9 Provenance Comes From Resolution Results (v0.56.0)

The reader needs to know which part of an answer came from their document,
which from their own notes, and which from the model's background knowledge.
There are two ways to produce that, and only one of them works.

- **Provenance MUST be assembled from what the plugin actually resolved**, and
  MUST NOT be recovered by pattern-matching the model's output. The plugin
  already holds, per turn, exactly what is needed: which rung of the resolver
  answered, which physical page it read, which citation matched which
  bibliography entry, whether a page was read as text or as pixels. That record
  is ground truth. Model output is a claim about it.

- **Why the output-scanning design was rejected.** The proposal was to check
  the rendered answer for `[[wikilink]]` citations and warn when none appeared.
  Measured: `quickQueryContext.ts` contains **zero** occurrences of `[[` — the
  popover model is never told wikilinks exist, so the check would have fired
  "no citation" on every popover answer ever produced. A provenance signal that
  is wrong by construction is worse than none, because the reader learns to
  ignore it.

- **Surfaced on the popover as of v0.56.0; the chat sidebar is not yet wired.**
  `resolveSelectionContextAsync` returns the record to every caller, and the
  popover renders it. `ChatSidebarView` still calls the block-only wrapper and
  displays nothing. This is a deliberate staging, not a claim that one surface
  needs provenance less — recorded here so the gap is visible rather than
  mistaken for a contract already met.

- **Provenance is UI state, not prompt text.** It is displayed from the
  resolution record; it is not requested from the model, and the model is not
  told to produce it. This keeps it outside the prompt budget of §13.8 and
  immune to a model that decides mid-turn to answer differently.

- **Absence is reported as unresolved, never as absent from the document.**
  A pointer the plugin could not resolve means retrieval did not reach it, not
  that the paper lacks it — the popover searches only loaded pages, and
  whole-document search needs the backend running. The distinction is
  contractual because the opposite claim is one the code cannot support.

## 14. LaTeX-preserving copy (chat sidebar + quick-query popover + note Reading View) (v0.5.4)

Selecting part of a rendered assistant reply (chat sidebar or quick-query
popover) or a note (Reading View) and copying it (`Cmd/Ctrl+C`, or `Cmd/Ctrl+X`)
places the formulas' LaTeX **source** (`$...$` / `$$...$$`) on the clipboard
instead of the empty MathJax SVG.

### 14.1 Renderer constraint (why this needs render-time stamping)

- Obsidian renders math (chat sidebar and reading view alike) as MathJax **CHTML**
  and keeps **no** LaTeX source in the rendered DOM: there is no
  `annotation[encoding="application/x-tex"]`, no `mjx-assistive-mml`, and no source
  attribute on the `mjx-container` or its `.math` wrapper (verified against a live
  vault). A selection that spans a formula therefore carries no recoverable source.
- Consequence: any rendered surface must **re-attach** the source at render time
  (stamping) for a selection-based copy to recover it. The selection visually
  *skipping* a non-selectable formula does **not** prevent capture — the math node
  is still present in the selection range's `cloneContents()`, so the stamped source
  is read regardless of the visual highlight.
- Live Preview / Source mode are unaffected — CodeMirror copies the markdown source
  natively — so the plugin augments only the **chat sidebar** and the note
  **Reading View**, not the Live Preview editor.

### 14.2 Behavior contract

- The chat sidebar and quick-query popover render each assistant reply from a
  source string the plugin holds. Immediately after each
  `MarkdownRenderer.render(...)` resolves, the plugin stamps every rendered
  `.math` element with its source as `data-tex` and its kind as
  `data-tex-display` = `"inline" | "block"`, in document order.
- **Correctness guard:** the source is parsed for `$...$` / `$$...$$` (code-span,
  fenced-code, and escaped-`\$` aware) and the stamp is applied **only when the
  parsed formula count exactly equals the rendered `.math` count**. On any mismatch
  the block is left unstamped (no wrong source is ever attached; the formula simply
  falls back to non-recoverable, as before).
- The existing element-scoped `copy` handler on the chat message container then
  serializes a math-containing selection to `text/plain` with LaTeX preserved,
  reading each formula's source from its `data-tex` stamp (`getLatexFromMathEl`
  checks `data-tex` first, then the legacy annotation/script lookups). A selection
  with no rendered math is a no-op (native copy is byte-identical).
- A formula partially overlapped by the selection is captured **whole**; the plugin
  does not emit a truncated half-formula.

### 14.3 Note Reading-View contract

- The plugin registers a Markdown post-processor. For each rendered section that
  contains `.math`, it reconstructs the section's source from `getSectionInfo`
  (`text` sliced by `lineStart..lineEnd`) and calls the same `data-tex` stamping as
  the chat path, under the same exact-count correctness guard.
- A document-level `copy` and `cut` interceptor is registered on the main document
  and every pop-out window, in the **capture** phase (so it runs before any
  view-level handler). It acts **only** when the selection is anchored inside a
  `.markdown-reading-view` **and** its cloned fragment contains rendered math; on
  either guard failing it returns before `preventDefault`, leaving the native
  clipboard untouched (non-math copies and Live Preview / source mode are never
  intercepted).
- When it acts, the selection is serialized to Markdown with LaTeX preserved
  (`selectionToMarkdownWithLatex` via Obsidian's `htmlToMarkdown`) and written to
  `text/plain`. Reading View is read-only, so `cut` writes the clipboard but deletes
  nothing; Live Preview's native cut already removes the source.

## 15. Context Pack Client Contract (Plan F target, v0.13.0)

**Note and formula evidence (v0.84.0).** Preserve support_state and optional
formula_state labels when preparing sidebar and Quick Query evidence.
A source locator describes where to look. It does not certify the claim.
Disclose items hidden by the twelve-item display limit separately from the
backend expansion count. Older packs may lack the optional fields.
Knowledge off does not authorize automatic Wiki retrieval.

The Obsidian plugin consumes the same normalized backend context pack that
external MCP agents receive for equivalent request and snapshot inputs. The local
plugin path still uses hidden `wiki plugin ...` JSON commands; it does not start
or depend on `wiki mcp`.

The default local JSON command is:

```bash
wiki plugin context fetch --query "<question>" --workspace-path "<vault-or-workspace>" --limit-tokens <n>
```

It returns the `context_fetch` pack without an `answer` field. `wiki plugin
query` remains available for explicit backend synthesis, but ordinary provider
grounding uses the pack command.
Popover lookup readiness is retained for the same permitted fetch: if evidence
arrives after its four-second deadline but before document assembly ends, it is
included without adding a wait. Retrieval-gated follow-ups cannot acquire it by
reading an unrelated cached result.
The provider prompt reuses the supplied pack and workspace notes, prohibits
redundant retrieval, and reserves a second `curator_query` synthesis for explicit
requests. Missing facts may still be retrieved through evidence-only tools.

Follow-up operations use the same root pack and snapshot:

```bash
wiki plugin context expand --pack-id PACK-... --handle EXP-... --expected-snapshot-id SNAP-...
wiki plugin context verify --pack-id PACK-... --verification-handle VER-... --expected-snapshot-id SNAP-...
```

The plugin must pass the snapshot id from the displayed pack and must surface
`snapshot_conflict` responses as degraded/refetch-required state instead of
mixing evidence across snapshots.

Reviewed or pending feedback against a served pack is appended with:

```bash
wiki plugin context feedback --trace-id QTR-... --pack-id PACK-... \
  --feedback-type incorrect --statement "<observation>" \
  --client obsidian --purpose ground --target-item-id <record-id> \
  --reviewed-span-id SPAN-...
```

`--feedback-type` is one of `relevant`, `irrelevant`, `incorrect`, `stale`,
`insufficient`, `duplicate`, `new_insight`, `correction`, or
`promotion_request`. `--trace-id` is required alongside `--pack-id`; the backend
looks up the root `QTR-*` directly and then verifies that the requested `PACK-*`
belongs to that trace. The command returns an append-only `FBK-*` event id, the
`review_status`, and `ranking_or_truth_mutated: false`. Feedback never mutates
ranking, truth status, source files, or generated records; the event is
quarantined until a separately reviewed policy applies it (SYSTEM_BEHAVIOR
§31.6). An unknown `--feedback-type` returns `ok: false` with
`error_type: invalid_feedback_type` and appends nothing.

### 15.1 Normalized Pack Shape

`IncuratorClient` must accept a versioned context pack with:

- `pack_id`, `trace_id` (`QTR-*`), and `retrieval_execution_id` (`RTR-*`);
- `snapshot.snapshot_id` plus source/DB/search/dependency/policy/model/tokenizer
  identity fields;
- selected route, stop reason, budget accounting, coverage state, warnings, and
  explicit omissions;
- **`policy` and `persona` (v0.75.0)** — see below;
- evidence items with record id/hash, kind, layer, summary/claim, support and
  freshness state, `source_span_ids`, structured locator, token cost, expansion
  handle, and verification handle;
- `next[]` expansion handles for omitted or lower-detail evidence.

**`policy` — the curation lens, and what it actually narrowed.**

```json
"policy": {
  "workspace_id": "COLMAP free GS",
  "project": "COLMAP-free-GS",
  "applied_filters": [{"filter": "source_include", "value": ["03_Notes/**"]}],
  "excluded": ["explore"],
  "declared": {"prompt_profile": "technical-research", "avoid_merges": ["A != B"]}
}
```

An **empty `applied_filters` is the signal for an inert lens** — the lens ran and
narrowed nothing, which is a different fact from no lens at all and must not have
to be inferred from the evidence.

A field appears in `applied_filters` only if it genuinely narrows retrieval:
`source_include`, `source_exclude`, `allowed_routes`, `exploration_enabled`,
`max_explore_followups`. Everything else a workspace declares is reported under
`declared`, because listing an inert field as applied would tell the user the
system acted on a knob they turned when it did not.

Earlier prose here said only "applied policy filters", and the concrete shape
lived solely in `docs/specs/system_behavior/context_service_fixtures/context_fetch_pack.json`,
which no code emitted. **This section is the plugin-facing contract and must
name the keys**; a consumer cannot be written against a fixture it is not
pointed at.

**`persona` — the vault persona**, shape as `config.yml`'s `persona` block
(`area`, `text`, `knowledge_artifacts`, `verification_philosophy`,
`output_intent`, `disambiguation_keywords`).

**The plugin MUST render both into the prompt, not merely receive them.**
`formatCuratorContextPack` is the only thing the answering model sees, so a field
that reaches `CuratorContextPack` and stops there shapes nothing a user reads.
v0.75.0 shipped exactly that mistake in its first pass and had to correct it.
`avoid_merges` is rendered as *requested, not enforced*, because no production
code path reads it.

Older query result fields remain additive compatibility fields. When sidechat
uses `wiki plugin context fetch`, it preserves the returned pack on the trace
payload as `context_pack`. Sources & Trace renders the exact pack used for
provider grounding, including pack id, snapshot, budget, coverage/degraded
state, evidence item summaries, locators, expansion handles, verification
handles, and omitted `next[]` handles, rather than reconstructing a separate
trace view from partial ids.
Locators are clickable and resolve their open target by source kind:
- An external Reference Mode source (`external_uri` present) is not in the vault;
  its `relpath` is only an in-vault stub. The panel opens the real file at
  `external_uri`, never the stub. A reference **PDF** (`source_kind` `vault_pdf`
  or an `external_uri` ending in `.pdf`) opens in the plugin's external PDF
  viewer at the cited `page_number`; other external references open through the
  system handler. On desktop, local filesystem references MUST use Electron
  `shell.openPath` (or `shell.openExternal` for URLs) rather than raw
  `window.open`, with `window.open` only as a compatibility fallback.
- A vault source (no `external_uri`) opens its `relpath`. A registered/vault PDF
  jumps to the cited page via Obsidian's native viewer using the `#page=N`
  anchor; other notes use their heading/block anchor when present.
If verification succeeds, the returned verified item replaces the matching
displayed item (`verification_handle`) in the retained context pack before the
trace panel re-renders. If an expansion or verification operation returns
`snapshot_conflict`, the
client must retain the conflict metadata (`expected_snapshot_id`,
`current_snapshot_id`, `resolution`) on the displayed pack, mark the pack as
stale/refetch-required, and offer a refetch action. Refetch re-runs
`wiki plugin context fetch` for the original question and replaces the displayed
pack; it must not merge old and new snapshot evidence.

**Action identity.** Only the live panel can submit actions. Verify preserves
the singular `item` with the same locator checks as fetch. Match the root
pack, trace, snapshot, handle, record and kind before replacing the row.
Expand targets omitted `next[]` handles. A successful child pack has its own
id and refers to the original `root_pack_id`. Match the trace, snapshot,
requested handle and record before adding evidence. Keep the root identity
and the original answer's citations. Report an empty or refused expansion
without consuming the handle. A budget refusal allows a later retry.
Keep conflict metadata separate from the root evidence. A stale panel
offers Refetch and disables evidence actions. Ignore superseded responses
after a chat switch or pack replacement, including overlapping refreshes.

Each evidence item also exposes a feedback affordance: 👍 (`relevant`) / 👎
(`irrelevant`) buttons plus a "Report…" menu for `incorrect`, `stale`,
`insufficient`, and `duplicate`. Selecting one dispatches a single
`context:feedback` event carrying the trace id, pack id, snapshot id, targeted
item `record_id`, and reviewed `source_span_ids`; the client calls
`wiki plugin context feedback`. Feedback is acknowledgement-only — it never
mutates the displayed pack, ranking, or truth state.

### 15.2 Provider Context Budgeting

The plugin calculates the provider-side remaining budget after system prompt,
chat history, selected/pinned/local Markdown context, PDF text/image context,
attachments, and tool overhead. It requests the backend pack with only that
remaining backend-evidence budget. Client-local selected/open-note/PDF/image
context keeps priority over backend evidence.

### 15.3 Default Grounding Behavior

For normal sidechat turns, the plugin grounds the selected provider with evidence
items from the pack. It must not inject a backend synthesized answer by default.
Backend synthesis may be requested only as an explicit mode and must cite the
same `pack_id`/`trace_id` snapshot.

### 15.4 Snapshot Conflict UX

If backend expansion or verification returns `snapshot_conflict`, the plugin
must not display mixed-epoch evidence. It should keep the stale pack visibly
degraded and request a refetch/rebase before using expanded evidence.

## 16. Folder Access Tab Contract (v0.80.0)

The Dashboard's **Access** tab reports which folders the backend can read. It is
the plugin-side surface of `SYSTEM_BEHAVIOR.md` §12.3.2, which is normative for
how a verdict is determined; this section fixes only the client contract.

### 16.1 The rows come from the backend, verbatim

The tab calls `wiki plugin access` and renders `{ok, platform, roots[]}`.

`platform` is the **backend's** `sys.platform`, and it selects the wording — it
is not the plugin's platform, which would be wrong the moment the backend runs
elsewhere. Where no OS grant mechanism exists (anything but `darwin`), the button
reads **Open folder…** rather than **Grant access…**, and the still-denied
message describes filesystem permissions instead of a missed system prompt.

Each root is:

| Field | Type | Meaning |
|---|---|---|
| `label` | string | Human name for the root (`Vault`, `Zotero`, `Configured root: <key>`) |
| `path` | string | The resolved absolute path. Rows with an empty `path` are dropped |
| `state` | `ok` \| `denied` \| `missing` \| `not_downloaded` | The reachability verdict |
| `grant_folder` | string | Shallowest folder the user must grant; `""` when nothing can be granted |
| `detail` | string | One actionable sentence; `""` when `state` is `ok` |

**The plugin must not re-derive any of these.** It does not decide what a root
is, whether a path is readable, or which folder to grant. A second
implementation of those in TypeScript is a second thing to drift.

`grant_folder` is normative in one specific way: it must be read and carried
through. The backend has emitted it since the Zotero resolution path existed and
no client surfaced it, which is why no screen could name a folder to grant.

### 16.2 What a row may offer

- `state: "denied"` **with** a non-empty `grant_folder` → a grant button.
- Every other state → the `detail` sentence and **no button**. Opening a folder
  cannot download an evicted file (`not_downloaded`) or conjure a missing one.

### 16.3 The grant flow is two steps, and the second is the user's

1. **Open** — `shell.openPath(grant_folder)` via Electron. Not
   `window.open("file://…")`: Obsidian raises an external-application warning for
   `file:` links, and a permission button that greets the user with a phishing
   warning is a button they will not press. A failure to open is reported as
   itself; the button stays available.
2. **Re-check** — a separate button the user presses after answering macOS.
   Automatic re-probing races the grant: the check returns while the system
   prompt is still on screen and reports "still denied" before the user has
   answered.

The re-check calls `wiki plugin access` again and matches the row by `path`.

- `ok` → the row's state badge and detail both change to say so. A badge left on
  `denied` beside "Incurator can now read this folder" is the row contradicting
  itself.
- `denied` → the message must name the responsible-process trap: the grant may
  have landed on Obsidian rather than on the backend.
- no answer from the backend → reported as "could not re-check", **never** as a
  denial.

### 16.4 Layout

Rows stack; they must not reuse the Overview path grid. Grid columns are sized
from content, and these paths are long unbreakable strings — in real Obsidian
that collapsed the label column to one character per line and pushed the grant
button outside the modal. Paths and details wrap with `overflow-wrap: anywhere`.

### Knowledge admission and provenance

The optional positive integer `--max-items` on `wiki plugin context fetch`
bounds initial admission after ranking alongside the token ceiling. An absent
option preserves token-only admission. Surplus items retain expansion handles
and the original snapshot. The sidebar opts into twelve on matching backend
builds. A locally shortened prompt reports partial coverage and remaining
count separately from backend omissions. Never infer semantic consistency
from a transport success, an empty legacy list or a live locator. Verify
reports the scope of recorded checks and preserves source and formula states.
For a short referential follow-up, search may use the immediately previous
user question under unchanged, unambiguous Markdown or document-free scope.
Never borrow an attachment, assistant text or another conversation. Session
loading can reuse parsed JSON while retaining the commit-time revalidation.

An asynchronous backend version result is valid only for the checked
command, argument list and repository. A changed launcher must confirm a matching build before a mode-specific
fetch. Legacy calls without a mode can use token-only admission. A failed lookup never
triggers a second paid request to discover compatibility.
Cache a matching build for the same launcher. Recheck a mismatch on the
next requested lookup so an in-place backend update can take effect.
With the backend disabled, the sidebar and Quick Query send only the
fixed lookup-unavailable notice for a requested automatic lookup.
Do not consult the backend or reuse cached evidence. Off and turns that
intentionally skip retrieval stay quiet. Keep supplied context available.

A Send owns the activated session ID and its in-memory transcript. After
the initial write, confirm the merged session still contains the submitted
turn before clearing the input or calling the provider. If a sync tombstone
or a newer transcript won, show the selected surviving chat without writing
the prior transcript there. An explicit chat switch takes precedence over
a pending save. Follow-up search requires a complete prior answer. Mark
interrupted partial output in the displayed text without adding stored fields.

Historical citation hints for an eligible follow-up intersect the preceding
answer's visible typed references with its original sidebar pack, in the
same workspace and live message identity. Never reuse claim text, infer
current validity, or treat an absent fresh result as a retraction.

### Deep evidence selection (v0.87.2)

For a method question naming a single paper, Research and Discovery can
reserve verified topical paragraphs alongside a populated graph without a
second vault-wide ranking. An existing ranking stays available. Missing or
ambiguous evidence takes the normal lookup path. The retrieval trace marks
a successful named PDF lookup with `named_pdf_items`, the number of
candidates before slot and token limits. Keep navigation and policy checks
on the original span. Standalone preprint references and figure labels
yield to method prose without discarding the only available evidence.
Explicit reference and figure questions retain their ranking.

### Comparing a project method with a paper (v0.87.5)

Research and Discovery start workspace lookup and evidence retrieval in
parallel. After selecting the usual notes and their excerpts, the sidebar
may refocus one secondary undated note on the point where the project
and paper overlap. The leading match, explicitly named files, dated
experiments and numeric requests retain their original passages. Neither
the selected files nor their order, scores and excerpt limits change.
Numeric requests include measurements with attached units and counts
with Korean counters. Retain a digit-leading term already present in
the working excerpt even for an unfamiliar unit. A requested response
length absent from the excerpt does not constrain this check.
A dimensional label or a model identifier containing
digits can still participate in the comparison.

Use only fresh, source-supported original text with an exact PDF page
and matching span identity from a single paper in this turn's initial
evidence. Count both exact `source_span` and `search_hit` originals when
checking for a single source. Ignore graph descriptions, titles and
source labels. A candidate
needs multiple distinct terms from the opening question and additional
terms from the paper in the same window. Keep all terms shared by the
question, previous excerpt and original paper. Preserve requested phrases
that appear only in the project, including names of operations absent
from the paper. Match Korean project phrases across attached particles.
Require an increase in
distinct matched terms over the existing excerpt. Preserve the existing
excerpt when that support is absent or the best gain is tied across
separate passages in one note or in different notes. Report verbatim workspace
text and its own one-based line range. Shared terms are a reading aid
and do not establish agreement, a contradiction or a new result.
No second lookup runs and project text stays out of backend queries.
Off and Search do not use this comparison.
