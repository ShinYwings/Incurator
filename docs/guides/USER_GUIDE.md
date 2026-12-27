# 📖 User Guide: Master the Incurator

This guide provides technical details on how to operate the **Curator Engine** and manage your knowledge DAG. For the design philosophy and motivation behind the system, see [Project Philosophy](../philosophy/ABOUT.md). For a feature overview, see the [README](../README.md).

---

## 📋 Prerequisites

Before installing the system, ensure the following tools are installed:

1.  **Python 3.10+**: The core logic is written in Python.
2.  **Terminal**: All commands are executed within a CLI environment.
3.  **Note Editor (Obsidian Recommended)**: The primary tool for visualizing and editing your knowledge base. While any text editor that supports Markdown can be used, the system is optimized for Obsidian's link structure and plugin ecosystem.
4.  **Node.js**: Required for building the Obsidian plugin and plugin development tooling. (Note: `./setup.sh` handles the installation of Node.js, Ollama, and the backend package automatically, while `wiki init` handles the plugin installation.)
5.  **Curator Engine Backends**: At least one model backend is required, supporting both local and cloud providers.
    - **Local LLM (Ollama)**: Provides strong privacy and offline capabilities with no additional cost. (Requires VRAM)
    - **Subscription Services (Providers)**: Leverages external engines like Antigravity, Claude, and OpenAI. These do not consume local VRAM and offer high reasoning performance. (Note: Standard universal models are sufficient for the curation phase; high-cost reasoning-only models are not strictly required.)
    - **Flexible Configuration**: You can configure either type as your **Primary** or **Fallback** engine. For example, you can use a local model as primary and a cloud model as failover, or vice versa.

> [!NOTE]
> **Verified Development Environment**
> This system has been fully tested and validated in the following environment:
> - **Interface**: A **CLI-only** engine. You can operate it directly in the terminal or leverage it within your **IDE (antigravity)** agent environment.
> - **Early Development Environment**: Incurator is in its early stages, and all experiments and validations were conducted by the developer using the **antigravity** agent environment. As a result, some internal logic may be unintentionally tailored to that specific environment. If you encounter issues in other agents or IDEs, we highly encourage contributions that generalize these environment-specific logic parts.
> - **Hardware**:
>   - **Linux**: NVIDIA GeForce RTX 4070 Ti 12GB, RAM 64GB
>   - **macOS**: Apple Silicon (8GB RAM environment tested)
> - **Minimum Specs & Hardware Performance**: 
>   - Local search defaults use Qwen3 0.6B embedding and reranker GGUFs through `llama-cpp-python` (about 1.28GB of model files before runtime overhead). Incurator unloads configured Ollama LLM models before loading these search models to reduce VRAM pressure.
>   - **When using a Local Model (Ollama) for chat/curation**: Additional VRAM is required based on the model size (e.g., ~10GB total for an 8B model, a margin of at least 2GB over the model size is recommended).
>   - **When using a Cloud Model (Antigravity, Claude, etc.)**: local VRAM pressure is lower, but DB-native FTS5 search still runs locally.
>   - While CPU+GPU offloading via Ollama is possible, it is extremely slow and may make practical curation difficult. We strongly recommend an environment where the entire model can fit into VRAM.

> [!TIP]
> **Multi-Device Synchronization**
> If you plan to use the same vault across multiple devices, we strongly recommend using **Syncthing**. Synchronizing the database (SQLite) files while they are being actively modified can lead to data corruption. You should use Syncthing's **Ignore** feature to exclude frequently changing DB files from synchronization. Refer to the [Sync Ignore Guide](./SYNC_IGNORE_GUIDE.md) for detailed instructions.

---

## 🧭 Incurator Operational Principles

To maintain the powerful performance of Incurator and manage your knowledge safely, we recommend following these principles:

-   **Single Source of Truth**: Instead of running `wiki init` in multiple project directories to create small, fragmented knowledge bases, maintain **a single main vault** where all your knowledge is aggregated. A dedicated **Curator** resides in every folder initialized with `wiki init`, and knowledge truly **Increments** and yields new insights only when it is concentrated and organically connected in one place.
-   **Persona-based Vault Segmentation**: Only operate separate vaults if the 'perspective' or 'expert persona' you want for your knowledge management is fundamentally different (e.g., a STEM expert vs. a Cooking expert). Since a single Incurator instance runs one Curator at a time, excessive fragmentation hinders knowledge connectivity.
-   **Respect the AI Space (AI-only Space)**: The `.curator/` folder is an 'AI-only space' designed exclusively for agents and the system. It is a high-density data network intentionally structured to be difficult for humans to read or edit. Manually modifying files here can break the integrity of your knowledge graph, so avoid touching it directly.
-   **Integrity Verification**: Run `wiki sync` to verify structural and logical integrity and apply supported repairs. Do not manually edit generated files under `.curator/Collections/`; they are disposable projections, not an input channel for DB changes.
-   **Observable Degradation**: Optional helpers may fall back when a model, external tool, parser, or maintenance step is unavailable, but the failure is not silently treated as success. Existing command/tool surfaces report a warning where supported, while MCP-internal diagnostics go to logs rather than protocol stdout.
-   **Workspace Flexibility**: While your knowledge Library (Vault) should be centralized, your **Workspaces** (where you do the work) can be located anywhere. Connect any project folder or working directory to your central main Vault to consume its knowledge. The Curator lives in the "Library" (Vault), and the Artist lives in the "Studio" (Workspace). You have one Library but can have unlimited Studios.

---

## 🚀 Quick Start

### 1. Installation
Run the installation script to set up the environment and build the necessary components:
```bash
./setup.sh
```

Setup also provisions a `wiki` alias in your `~/.zshrc` and `~/.bashrc`, pointing
at this repository's `.venv/bin/wiki`. Open a new shell (or `source` your rc
file) afterwards to pick it up. Re-running setup rewrites that alias rather than
adding a second one, so a stale or wrong alias is repaired automatically. Skip
this step with `INCURATOR_SKIP_ALIAS=1 ./setup.sh` and call
`<repo>/.venv/bin/wiki` directly instead.

If setup warns that another `wiki` is earlier on your PATH, resolve it — the
alias fixes interactive shells, but scripts and non-interactive shells resolve
the bare name from PATH and would still get the other install. Note that an
editable install (`pip install -e`) reports the version it was first installed
at while running current code, so a stale version string there does **not** mean
stale behavior.

### 2. Initialize a Vault
Choose a directory to serve as your knowledge vault and initialize it:
```bash
wiki init <path/to/your/obsidian-vault>
```

During init, a short interview sets up the **Curator persona** — the vault-wide expert identity that governs how knowledge is synthesized and verified. The wizard asks the first question immediately, labels single-select and multi-select questions, accepts comma-separated numbers on multi-select questions such as verification sources and artifact types, and exits as soon as the final persona JSON is saved. The result is saved to `.curator/settings.yml` and applied automatically on every `wiki sync` and `wiki query`.

#### 📂 Vault Directory Structure
Running the `wiki init` command initializes the following structure for knowledge management. Following the philosophy that knowledge is most effective when stored in different forms for machines and humans, Incurator strictly separates human-readable spaces (Root) from the AI-only spaces (`.curator/`) via physical directory separation.

During initialization, Incurator also tries to register the vault's `VAULT_ROOT`
in known local MCP client config files (Gemini/Antigravity and the vault-local
Claude config). These writes are best-effort: initialization still succeeds if a
config file is missing, malformed, or unwritable, but the CLI prints a warning
for each skipped target.

```text
<vault_root>/
├── .obsidian/         # Obsidian configuration and plugins
├── 00_System/         # User-defined folders (e.g., sandbox, inbox, daily, etc.)
├── 01_Workspaces/     # [Artist Space] Project-specific studios (See structure below)
├── 02_Wiki/           # [Human Space] Human-verified and promoted knowledge
├── 03_Notes/          # [Source] Original human notes (Immutable/Read-only)
├── 04_Resources/      # [Source] External references and literature (Immutable)
├── 05_Assets/         # Media assets (images, PDF attachments, etc.)
├── 06_Archives/       # Archives for deprecated or old sources
├── .curator/          # [AI Space] Core system data and SQLite DB (AI-only Space)
│   ├── settings.yml   # Vault-scoped portable settings (persona, sync policy, etc.)
│   ├── state.sqlite   # Deduplication hashes, provenance, run history
│   ├── index.md       # DAG routing table (Mapping of all node IDs)
│   ├── ledger.md      # History of HITL corrections and promotions
│   └── Collections/   # Knowledge Layer (DAG) Storage
│       └── 04_Synthesis/   # [L4] Shared corpus-wide synthesis nodes (SYN-, derived projection)
├── .gitignore         # Git ignore rules (auto-generated)
└── .stignore          # Syncthing ignore rules (auto-generated)
```

> [!NOTE]
> While `01_Workspaces/` is typically located inside the Vault, you can also connect and operate project directories physically located outside the Vault as workspaces.

> [!TIP]
> For detailed ignore patterns and synchronization best practices, refer to the [Sync Ignore Guide](./SYNC_IGNORE_GUIDE.md).

### 3. Register Knowledge Sources
Send your raw files (PDF, Markdown, HTML, Text) to the Curator for registration.
```bash
wiki add <file>
```
This command performs **Knowledge Ingestion and Refinement (L1-L3)**: it parses raw data to generate L1 Contexts, L2 Atoms, and L3 Concepts.

### 4. Use Knowledge (Query) & Curation
When you ask a question, the system answers through the dynamic **Curation lens**
over the refined DAG (L1–L4). There is no per-workspace Exhibition file to
generate; the shared **L4 Synthesis** layer is built automatically by `wiki build`,
and curation selects/recombines L3/L4 nodes at query time (never stored).

> [!NOTE]
> **Manual pipeline execution**: `wiki query` and `search_curator` are retrieval-only operations — they do not automatically ingest or process pending sources. Run `wiki add` to register new files, `wiki build` to construct L2–L4 layers, and `wiki sync` to verify DAG integrity before querying.

To refine the knowledge graph (L2 Atoms → L3 Concepts → shared L4 Synthesis):
```bash
wiki build
```

Each L3 report carries its own source IDs into synthesis. Every new L4 insight
must explicitly cite at least one eligible span. An empty or invalid reply
leaves the previous layer and its pages intact. Search hides a stamped layer
when its inputs have changed. A build with no ready reports clears that layer.

- **L4 Synthesis**: corpus-wide, cross-cutting insights distilled from the community reports — shared and workspace-independent.

> [!TIP]
> **One-shot update**: instead of running `wiki add`, `wiki build`, and
> `wiki sync` by hand, run `wiki update` to do the whole pipeline
> (discover → L1 → L2/L3 → vector embeddings → verification) synchronously in a
> single step.

---

---

## 📚 Knowledge Ingestion

Once your vault's physical structure is ready, it's time to inject your fragmented knowledge into the system.

Incurator's ingestion process consists of two stages: **Organizing files (Organize)** and **Summarizing and refining them into knowledge layers (L1–L4) (Ingest)**. The data collected here becomes shared Synthesis and is selected by the dynamic workspace/query lens when you use it.

### Step 1: Organize Files
First, place your original files (PDF, Markdown, HTML, images, etc.) into the appropriate folders within the vault based on their nature.
- `03_Notes/`: Your own notes and thoughts.
- `04_Resources/`: External papers, articles, and literature.
- `05_Assets/`: Attached images or data files.

### Step 2: Register Structural Knowledge (L1)
Once the files are organized, command the Curator to register their structural L1 context.

```bash
# Register a specific file within the vault
wiki add 03_Notes/my_note.md

# Omit the argument to scan the entire vault and register all changes at once
wiki add
```

With this command, the Curator parses the raw data and immediately records structural L1 state in `state.sqlite`. L1 adds an English `Source Guide` with section/page previews for quick recall, inlines raw `Source Sections` for small/medium documents, and uses on-demand raw-source reads for large documents. It also emits a derived CTX Markdown projection under `.curator/Collections/01_Contexts/` for inspection; parser-generated same-document heading links are rendered as plain text there so generated CTX pages do not create broken wikilinks. That projection is disposable; the DB remains authoritative. Run `wiki build` separately to queue or compile L2 Atomic Facts and L3 Concepts.

The backend installs PyMuPDF and PyMuPDF4LLM below 2.0 to open PDF pages and convert them to Markdown. [PyMuPDF4LLM 2.0](https://pypi.org/project/pymupdf4llm/2.0/) is an empty transition package.

PDF text parsing does not invoke pymupdf4llm's implicit host Tesseract OCR;
image/scanned-page extraction uses the explicitly configured vision model.

> [!TIP]
> If no file or directory path is specified for `wiki add`, the Curator scans all configured source directories (e.g., `03_Notes`, `04_Resources`) to automatically find and batch-process new or changed files.

- You can check the list of registered sources with `wiki source ls`.
- To recursively register all files within a specific folder, use the `-r` option.

Once your knowledge is safely registered in the vault, it's time to set up your own "Studio" to actually use it for specific projects.

---

## 📄 External PDFs And Reference Mode

External files such as research PDFs owned by Zotero, iCloud, Syncthing, or a browser download folder can be connected to Incurator in two ways.

> [!WARNING]
> **Zotero uses two different directories, and only the second one holds the
> PDF.** Getting these confused is the fastest way to misread the failure below.
>
> | | What it is | What it is for |
> |---|---|---|
> | **Data directory** — `~/Zotero` by default | `zotero.sqlite` and the profile's `prefs.js` | The *index*. Resolves `zotero:<key>` to a file and records where attachments live. This is why one configured path is enough for discovery. |
> | **Attachment directory** — wherever you pointed Zotero | The actual PDF bytes | Zotero's *Linked Attachment Base Directory* (`extensions.zotero.baseAttachmentPath`; ZotMoov uses `extensions.zotmoov.dst_dir`). Commonly iCloud Drive, Dropbox, or an external volume. |
>
> **They are separate macOS permission grants.** Being able to read `~/Zotero`
> tells you nothing about whether the attachment directory can be opened — and
> that split is exactly the failure:
>
> ```
> parse failed: Cannot parse PDF MultipleViewGeometryHartley - .pdf:
> Failed to open file '/Users/…/Mobile Documents/…/MultipleViewGeometryHartley - .pdf'
> ```
>
> Discovery worked, so Incurator knows the file's exact path. Opening it was
> denied. macOS permits `stat` and refuses `open`, so the file's existence and
> true size are visible while not one byte is readable — and the message reads
> like a corrupt PDF for a file that opens perfectly in Finder.
>
> **This is not a cloud-storage question**, which is the natural assumption.
> Measured on macOS 15:
>
> | Folder | Reachable without a grant? |
> |---|---|
> | `~/Zotero` | yes |
> | `~/Documents`, `~/Desktop`, `~/Downloads` | **no** |
> | `~/Library/Mobile Documents` (iCloud Drive) | **no** |
> | `/Volumes` (external / network drives) | top level yes, individual volumes may prompt |
>
> An attachment directory under `~/Documents/Zotero` is blocked with no cloud
> involved anywhere — which is the point: what matters is *which folder*, not
> whether it syncs. Dropbox, Google Drive, and OneDrive expose their folders
> under `~/Library/CloudStorage`, which was reachable on the machine measured
> above; treat any specific setup as unknown until it fails, rather than
> assuming it matches iCloud Drive.
>
> **To fix it**, grant access to whichever application runs Incurator:
> System Settings → Privacy & Security → **Full Disk Access**, then enable
> **Obsidian** (for plugin-driven ingest) and/or your terminal app (for `wiki`
> on the command line). Restart the application afterwards — a grant does not
> reach an already-running process.
>
> Incurator cannot request this for you: macOS has no API to ask for a folder
> grant, and a background process gets a silent denial instead of a prompt.
>
> **From v0.61.0 it at least says so.** A refused file no longer reports as
> missing or damaged. `wiki status` lists the affected sources once, grouped by
> the folder to grant:
>
> ```
> 4 source file(s) exist but cannot be read. They are not missing or damaged —
> this process lacks permission.
>   grant access to /Users/you/Library/Mobile Documents
>       04_Resources/References/MultipleViewGeometryHartley - .md
>       …
> ```
>
> and an ingest that hits one says `Not permitted to read <path> — grant access
> to <folder>` instead of `Cannot parse PDF`.

### 1. Reference Mode

The file stays in its original location while the Incurator backend registers it
as a tracked source. This is the default for PDFs opened from Zotero, iCloud,
Syncthing, browser download folders, or other external locations.

- The backend calculates the content hash and records a source entry in
  `state.sqlite`.
- `04_Resources/` receives a small markdown reference stub, not a copied PDF.
- Re-referencing the same external document never creates a duplicate stub. The
  backend keys each reference by its stable `logical_source_id` (for Zotero,
  `zotero:<attachmentKey>`) and reuses the existing stub — even if the
  `state.sqlite` row was lost and only the stub file survives on disk, so you no
  longer see a `<name>-2.md` twin appear under `04_Resources/References/`.
- Zotero references persist only `zotero:<attachmentKey>` and content hash.
  Whenever the PDF is opened, the backend resolves the key through this
  device's Zotero database. No resolved PDF path is stored in `.curator/`.
- Other external references persist `@<root_key>/<relative-path>`. The
  device-specific root value exists only in repo-local
  `.cache/config/config.yml`.
- These are the only supported locator forms. Incurator exposes no
  `wiki paths` migration command and normal commands such as `wiki status` do
  not convert pre-v0.29 absolute source rows. Rebuild an unsupported legacy
  device-local DB from current source/sync state before using this release.
- v0.33.0 also removes automatic pre-v12 `state.sqlite` migration shims. Peer
  JSONL snapshots must be current-schema exports with an `export_id`, source
  `sync_key`, and source `updated_at`; malformed legacy snapshots are rejected
  instead of being partially imported.
- From v0.82.7, opening a database written with a newer schema fails before
  backend schema setup instead of overwriting its version. Upgrade the backend
  to a compatible release; do not edit the database's version stamp to bypass
  the error. An inconsistent version stamp also fails without automatic repair.
  Before a schema-changing migration, stop existing writers and upgrade the
  backend/plugin installations that use that database. Older installed binaries
  do not gain this protection until upgraded.
- Version 0.88.0 requires [explicit adoption of schema 15](PROMPT_MIGRATION.md)
  for existing databases.
  Ordinary startup stops with migration guidance instead of converting data.
  Rehearse against coherent copies of the database and saved sessions first.
  If first-time creation of an empty database is interrupted, retry the same
  command. The schema and version stamp are saved together. An existing
  database with a missing or empty stamp still requires investigation.
  Prompt retention protects live producers and retained knowledge/query/chat
  references. A valid offline owner can restore its full recorded diagnostics
  after retention eviction; ordinary explicit deletion remains distinct.
  The cap still applies only to unreferenced history. Historical links whose
  evidence is already missing remain visible as unresolved, not reconstructed.
- Automatically generated reference stubs do not include absolute PDF paths by
  default, so they can safely synchronize to another device whose external PDF
  library lives elsewhere.
- If iPad annotations or an external app change the PDF bytes, the backend
  should detect this as Hash Drift.
- If the file moves, the backend may rediscover it inside configured external
  roots, but final rebind must happen only after human approval.

### 2. Copy Import

Copy Import is an explicit exception for files that should become
vault-managed resources. The PDF is copied into `04_Resources/`.

- PDFs do not belong in `03_Notes/`. `03_Notes/` is for human-authored notes.
- If the active note is `03_Notes/Vision/Foo.md`, the default destination is `04_Resources/Vision/Foo/<pdf-file>.pdf`.
- If no linked note exists, the fallback destination is `04_Resources/Inbox/<pdf-file>.pdf`.
- Existing files are never overwritten. Same-hash files reuse the existing source; same-name but different-hash collisions require a suffix or a user-selected destination.

The Obsidian plugin may answer immediate questions about an open PDF using viewer context, but durable source tracking, page provenance, and long-term RAG belong to the Incurator backend.

---

## 🎨 Workspace Management

Workspaces are the **Studios** where the **Artist** (Human + Agent) performs actual project work.

> [!IMPORTANT]
> **Location Freedom**: A workspace does not have to be located inside the vault (`01_Workspaces/`). Any **project directory** on your filesystem can be turned into a workspace connected to the Curator by running `wiki workspace init`.

### 🏗️ Connecting Your Agent to Curator

Run the following command from any project directory to connect Curator to your agent:

```bash
wiki workspace init <path/to/workspace> --agent <agent>
```

Choose `--agent` based on your agent runtime:

| Agent               | `--agent` value | Rule file                  |
| ------------------- | --------------- | -------------------------- |
| Claude Code         | `claude-code`   | `CLAUDE.md`                |
| OpenAI Codex        | `codex`         | `AGENTS.md`                |
| Antigravity         | `antigravity`   | `AGENTS.md`                |
| No agent (CLI only) | `none`          | —                          |

`--project` sets a unique project slug (defaults to the directory name).

`workspace init` installs the top-level rule file for the selected agent only.
Codex and Antigravity both use `AGENTS.md`, so whichever runtime you select owns
the managed Curator block in that file. `CLAUDE.md` is written only for
`--agent claude-code`. The generated block contains Curator navigation rules
only; it must not import Incurator repository development workflow files such as
release plans, roadmaps, or agent inboxes. The `vault_root` field inside
`curate.yml` records where the vault lives. It is written **relative to the
workspace directory** (e.g. `../..` for a workspace under `01_Workspaces/<proj>/`)
so the synced `curate.yml` stays valid across devices whose vault is mounted at
different absolute paths; an absolute path also works. When the MCP server runs,
the per-device `VAULT_ROOT` env var is authoritative and overrides this field —
`vault_root` is only the fallback consulted for standalone tool calls. Re-running
`workspace init` heals a genuinely stale `vault_root` to the portable relative
form but leaves any value that already resolves to the current vault untouched.

> [!TIP]
> **How the System Detects the Workspace**:
> The Curator identifies the "current" workspace by searching for a `curate.yml` file in your **Current Working Directory (CWD)** or its parent directories. You do not need to specify the workspace on every command.

---

### 🔄 What Happens at Init — Three Scenarios

`wiki workspace init` detects the current state of the target directory and adapts:

#### Scenario 1: Empty directory

Everything is created from scratch — `curate.yml`, agent rule file, and Curator-managed files under `.agents/curator/`.

#### Scenario 2: Existing agent setup (no Curator yet)
The directory already has agent rules (`CLAUDE.md`, `AGENTS.md`, etc.) but Curator is not wired in.

Incurator uses its own LLM to read your existing rule file and integrate the Curator hooks at the right places — session start, query loop, session end — while preserving all your existing rules.

```text
Found existing claude-code setup. Integrating Curator knowledge navigation...

Proposed changes to CLAUDE.md:
  ## My Existing Rules            ← preserved
+ ## Curator Knowledge Navigation  ← added by LLM
+
+ **Session start** — call curator_check_workspace() ...
  ...

Apply Curator integration to CLAUDE.md? [Y/n]:
```

- **Y**: file is rewritten with Curator hooks integrated.
- **N**: a copy-paste prompt is printed instead, which you can give to your agent to do the integration manually.

If the LLM is unavailable, the copy-paste prompt is printed automatically and a Curator block is prepended to the rule file as a fallback.

#### Scenario 3: Curator already connected (restore / update)

`curate.yml` and the Curator runtime files already exist. The owned files under `.agents/curator/` are overwritten with the latest templates (picking up any Incurator updates), and the managed block in the agent rule file is replaced in-place. Your content outside the managed block is never touched.

---

### 📁 Files Created by Init

```text
<your_project_dir>/
├── curate.yml                           # Knowledge Requirement Specification
├── CLAUDE.md (or AGENTS.md) # Agent rule file — managed block injected
└── .agents/curator/
    ├── shared/rules.md                  # Full Curator behavioral rules
    ├── shared/sync.md                   # Sync workflow guide
    ├── runtime/<agent>.md               # Agent-specific runtime notes
    └── workflows/
        ├── workspace_loop.md            # Session workflow
        └── session_closeout.md          # End-of-session checklist
```

Files under `.agents/curator/` are **owned by Incurator** and overwritten on every init/sync to propagate template updates. Your content outside the managed block in the selected top-level rule file is never modified.

---

### Via MCP (no CLI required)

If your agent already has the MCP server connected, you can initialize a workspace directly from within a chat session:

```text
curator_workspace_init(
  workspace_path="/absolute/path/to/project",
  project="my-project",
  description="What this workspace is about"
)
```

The MCP tool auto-detects the connecting agent runtime and applies the same three-scenario logic. If the workspace already has agent rules, it attempts LLM integration automatically and returns an `integration_prompt` if the LLM is unavailable for the agent to use.

See the [MCP User Guide](./MCP_USER_GUIDE.md) for the full tool reference.

---

### `curate.yml` — Workspace Configuration Reference

`curate.yml` is the workspace-level configuration file. It tells the Curator what knowledge to stage and how to present it, and embeds the **Artist persona** that controls curation style for this project.

```yaml
project: "my-project"
description: "Knowledge workspace for my-project"

goal:
  primary: "Explain and extend this project knowledge."
  audience: "engineer"      # researcher | engineer | learner | writer | generalist
  deliverables: ["curated-context"]
  success_criteria:
    - "Every factual claim cites source evidence."

sources:
  include: []
  #  - "03_Notes/**"
  #  - "02_Wiki/my-topic/**"
  exclude: []
  reference_mode:
    allow_external: true
    require_rebind_approval: true

knowledge:
  domains: []
  topics: []
  disambiguation_keywords: []
  avoid_merges: []

output:
  format: "context-pack"
  style: "dense-technical"
  citation_style: "curator-source-spans"
  include_sections: ["Evidence Map", "Synthesis", "Open Questions"]

reasoning:
  default_mode: "auto"      # auto | local | global | explore | source-section
  allowed_modes: ["local", "global", "explore"]
  exploration_enabled: true
  max_followups: 5
  require_insight_candidates: false

verification:
  min_confidence: 0.60
  high_threshold: 0.85
  require_source_spans: true
  allow_general_knowledge: false
  contradiction_policy: "surface-and-flag"

backprop:
  enabled: true
  source_truth_policy: "never_rewrite_original_source"
  derived_insight_policy: "record_then_promote_or_patch_generated"
  ambiguous_merge_policy: "needs_review"

prompts:
  profile: "default"
  output_language: "same_as_latest_request"
  prompt_overrides: {}
```

> **v0.3.1**: the old anchor field was removed — there is no frozen
> per-workspace generated file. `curate.yml` now drives the dynamic Curation lens that
> biases query-time retrieval over the shared DAG.
>
> Workspace Artist persona tools may still maintain a `persona:` block for
> editing prompts, but the executable curation policy is compiled from the
> structured KRS sections above.

**Key fields:**

| Field | Purpose |
| ----- | ------- |
| `goal.audience` | Intended consumer of the curation output: `researcher`, `engineer`, `learner`, `writer`, or `generalist` |
| `sources.include` / `sources.exclude` | Vault-relative source scope; an omitted or explicit empty `include` list means all tracked sources, exclusions always win, and every supplied pattern must contain non-whitespace text |
| `sources.reference_mode` | External-reference policy for Zotero/linked resources |
| `knowledge.domains` / `knowledge.topics` | Workspace relevance terms used by curation and planning |
| `knowledge.avoid_merges` | False-merge guards for concepts that must remain distinct |
| `reasoning.allowed_modes` / `reasoning.default_mode` | Which retrieval routes the workspace may use and the default route preference |
| `verification.min_confidence` | Confidence floor applied by the curation lens |
| `verification.allow_general_knowledge` | Whether answers may use unstored general knowledge when evidence is missing |
| `backprop.*` | Feedback and derived-insight writeback policy |
| `prompts.*` | Prompt profile, output language, and prompt-family overrides |

> [!TIP]
> `wiki workspace init` writes the initial `curate.yml`. You can update the
> workspace Artist persona later with `wiki persona update --workspace <name>` or
> via the `curator_update_artist_persona` MCP tool.

Both the vault and workspaces are now ready. Let's see how the Curator answers your questions and collaborates with agents.

---

## 🔍 Knowledge Utilization & Curation

Now you can obtain answers or perform the final synthesis for agent consumption.

### Querying With The Dynamic Curation Lens
This is the core operational mode of Incurator. You just need to ask or converse.

Querying is **sessionless** and the same whether you are in a Workspace or the
Vault — it returns an answer + a `QTR-` trace and writes **no** vault file:
- **Workspace query**: when a `curate.yml` is in scope, its persona/KRS biases the
  Curation lens (which evidence is selected and how it is ranked).
- **Vault query**: a plain chat whose active note is not inside a workspace folder
  resolves to `default` with no KRS bias — it never binds an arbitrary project
  workspace you never opened.

**Per-request language**: The agent detects each question's language fresh (Korean, English, Chinese, Japanese, Russian, …) by Unicode script and answers in that same language, using English only as the internal search/reasoning language. The output language follows each message independently — an English question gets an English answer even if your previous question was in Korean. Language metadata is response/trace-only and is never persisted.

`wiki query` and `curator_query` read the currently compiled DAG and synthesize a sessionless answer with a `QTR-` trace. **A question that is not already in English is first converted to an internal English search query (v0.69.0)** — this costs one extra model call, and without it the route signals (which are English-only by contract) cannot match, so every non-English question landed on a narrow local lookup regardless of what it asked for. English questions skip that step and route on your own words. `search_curator` returns retrieval results without answer synthesis. Queries do not register sources, run pending L2/L3 jobs, or write a frozen Exhibition file; use `wiki add` and `wiki build` explicitly to update the compiled DAG.

**Some messages are not questions, and get no evidence.** If the classifier
judges that answering needs no stored knowledge — "translate this paragraph:
…", "summarise the text below", "rewrite this" — retrieval is skipped and the
answer comes from the message alone. The result carries the warning
`no retrieval: not a knowledge question`. This is deliberate: searching the
vault for a translation request selects evidence for a question nobody asked,
and because an empty search query falls back to your own message, it would
search for the entire pasted body.

The classifier only runs on a question that is **not already English**, for the
cost reason described above. So an English "translate this: …" typed at
`wiki query`, at the MCP tools, or at `wiki plugin query` is still searched
normally. The popover and the sidechat classify every message regardless of
language, so this gap does not affect them.

**Querying never writes to the DAG.** There is no flag that turns an answer into
a knowledge node. The `--update` flag that once created an L2 Atom from the
synthesized answer was removed in v0.44.0: it wrote an `ATM-*.md` file straight
into the derived `Collections/` projection with no database row behind it, so
the node was invisible to search, to the graph, and to every integrity check,
and the next projection rebuild dropped it. It also contradicted the rule that
backpropagation is correction-driven and independent of query artifacts. To feed
something you learned from an answer back into the graph, promote it to `02_Wiki/`
(it becomes an L1 input on the next cycle), or use the insight lifecycle
(`wiki insight list` / `show` / `promote`).

> [!TIP]
> The active workspace path determines whether a `curate.yml` KRS biases the
> query. Outside a workspace, the query uses the `default` vault scope.

If an in-scope `curate.yml` exists but is invalid or unreadable, `wiki query`
stops with a concise configuration error before retrieval. It never ignores the
selected workspace or continues with the unrestricted `default` policy. A
workspace directory with no `curate.yml` still uses the documented default.

### Agent Context Packs (Plan F target)

For agents that perform their own reasoning, `curator_fetch_context` returns a
normalized context pack instead of an answer. The pack has one `QTR-*` root trace,
one attached `RTR-*` retrieval execution, a reproducible snapshot id, explicit
budget accounting, source locators, omission reasons, and expansion/verification
handles. Future `wiki query` synthesis uses the exact same pack rather than
running a separate retrieval path.
For long search hits, the snippet and evidence include text around a
matching query term when possible. This can bring a conclusion near the
end of a note into the answer. No index rebuild is needed.

**Finding a derivation in the LLM Wiki.** Ask a local question such as
“Why does $x^T F y = 0$ hold in [[03_Notes/Geometry#Constraints]]?”
Use your registered note's path and heading. A unique note name also works.
Include the original expression in dollar signs. The search can use it
even if the English search terms omit the notation. It checks the order,
case and operators in indexed expressions. It cannot prove equivalence
under a change of variables. Specify the path if names or notation repeat.

The local answer can include the equation and a separately cited definition
from the same section. Graph explanations and semantic matches remain
available. Check the source and the claim's verification status separately.
A formula preserved in a generated claim is not proof of the derivation.
Only material already indexed in the Wiki is available to this lookup.
You can also ask about Equation (29a) if the indexed LaTeX uses
`\tag{29a}`. The last two distinct expressions or labels take priority.
A code example alone does not establish a symbol's meaning.

You can ask in plain language without a filename or a formula. For
example, ask how to update the weight of a point close to an estimated
center. Local answers can cite an indexed equation via a verified claim
or show candidate equations from the matching section. Check the separate
source link. A candidate alone cannot verify a derivation.

A natural question can match several short equations in the same section. The lookup checks the original wording as well as the search terms. Each candidate keeps its own citation. Check which expression applies to the assumptions in your question. If an English query misses the original Korean wording, the lookup can also find Korean passages sharing several terms with the question and include equations from those sections. It checks equations cited by the graph against their source passages. If a graph refresh briefly blocks the final trace write, the service can retry that write twice using the same evidence.

When a worker refreshes search after each source, it can reuse up to eight unchanged PDF span indexes in memory. It checks the linked file and its contents before reuse. For separate sidebar requests, the machine-local PDF cache keeps a replaceable copy of parsed spans per source. It is outside the synced vault. The first read after a file or parser change can still take time.

PDF registration indexes the extracted text page by page, including the abstract and other text before the first bookmark. The outline remains available for navigation. A passage spanning a section's later pages can therefore point to the page where it appears. Identical passages share one citation to the first verified occurrence. A legacy passage can still be read by its exact text hash even when its page cannot be verified. In that case the page is left blank. Pages without extracted text still need transcription.

On Apple Silicon, supported llama.cpp builds accelerate the default Qwen3 reranker with Metal. The same model can load on the CPU if Metal initialization fails. No index rebuild is needed.

On Linux x86-64 the bundled Qwen3 reranker also uses a GPU when the
installed llama.cpp runtime reports offload support. A CPU-only wheel
still uses the CPU even on a machine with a GPU. A CUDA build must match
the machine's GPU and driver. Check the service environment with
`.venv/bin/python -c "import llama_cpp as l; print(l.llama_supports_gpu_offload())"`.
A positive result indicates runtime capability. Model initialization can
still fall back to CPU. Query embeddings stay on CPU in either case.
The default setup keeps an existing working runtime.

On supported Apple Silicon Macs, `wiki build` and `wiki reindex --embed`
can also use Metal to embed document chunks with the default Qwen3 0.6B
Q8_0 model. Query embeddings stay on the CPU. If Metal fails or returns
invalid vectors, indexing retries the affected batch once on the CPU and
continues there. Completed batches are reusable. If a batch still fails,
check the warning and run `wiki reindex --embed` again after resolving the
problem. Small numerical differences can change the order of near ties.

Lexical search leaves your local models loaded. Vector-only searches skip
the reranker. Default Qwen3 embeddings use less working memory while keeping
the same input limit. Search skips a stored vector when its chunk or upstream
dependencies have changed. Run `wiki reindex --embed` to refresh stale rows.

After syncing a vault from macOS to Linux, the same Markdown filename can
have different Unicode spellings (NFC and NFD). If long passages appear as
short previews, run `wiki reindex --embed` on the affected device. Search
can recover the full passage and link to the registered file when the two
spellings identify a single source and the passage hash matches. It leaves
the note and its stored source history intact. If the spellings refer to
different files, search does not choose between them.

Search checks the registered file revision even for short passages. If
the file changed, became an external reference or has conflicting owners,
Search withholds the unverified link and marks the evidence as stale.
When the file and text match but the heading is uncertain, the link
opens the file without jumping to that heading.
Invalid frontmatter affects only that note. A fenced code example remains
excluded from equation search even if it was previously indexed as prose.

For a moved Markdown note, search can recover full text when the registered
file, its contents and the original passage still match uniquely. If the
parser now splits an unchanged note differently, a complete code or section
block with the original hash can still be read. Ambiguous or changed text
keeps the preview warning. Verified moves point to the current file. A
recovered block without a verified heading links to the file, and text
inside a code fence stays out of exact equation results. Reindexing leaves
your Markdown files intact.

If a passage repeats in a moved note or its heading has changed, Search
can still link to the verified current file. The link opens the note
without jumping to a section. The passage stays marked as stale until its
exact location can be verified.

In a restricted workspace, Search can recover equations from a moved
Markdown section only when both paths are allowed, the old file is gone
and the current note and its passages can be verified. Recovered citations
open the current file.

The local reranker reads one relevance score for each passage. If the
runtime cannot supply a valid ranking, the search uses its combined
keyword and vector results and reports the reranker failure.

If Korean query translation fails, local search can surface one equation
directly cited by a leading graph result. When the first result is a
Markdown paragraph, it can also retrieve a verified equation from that
note among the next already ranked candidates. These are source candidates.
Check their assumptions before applying them. The translation warning remains.
A directly ranked display keeps priority even if the preview is shortened.
A note removed during search leaves its original position unavailable.

Hybrid search shares database reads within each ranking phase and checks
the evidence again after scoring. This keeps the full candidate budget.
A compiled report that lost its supporting claims cannot serve as evidence
just because its text is still indexed. Global search checks L4 against
the same complete set of supported reports used to select L3 results.

When no usable graph summary is available, global search honors the original
note or equation reference and the workspace source filters. If sources
change while you inspect a result, refetch the evidence before expanding
or verifying it. Concurrent feedback stays attached to the original answer.
During a graph refresh, obsolete reports and synthesis results are excluded
even if the search index still contains their text. A finalized answer can
sync to a peer that received the initial search trace earlier.
If a retired community returns after a sync, the rebuild reuses its text
only when the underlying evidence still matches.

When compiling long PDFs and Markdown, span registration and claim checks
share database connections in batches. A final unreadable graph response
can trigger two smaller requests once. Each half must pass its evidence
checks before the source can publish. A normal retry can reuse validated
work. Earlier discarded claims with missing source spans still appear in
`wiki lint` but no longer block unrelated work when their inactive ownership
is proven. Existing failed jobs require a retry. Updating the software
does not reprocess your documents.
Code examples stay separate from displayed equations. Recompiling a
section that mixed them may extract that section again. Graph relations
require cited evidence from their own batch even after a retry.



**The pack says which curation lens built it, and carries the vault persona**
(v0.75.0). When you ask from inside a workspace, that workspace's `curate.yml`
narrows what the answer may draw on — which folders, which retrieval routes. The
pack reports those as `policy.applied_filters`, and **an empty list means the
lens ran and narrowed nothing**, so a configured-but-inert lens reads as inert
rather than having to be inferred from the evidence.

Only settings that genuinely narrow retrieval are listed as filters. Everything
else the workspace declares appears under `policy.declared` — telling you what
was asked for without claiming the system acted on it. Routes the retriever
always admits are reported as admitted even when the workspace excluded them,
because saying otherwise would overstate the narrowing.

`persona` travels with it, so the assistant writing the answer knows the voice
the vault was set up for.

### Promoting an answer to durable knowledge
A query answer is not stored. To keep one, promote it into `02_Wiki/` (the
human-curated space) — via the plugin's promote action or the MCP
`curator_promote_insight` tool. Promotion writes only `02_Wiki/`; source truth
(`03_Notes/`, `04_Resources/`) is never touched.

---

## 🔄 Feedback Loop & Integrity Review (HITL & Sync)

Knowledge is refined incrementally through dialogue and correction.

1.  **Synthesis**: Derive new insights by engaging in dialogue with the agent in your workspace.
2.  **Feedback & Correction**: If you discover errors in prior knowledge, submit a classified correction proposal with MCP tools. Proposals do not overwrite generated nodes automatically.
3.  **Integrity Review**: Apply any approved follow-up change through its reviewed workflow, then run `wiki sync` to verify structural and logical integrity.
4.  **Promotion**: Move finalized insights to `02_Wiki/` to promote them to human-readable wikis.
5.  **Loop**: Promoted wikis are recognized as new sources in the next cycle, allowing knowledge to grow **incrementally**.

This circular flow ensures that your knowledge never stays stagnant but keeps evolving through interaction and verification.

---

## 🧾 Claim-Level Support & Compiler Integrity (v0.8.0)

From v0.8.0, every source-supported knowledge unit (L2 claim) carries an
explicit **support status** instead of being trusted just because it cites a
real span id:

| `support_status` | Meaning |
| :--- | :--- |
| `verified` | At least one verified minimal support record exists and its evidence hash matches the current source text. |
| `unchecked` | Built before v0.8.0 (or not yet validated). Visible to you, but no longer fed into new compilation until re-validated. |
| `failed` | Validation found the cited spans do not actually support the claim. Excluded from downstream knowledge. |
| `stale` | The source text behind the claim changed since verification. Excluded until re-validated. |

What this means in practice:

- **Upgrading is explicit**: current releases do not silently promote old
  claims to "verified". Unsupported pre-v12 state databases should be rebuilt or
  regenerated from a current export; a normal `wiki build` then compiles under
  the current support contract.
- **Formulas are first-class**: a claim that depends on a central formula
  either keeps the formula intact in its text or links the exact formula
  evidence. Distillation that silently drops a formula present in the source
  extraction is treated as a defect, not a summary choice.
- **No partial builds**: a compile that fails midway publishes nothing — your
  previous knowledge, projections, and search index keep serving untouched.
  For large PDFs or long Markdown files, L2 retries failed extraction batches as
  smaller source-span-preserving batches before giving up. L2 uses the active
  model's declared safe chunk budget for these batches, including CLI models
  that expose that budget as a property. That budget is used as reported — a
  small-context local model is never handed a larger default — but the pieces
  L2 splits a long section into always have a positive minimum size, so a
  mistakenly tiny budget cannot turn one document into thousands of model
  calls. If any narrowed batch still fails
  validation or the provider raises a capacity/timeout error, the run stops at
  that batch, records the failed prompt trace, and publishes no newly extracted
  L2 units.
  Re-running an unchanged build does not duplicate or mutate anything.

  **L2 extraction is resumable (v0.62.0).** The batches that finished before the
  stop are kept, so re-running the build asks the model only about the batches
  that did not. Nothing partial is ever *served* — the finished batches sit in
  the database unpublished until a run completes and publishes them as one
  generation — but they are no longer thrown away. Before v0.62.0 an interrupted
  extraction restarted from the first batch, which is how a 673-page book
  finished all 277 of its batches twice and lost both.

  Resume stops at the source text. If you edit the source, or anything causes it
  to be re-read and re-split, the pieces the model was asked about are different
  pieces, and the whole source is extracted again — correctly, since its content
  changed. The same applies if you switch provider or model, since the batch size
  depends on the model's context budget.
  On a CLI backend that supports it, L2 now asks for a **value rather than
  prose**: the extraction schema is sent to the model so it returns a structured
  object directly. Before v0.60.0 the model was free to answer a JSON request by
  *writing a program* to build the answer — two large books failed mid-run when
  the CLI tried to shell out to `python3` and was correctly denied. Nothing about
  this widens what a model is allowed to run; native output still does not
  prevent the model from requesting a tool. If agy denies a tool and returns
  no answer, the backend reports that refusal even when the CLI says SUCCESS.
  Graph extraction retries the original batch through its existing retry limit
  and reuses previously validated batches. Recovered answers and valid empty
  extractions remain accepted; incomplete graphs are never published.
  If the provider refuses with a rate limit, the job is **not** restarted
  immediately: the queue is left untouched and `wiki jobs run` tells you roughly
  how long to wait. Before v0.62.0 this mattered a great deal, because restarting
  a large source re-spent the whole budget before reaching the step that was
  refused — measured on a 673-page book, twice, at about 90 minutes discarded
  each time. Resumable extraction removes most of that cost: a refusal at the
  compile step now keeps the extraction, so the next attempt goes straight to the
  step that was refused instead of re-reading the whole book. Waiting for the
  window to reopen is still the cheaper move.
- **Generated L2 stays English**: `wiki build` validates generated Atom names and
  statements programmatically. If a model writes Korean or another non-English
  language in generated L2 fields, the runner retries once and then marks L2
  failed instead of publishing those Atoms.
- **Source edits clean up after themselves**: editing, deleting, or splitting
  a source retires the claims that lost their basis (they remain auditable but
  stop appearing in answers) instead of leaving stale duplicates behind.
- **`wiki lint` audits all of it**: lint gains a Compiler Integrity section
  reporting unsupported/failed/stale claims, evidence-hash mismatches, and
  formula-status problems, and exits non-zero on release-blocking findings.

---

## 🕸️ Graph Quality (v0.9.0)

v0.9.0 turns your verified claims into a trustworthy knowledge graph. It
distinguishes when two names are really the same thing, tracks how independently
a relationship is supported, and builds community summaries that stay grounded in
exact claims (specs: SCHEMA.md §21, SYSTEM_BEHAVIOR.md §27).

What this means in practice:

- **Merges are careful and reversible**: the system never silently fuses two
  entities because their names look alike. Synonyms and abbreviations merge only
  after safety checks; ambiguous names (homonyms) are left separate until
  decided. Any accepted merge can be undone exactly, restoring the original
  entities and every relationship.
- **Authored structure is compiled directly**: internal note wikilinks, embeds,
  tags, and frontmatter wikilinks in `.md` and `.markdown` notes become
  deterministic graph topology. Display aliases and heading/block fragments
  still point to the same page; balanced nested labels, balanced Markdown
  destinations, and safe parent-relative paths work. Target encoding is decoded
  once, so a double-encoded filename is not mistaken for a different note.
  Escaped syntax, numeric-only pseudo-tags, code/comments, ambiguous targets,
  external paths, hidden paths, and traversal outside the vault are ignored
  rather than guessed. Editing, renaming, deleting, or changing a note to a
  non-Markdown type retires stale authored edges. Portable paths are
  Unicode-normalized, and importing another replica restores the exact authored
  membership of one authoritative generation per source. A source deletion
  also retires stale topology when only one remote generation remains.
- **Extracted support is counted honestly**: a relationship backed by ten
  copies of the same source counts as one independent confirmation, not ten.
  Re-running a build accumulates genuine support instead of overwriting it.
- **One independent source is enough to build knowledge (v0.43.0)**: an
  extracted relationship becomes *active* — eligible to ground a community
  report — once **at least one** genuinely independent source asserts it. Only a
  relationship with **no** verified support stays quarantined as `unsupported`.
  So a vault of distinct papers, where each fact is stated by exactly one of
  them, builds concepts and reports normally.

  Before v0.43.0 this required **two** independent sources. Because the lineage
  hash already collapses copies (above), that rule excluded no duplicates — it
  excluded every fact only one paper states, which in a personal research vault
  is nearly every fact, leaving the graph almost entirely quarantined and L3/L4
  empty. Corroboration is now a confidence signal on top of an active
  relationship rather than the gate that admits it.
- **Authored structure is not a factual citation**: active authored edges can
  connect graph neighborhoods, but only independently supported extracted
  relations can ground community-report facts. An authored-only component does
  not generate a fabricated factual report.
- **Removed authored structure leaves no search ghosts**: retired authored
  relations and authored note/asset/tag entities with no active edge disappear
  from graph search after recompilation or explicit source removal.
- **Weak extracted edges are quarantined, not hidden**: self-loops, contradictions,
  unsupported edges, and risky "bridge" links are set aside with a stated reason
  and a condition for re-admission — they never quietly shape your community
  summaries. Only active relations shape graph topology, and only supported
  extracted relations ground report facts.
- **Stable, explainable communities**: the same graph produces the same
  community hierarchy every time. Community reports cite exact supporting claims;
  the old "summarize the whole cluster" fallback is gone, and outdated reports
  retire and regenerate when their inputs change.
- **`wiki lint` audits the graph too**: lint gains a Graph Quality section that
  flags references to merged-away entities, invalid active relations,
  unresolved endpoints, ungrounded report findings, and any homonym false merge,
  exiting non-zero on release-blocking findings.

  It also reports, as an INFO, **which algorithm built your communities and what
  shape they came out** — how many communities, the largest membership and its
  share, and how many are bare pairs. Today that is the permitted degraded
  `connected_components` fallback, which means the hierarchy is flat: every
  community sits at level 0. That is allowed by design; going unmentioned was
  not. The line retires itself once an approved hierarchy algorithm ships.

---

## 🧑‍🎨 Persona Setup

Incurator has two persona layers, each operating at a different level of the system.

### Curator Persona — Vault Level

Set during `wiki init` through a short interview. Stored in `.curator/settings.yml` and applied globally across `wiki sync` and `wiki query`.
The interview labels whether each question is single-select or multi-select.
Verification sources and artifact types may be answered with comma-separated
numbers; the saved persona keeps canonical English fields.

```bash
wiki persona              # Show the current Curator persona
wiki persona update       # Re-run the interview to update it
```

If you skip the interview, a default STEM persona is applied.

> [!IMPORTANT]
> **The Curator persona defines the vault's expert identity.** If you want a fundamentally different expert perspective (e.g., STEM researcher vs. Chef), create a separate vault rather than changing the Curator persona.

### Artist Persona — Workspace Level

Set automatically by the `wiki workspace init` wizard and stored in the `persona:` block of `curate.yml`. It overrides the Curator persona for that specific project, letting you control `output_intent`, confidence thresholds, and disambiguation keywords per workspace.

```bash
wiki persona update --workspace <name>   # Update the Artist persona via interview
```

Or update it from within a chat session via the `curator_update_artist_persona` MCP tool.

→ For the full `persona:` field reference, see the [`curate.yml` section above](#curateyml--workspace-configuration-reference).

---

## 🐙 Git Integration

Incurator can inspect an already Git-managed vault from Obsidian and expose the
common Git workflow through sidechat. This is designed for vaults that already
use Git and may already have scheduled commits. It uses your existing local
`git` only — there is **no GitHub CLI (`gh`) dependency** and the plugin stores
no GitHub tokens. (If you push over HTTPS, your normal git credential helper
handles authentication, outside the plugin.) The plugin does not add a manual
Commit/Push button cluster.

### Conversational Git Sync (Sidechat)

Sidechat can run deterministic backend Git commands for the active vault:

- **Status**: ask *"Are there any unpushed changes?"* or *"What's the GitHub
  status?"* to summarize branch, upstream, ahead/behind, dirty files, and
  `.curator/` ignore warnings.
- **Push**: ask *"push해줘"* or *"Push this vault to GitHub."* The backend runs
  `git push` only when the branch has an upstream and is not behind/diverged.
- **History for selected text**: select Markdown text and ask *"이 내용 예전에
  어떻게 바뀌었는지 히스토리 찾아줘."* The backend searches git history for the
  selected text or a normalized excerpt in the active Markdown file and returns
  matching commits with capped patch snippets.
- **File history**: ask for the active Markdown file's history to get recent
  commits and summaries.

Scheduled commit jobs remain compatible with this flow. Incurator's sidechat
does not need to create commits before pushing when your scheduler already does
that. A guarded commit backend primitive may exist for explicit requests, but
the default conversational workflow is status/history/push.

> [!TIP]
> **.gitignore Best Practices**
> Git decides what is tracked. Incurator stages or inspects files according to
> `.gitignore`; ignored files are not added. `.curator/` should be ignored
> because it contains generated SQLite databases and vector/search indexes. If
> `.curator/` is not ignored, the Git status result warns you instead of
> silently editing `.gitignore`.

<a id="cli-reference"></a>

## 🛠️ Core Commands (CLI Reference)

Summary of major commands following the user workflow.

### 1. Setup & Configuration
| Command | Description | When to use |
| :--- | :--- | :--- |
| `wiki init <path>` | Initializes a Curator vault. | First-time setup |
| `wiki config <key>` | Modifies model and environment settings. | Changing providers or preferences |
| `wiki status` | Checks vault health and statistics. When this vault uses the Antigravity provider, it also reports when the CLI cannot reach the vault's tools — no MCP registry, the curator server missing from it, a registered command that cannot start, a registration pointing at a different vault, or the missing `mcp(*)` permission — naming which one, because the symptom you would otherwise see is the assistant reaching for a shell command and being refused, three steps removed from the cause. Reports a **Search index** warning when the vault holds knowledge units that search cannot find — a gap nothing surfaced before v0.64.0, and one that was 61% of the corpus when it was first measured. Silent when the index is complete. Also warns when the **local database is empty but the vault still holds a sync journal** — the database is machine-local, so clearing the repo cache, moving to a new machine, or **renaming the vault** mints a fresh empty one; the warning names the journal and the `wiki db import` command that restores it. | Checking overall system health |
| `wiki persona` | Show and update the vault persona. | Adjusting curation direction |

### 2. Knowledge Ingestion & Management
| Command | Description | When to use |
| :--- | :--- | :--- |
| `wiki update` | **One-shot pipeline**: runs `add` → `build --wait` → vector embeddings → `sync` synchronously, bringing the whole vault up to date in a single command. Use `--force` to rebuild existing layers and `--no-sync` to skip the final verification. | The everyday "just make it current" command |
| `wiki add <file>` | Registers sources and compiles instant L1 Contexts (structural, no LLM) directly into the database. | Adding new information |
| `wiki build` | Compiles L2 Atoms + L3 Concepts from registered L1 Contexts into the database. Uses the configured LLM for high-quality extraction and can fall back to deterministic L3 Concepts if the provider fails. By default it queues jobs and starts a detached background daemon; `--wait` runs synchronously. Build **always (re)generates vector embeddings** when it finishes — even when no atoms changed or the queue was already empty — so search converges to vector-ready without a separate `wiki reindex --embed`. (The queue is drained internally; the `jobs` command group still exists for the background worker but is hidden from `wiki --help`.) | Deep knowledge-graph construction |
| `wiki source ls` | Lists all registered sources. | Checking collected data inventory |
| `wiki source show <id>` | Shows details and processing status for a specific source. | Diagnosing source errors |
| `wiki source rm <id>` | Atomically retires/removes the source's complete generated dependency closure and refreshes projections/search while keeping the original file. Shared graph knowledge survives only when another registered source still supports it. If the post-commit projection refresh fails, removal still reports success with an explicit `wiki sync --reemit` repair instruction. Add `--delete-file` only when you also want to delete a vault source file. | Removing an incorrect source |
| `wiki source retry <id>` | Reprocesses a failed source, including layer-scoped L1/L2/L3/L4 errors. | Retrying after a processing failure |
| `wiki source clear-graph-cache <id>` | Drops the source's staged graph-extraction batches so the next compile extracts them again. Graph extraction caches each validated batch so an interrupted run resumes instead of re-paying; this clears that cache. Re-ingesting does **not** — `wiki add --force` re-adopts the same unit rows, so the batch keys are unchanged. Costs a full re-extraction of the source's graph. | The graph for one source looks wrong and you want it rebuilt |
| `wiki source dedupe-paths` | Merges sources whose paths differ only by Unicode normalisation form. Reports by default; writes only with `--apply`. | One file registered twice after syncing between macOS and another OS |

### 2-1. Settings & LLM Backend Management

| Command | Description |
| :--- | :--- |
| `wiki config provider` | Interactively configure the LLM backend (Ollama / Claude Code / Antigravity / Codex / DeepSeek) and model. |
| `wiki config models list` | Show available models for the current backend. |
| `wiki config models use <tag>` | Directly set the model to use. |
| `wiki models ensure` | Install/refresh local search model dependencies and GGUF files. `setup.sh` runs this automatically unless `INCURATOR_SKIP_MODELS=1` is set. |
| `wiki models status` | Show local search model health, cache paths, and dependency status as JSON. |
| `wiki config get <key>` | Read a specific config value. (e.g. `wiki config get llm.primary`) |
| `wiki config set <key> <value>` | Update a specific config value. Machine-local keys such as `llm.*`, `search.*`, and `external.*` write to `.cache/config/config.yml`; pass `--local` only for portable vault-scoped keys that belong in `.curator/settings.yml`. |
| `wiki config secret list/delete` | Inspect masked local encrypted backend secrets or delete a stored secret. |

After `wiki config provider` or project-scoped `wiki config set --local`, the CLI
tries to refresh the plugin dashboard runtime snapshots immediately. If that
refresh hits an expected local failure (e.g. repo-cache `runtime/` is not writable,
`state.sqlite` is momentarily locked by the running plugin, or the merged config
cannot be parsed during `config set --local`), the config change still succeeds
and the CLI prints a warning; the dashboard can refresh again later.

### 3. Refinement & Optimization
| Command | Description | When to use |
| :--- | :--- | :--- |
| `wiki build` | Refines L2 Atoms, L3 Concepts, and the shared L4 Synthesis layer. | Building/refreshing the knowledge graph |
| `wiki sync` | Verifies integrity and performs self-healing. | Restoring consistency after edits |
| `wiki sync --reemit` | Re-emits the derived L2/L3/L4 markdown projection (ATM/CON/SYN) from the authoritative DB records and refreshes DB-native search rows. Re-emitting unchanged L4 concept links does not advance synthesis revisions. | Refreshing projections after DB-level corrections |
| `wiki reindex` | Rebuilds the DB-native search index (FTS5 + chunks) from the authoritative records. Add `--embed` to also generate missing/stale chunk vector embeddings; unchanged chunk embeddings are reused only when the configured embedder identity is available, otherwise search degrades explicitly to FTS5-only. In normal use `wiki build` already embeds automatically, so `--embed` is mainly a manual recovery path after a model/embedder change. | After model/config changes, or if search drifts |

> **`wiki sync` will refuse to rebuild `ledger.md` and `overview.md` if the local
> database looks empty while a sync journal is present** (v0.71.0). The state
> database is machine-local, and opening a missing one self-heals an empty schema
> into place — so on a machine whose `.cache/` was cleared, or after a vault
> rename (which re-keys the cache), a rebuild would read zero rows and write
> "Last curated: never" over an accurate report. When that happens `wiki sync`
> logs a warning naming the recoverable state, rebuilds only the index, and
> leaves the two human-readable files alone. Import your journal
> (`wiki db import`) and run it again.

> **v0.3.1**: The frozen-staging commands were removed. L4 is now the shared
> **Synthesis** layer (built automatically by
> `wiki build`), and curation is a dynamic query-time lens (`wiki query`).
> Corrections flow through the MCP `curator_propose_correction` tool, not by
> editing a generated L4 file.

#### Moving or deleting a source file

Obsidian lets you reorganise freely, and Incurator follows.

**Moving a file inside the vault keeps everything.** The plugin sees the move
and tells the backend, which updates the source's stored location — in all three
places it is recorded — while preserving the content hash, every layer status,
and the whole L1–L4 knowledge built from it. Nothing is recompiled. Zotero
imports move too: the stub markdown under `04_Resources/References/` is an
ordinary vault file, and its link to the Zotero item survives the move.

Past chat messages keep working as well. An agent edit block written before the
move still opens the right file, because the plugin remembers where files went.
It follows a recorded move only — never a same-named file in another folder,
which would be a different note.

**Deleting a file marks the source but keeps its knowledge.** Incurator does not
retire anything on a delete. If you delete a note by accident, or move it out of
the vault and back, the atoms and concepts built from it are still there.
`wiki lint` reports the source as missing and offers the three choices:

- put the file back,
- re-register it at its new location with `wiki add`,
- or retire it and everything derived from it with `wiki source rm <id>`.

Only the last one discards knowledge, and only when you ask for it.

> **If you moved files before v0.46.0**, the old location may still be recorded.
> `wiki lint` now names those sources explicitly so you can re-register or retire
> them.

#### When a PDF's equations are pictures (v0.49.0)

Many papers render their displayed equations and figures as **images**, not
text. The PDF parser cannot read those regions, so their content never reaches
the knowledge base — and until v0.49.0 that happened silently. One 27-page paper
in a real vault lost **158** such regions with nothing reported anywhere, so
questions about those equations simply could not be answered and nothing said
why.

Now the loss is visible in three places:

- **`wiki add` says so as it ingests**, naming how many regions were unreadable
  — but only for a source that actually lost something. A clean text-layer PDF
  prints nothing extra.
- **`wiki lint` reports affected sources**, one line each with the count and the
  sections involved. A paper with 95 unreadable regions produces one line, not
  95.
- **The L1 page keeps a `[image-not-extracted]` marker** where the region was,
  so a reader — you or the assistant — can tell "nothing was there" from
  "something was there and could not be read". Previously the gap was closed to
  whitespace and the surrounding prose just stopped mid-sentence.

To actually read those regions, set a vision model in
`.curator/settings.yml` and re-add the source:

```yaml
llm:
  vision_model: "antigravity::gemini-2.5-pro"   # provider::model
```

This is opt-in on purpose. It is a heavy, per-page model call over the whole
document, so Incurator never enables it for you — a silent VLM pass over every
PDF you add would be a worse surprise than the missing text.

Two honest limits: the reported section numbers are span section indices, **not
physical PDF pages**, and the report tells you a region *could not be read* —
never that the content is absent from the paper. Incurator does not know what it
could not read.

#### `wiki lint` and what `--fix` can actually repair

`wiki lint` is read-only. `wiki lint --fix` applies only the repairs it can
derive from authoritative data, and every issue it reports says which of the two
it is — an error it can fix, or one only you can.

The `invalid_source_path` check is the one where that distinction matters. An
Atom stores a `source_path` pointing at the source file it was extracted from,
and lint verifies that file exists. When it does not, there are three different
situations and they need three different answers:

| Situation | `--fix` repairs it? | What to do |
| :--- | :--- | :--- |
| The Atom's `source_path` is wrong, but its registered source is fine | yes | `wiki lint --fix` rewrites the field from the source the Atom's spans resolve to |
| The registered source itself names a file that no longer exists (typically a source renamed on disk without re-registering) | no | `wiki add` to register the file under its current name, or `wiki source rm <id>` to drop the stale row |
| The Atom resolves to no registered source at all | no | `wiki add` to re-register the source |

In the second and third cases the error is reported but **not** marked fixable,
because the repair would copy the same dead path back and the error would return
on the next run.

> **Filenames with accents or non-Latin characters.** macOS stores such names in
> a decomposed form (`ü` as `u` + a combining mark) while the backend stores the
> precomposed form. These are the same filename and both open correctly, but a
> byte-exact comparison treats them as different. Lint normalizes both sides
> before comparing, so a source called `…Plücker Coordinates.md` is not reported
> as missing. If you see a `invalid_source_path` error for a file you can plainly
> see on disk, that is a bug worth reporting — not something to "fix" by renaming.

### 4. Knowledge Utilization
| Command | Description | When to use |
| :--- | :--- | :--- |
| `wiki query "..."` | Gets refined answers to questions. | Using curated knowledge |
| `wiki query "..." --route explore` | Routes through the v0.3.2 curation-native orchestrator (DB graph + DB-native hybrid search) with a query trace. | Discovering connections, scoped routing |
| `wiki inspect synthesis <SYN-…>` | Exports the L4-to-L1 evidence chain for a synthesis node. Add `--json` for machine-readable output. | Proving why a generated synthesis exists |
| `wiki inspect answer <QTR-…>` | Exports the evidence chain behind a recorded query trace. Add `--json` for machine-readable output. Orchestrated queries persist one authoritative QTR containing their retrieval trace. | Auditing an answer from Sources & Trace |
| `wiki workspace init` | Initializes a workspace. | Starting a new project |

#### v0.3.2 Curation-Native Query Routes

`wiki query "..." --route <route>` answers through the curation-native
`QueryOrchestrator`. Routes:

- `auto` — let the orchestrator choose (deterministic-first).
- `local` — precise entity/fact answers grounded in source spans.
- `global` — broad synthesis leading with the shared L4 Synthesis nodes, backed by community reports.
- `explore` — discover connections (memory paths) + provisional insight candidates.
- `source-section` — answer scoped to one source's spans.

Queries are **sessionless**: they return an answer + a `QTR-` trace and write no
vault file. Durable artifacts come only from an explicit promotion to `02_Wiki/`.
Every orchestrator query persists the `QTR-` trace so the answer can later be
audited with `wiki inspect answer <QTR-…>`.

If the configured answer provider fails, times out, or returns blank output,
`wiki query` prints a concise provider error and exits with status 1 instead of
showing an internal traceback. Retrieval evidence is not discarded: the failed
`QTR-`, linked `PTR-` prompt trace, warnings, and selected provenance remain
available for `wiki inspect answer` / `wiki prompt trace`. A configured fallback
provider is attempted before the query is reported as failed.

Without `--route`, `auto` runs. Search is DB-native in v0.3.2: FTS5 lexical
retrieval, chunk-level vectors, typed query expansion (`lex`/`vec`/`hyde`), RRF,
and configured reranking over best chunks. `--mode` (hybrid|lex|vec) selects the
lower-level retrieval mode and is a separate axis from `--route`.

For a Korean question, a formula may be indexed separately from its
explanation. Vector retrieval can use highly ranked paragraphs
to find related formulas in the same Markdown section.
It uses existing embeddings. Vector mode does not run a keyword search.
The lightweight Search mode keeps its own ranking.

The bundled Qwen3 reranker can reuse the shared part of a question while
scoring its passages. It discards that state between requests. On Linux
x86-64, a GPU-enabled llama.cpp installation can accelerate reranking.
On Linux GPU, every candidate is evaluated with the complete question.
Splitting the input on that device can change close scores.
The CPU path remains available without GPU support. The new optimizations
require the default model repository and the default file in the model
cache. A matching filename in another location is insufficient.

Research and Discovery can retain an L3 report after a Markdown note moves.
In a restricted workspace, both paths must be allowed and the original
source and passage must be verified. A repeated passage or a changed
heading can still leave an uncertain citation. Check the passage in the source note
before citing it. For a moved note, the original and normalized names
must identify a single file. The original location must be empty.

Tier-2 LLM/HyDE query expansion is enabled as a recovery mechanism by default:
Incurator first checks raw lexical/vector confidence, then uses configured
expansion only when lexical hits are thin or vector confidence is low. This keeps
high-confidence searches stable while still recovering paraphrase-heavy misses.

### 4-1. Prompts & Insights (v0.3.1)

| Command | Description |
| :--- | :--- |
| `wiki prompt list [--family F]` | List registered prompt contracts (id, version, family, purpose). |
| `wiki prompt show <PROMPT_ID>` | Show a prompt's templates, validators, and output model. |
| `wiki prompt trace <PTR-…>` | Inspect a recorded prompt run (model, validator status, hashes). |
| `wiki prompt eval` | Run the offline prompt-eval fixtures (no LLM). |
| `wiki inspect synthesis <SYN-…>` | Inspect a read-only audit report for one L4 Synthesis node, including community reports, graph entities/relations, source spans, prompt traces, and warnings. |
| `wiki inspect report <REP-…>` | Inspect the source support for one L3 community report. |
| `wiki db migrate --backup-dir <new-directory> [--apply] [--json]` | Rehearse schema 14 to 15 on a private copy. Apply only with writers stopped and a fresh backup directory. See [migration and rollback](PROMPT_MIGRATION.md). |
| `wiki config set gc.prompt_runs_keep <N>` | Cap the LLM call log at `N` **unreferenced** records, newest kept; `0` keeps everything (**the default**). Records still referenced by a report, knowledge unit, entity or relation are kept regardless of the cap — deleting one silently re-bills a finished L3 report. Removal applies to every device you sync with. Live operations, graph staging, stored queries and saved turns also protect diagnostics. Retention marks permit recovery when a delayed owner arrives with evidence. |
| `wiki config set gc.sessions_retention_days <N>` | Chat retention window: `30`, `90`, `180`, `365`, or `0` to keep forever (**the default**). Chats are your own writing, so nothing is removed unless you choose a window — and choosing one removes them on every device you sync with. |
| `wiki gc plan` | Show what disk can be reclaimed, and what grows but is deliberately kept — with the reason each is kept. Most of the growth is **synced across your devices**, so deleting it locally either propagates everywhere or is undone by the next sync. |
| `wiki gc run` | Delete the reclaimable items, any chat sessions past your retention window, and any LLM call records over your `gc.prompt_runs_keep` cap — the prompt states that chat removal applies to **every device you sync with** and cannot be undone (asks first). Only proven empty temporary-vault caches qualify: the resolved vault path is absent under a temporary root, the namespace contains only its marker and an optional recognized empty database, and inspection finds no retained application rows. Tombstones, diagnostics, job history, unknown schemas/files, backups, and existing SQLite sidecars keep the cache. Inspection does not initialize or migrate a candidate DB; identity and eligibility are checked again before removal. A missing non-temporary path may be an unmounted drive and never qualifies. |
| `wiki inspect answer <QTR-…>` | Inspect the persisted route, **route reason**, **derivation status**, selected evidence, prompt traces, and warnings for one query answer. The derivation line distinguishes *a derivation ran and found no search terms* from *no derivation ran* — both leave an empty search query, and only the first is a normal result for a whole-corpus question. |
| `wiki insight list [--workspace P] [--status pending]` | List provisional insight candidates. |
| `wiki insight show <INS-…>` | Show one insight candidate. |
| `wiki insight promote <INS-…>` | Promote a candidate to a durable `02_Wiki/` note (explicit, human-approved). |

Cache inspection checks logical SQLite tables; initialized FTS shadow metadata and
the schema-version stamp do not count as user records. A source count of zero
alone is insufficient. Preview revalidation rejects changes observed during the
confirmation interval; it is not an exclusive lock against a process starting a
cache write after the final check. Saving a retention setting does not run GC.


Insight candidates are **provisional, not human truth**. Promotion writes only to
`02_Wiki/` and never edits source folders. The same capabilities are available to
external agents over MCP — see the [MCP User Guide](./MCP_USER_GUIDE.md) §3.6.

### 5. Developer Tools (Developer Only)
| Command | Description | When to use |
| :--- | :--- | :--- |
| `wiki testbed init` | Builds a virtual test vault (`testbed/`). | When you want to safely validate new features |
| `wiki testbed list` | Lists available test scenarios. | When selecting a scenario for validation |

> [!CAUTION]
> **Testbed Notice**: These commands handle temporary, development-only storage, not your actual knowledge base. Do not use them during standard knowledge management or actual project execution.

---

## 🔄 Cross-Device Knowledge Sync (`wiki db`)

Incurator stores each device's authoritative replica in
`<repo>/.cache/vaults/<vault-key>/state.sqlite`. SQLite never enters the synced
vault; `wiki db` moves portable knowledge through JSONL.

### How it works

1. **Export** your knowledge base on Device A → produces a `.jsonl` file
2. **Transfer** the file to Device B (scp, AirDrop, Syncthing, USB, etc.)
3. **Import** on Device B → records are merged using Last-Write-Wins; deleted records propagate via tombstones; `wiki reindex` runs automatically

### `wiki db export`

Schema15 exports include complete prompt diagnostics required by the exported
knowledge records and query traces, even when their creation predates `--since`
or `tables` excludes prompt history. Selection and diagnostic closure use one
database snapshot; missing required evidence aborts export and preserves the
previous output file. Local producer reservations and chat-owner mirrors are
never exported. Saved chats carry diagnostics through their session channel.

Prompt retention eviction synchronizes separately from ordinary deletion.
An accepted delayed owner can recover its full diagnostics across retention
eviction; an ordinary deletion keeps its existing authority. Imports validate
the final accepted owners after conflict resolution and roll back atomically
if a new or changed owner lacks evidence. Unchanged historical missing evidence
is reported separately. Dry runs execute the same merge and roll it back.

```bash
wiki db export                              # exports to .curator/export-YYYYMMDD.jsonl
wiki db export --out ~/Desktop/kb.jsonl     # custom output path
wiki db export --since 2026-01-01T00:00:00Z # incremental: only changed records
wiki db export --compress                   # gzip output (.jsonl.gz)
```

### `wiki db import`

Use `--dry-run --json` to check the receiving database first. The
`missing_prompt_references` count covers unchanged local references whose
diagnostics were already absent. A newly accepted record with missing
evidence stops the entire import. Recover an intact export on the sending
device before retrying. A completed prompt takes precedence over its pending
copy. Two incompatible completions stop the import for investigation.

```bash
wiki db import ~/Desktop/kb.jsonl          # import and auto-reindex
wiki db import ~/Desktop/kb.jsonl --dry-run # preview changes without writing
wiki db import ~/Desktop/kb.jsonl --skip-reindex  # import without reindexing
```

> [!NOTE]
> Device-local data (vector embeddings, background job state) is **never** included in export files. After import, `wiki reindex` rebuilds the local search index automatically.
> Machine-local configuration (`llm`, `search`, and `external` roots/model paths)
> is read only from this device's repo-local `.cache/config/config.yml`. If those
> blocks appear in synced `.curator/settings.yml`, the backend ignores them so a
> macOS path cannot override a Linux path, and vice versa.

The summary line counts what actually landed:

```
Import complete: +12 inserted, ~3 updated, 40 skipped, 0 deleted
```

If a peer's file is truncated or corrupted, some rows will be refused by the
database. Those are reported separately and **never** counted as inserted:

```
Import complete: +11 inserted, ~3 updated, 40 skipped, 0 deleted, 1 rejected
1 row(s) were refused by the database and are NOT in this vault. The peer
export is likely truncated or malformed; re-export from that device.
```

A refused row does not stop the import — the rest of the file still lands — so
one bad row cannot wedge syncing on that device. Re-exporting from the other
device and importing again is the fix.

You may also see a line about re-pointed references:

```
Import complete: +8 inserted, ~1 updated, 3 skipped, 0 deleted
2 reference(s) re-pointed at rows this device already had under a different id.
```

That is normal and means your two vaults are converging. When both devices read
the same source independently, each one mints its own internal id for the
entities and text spans it extracts. The content is recognised as the same and
kept once — that is the `skipped` count — but anything the other device attached
to *its* id has to be re-pointed at yours, or it would reference something this
vault has never had. Before v0.72.0 that re-pointing did not happen: a relation
could arrive naming an entity id that existed nowhere here, with nothing to
warn you. The count is printed rather than repaired quietly, so a silent repair
cannot be mistaken for no repair.


### `wiki db autosync` — automatic sync over Syncthing

If you already sync your vault folder with **Syncthing**, `wiki db autosync` turns the manual export/import above into a hands-off, Zotero-grade flow.

```bash
wiki db autosync             # import peers, merge conflicts, export self if changed
wiki db autosync --dry-run   # preview without writing
```

Autosync is content-idempotent across full snapshots. A new peer `export_id`
does not itself count as a knowledge change: rows with the same complete primary
key and equal/older revision are skipped, including composite-key provenance
rows. Dry-run also honors the recorded peer high-water mark, so its counts match
what a real pass would apply rather than re-previewing an already imported file,
including a first import whose source-scoped rows do not yet have a local parent.

How it stays safe across devices:

- **One file per device.** Each device writes only its own `.curator/sync/dev-<id>.jsonl` and reads everyone else's. Because no two devices write the same file, Syncthing never creates write-write conflicts.
- **One edge per assertion.** When two devices independently extract the same
  relationship between the same two things, it is stored once rather than twice
  (v0.74.0). A doubled edge is not just clutter: the graph is what traversal
  walks and what community summaries count, so a duplicate is weighted twice by
  every question that follows it. Two assertions that say *different* things
  about the same pair still both survive — the relationship type is part of what
  makes an edge distinct.

- **Portable source identity.** Replica-local numeric source ids are remapped by
  portable source key, so two devices may independently create source id 1.

  **Until v0.73.1 that remapping reached only the id COLUMNS, not ids inside JSON
  arrays.** `prompt_runs.source_ids` records which sources an LLM call drew on,
  and it arrived carrying the other device's numbering — so each entry named
  whatever unrelated source happened to occupy that row number here. It is now
  translated by portable source key. Schema 15 retains the original array
  and capture identities in `provenance_json`, even when `wiki db export --since`
  omits a source. An unresolved entry stays out of the local lookup array.
  The `provenance_dropped` count reports these projection gaps. Re-exporting
  without `--since` can supply a missing source if the sender still has it.
- **Last-Write-Wins merge.** Records merge row-by-row by monotonic revision;
  deletes propagate via tombstones. Concurrent reads and edits to different
  source records are safe. An intentional local reinsert advances past the
  exact tombstone before that tombstone is cleared, including clock-skewed
  deletes from another device.
- **Complete delete identity.** Composite-primary-key tombstones contain every
  key field in validated canonical JSON. Source-scoped keys use the portable
  source key rather than a device's numeric id, so stale snapshots cannot
  recreate a deleted provenance/support row.

  **Until v0.73.0 that last sentence was not true for every table.** Three of
  them — `claim_supports`, `entity_resolution_lineage`, and
  `artifact_dependencies` — put a raw, device-local id in the tombstone instead.
  When two devices had each read the same source and given the same text span
  their own internal id, a delete on one device named an id the other had never
  had, so the delete quietly did nothing there while reporting success. The
  reverse also happened, and was worse: a support row you deleted could come back
  on the next sync, past its own tombstone, because the arriving row was checked
  under the other device's id. Both directions are now closed by translating
  between the two devices' ids before the tombstone is matched. A tombstone for
  something this device never had still matches nothing, as it should.
- **No infinite loops** — without any fragile hash guard. A device never imports its own file, and it re-exports only when something actually changed.
- **Snapshot identity.** Each JSONL header has an export id, so a replaced file
  is not skipped merely because its mtime is unchanged.
- **Syncthing conflict files** are imported then archived in repo cache.

Autosync fails visibly if an existing local sync-state file is corrupt, a peer
snapshot cannot be imported, or a conflict file cannot be archived. It never
replaces corrupt state — including a missing, null, or empty `device_id` in an
existing file — with a new identity and never calls an unarchived conflict
“merged.” Some earlier peer files may already have been applied before a later
file fails; fix the reported file/permission problem and rerun the command.
Row-level imports are idempotent, so the retry is safe.

Removing a source retains its retired claims and discarded compiler generations
for audit, with their source link detached. Sync also imports older snapshots
containing these terminal audit rows after their source disappeared, preserving
the rows without attaching them to an unrelated local source. Active rows with
missing sources still fail visibly. No snapshot-file editing, database reset or
reindex is needed for this fix.

Schema-v12 and schema-v13 snapshots are intentionally incompatible. Upgrade all
devices and let each one publish a new snapshot. If an old manually created
composite tombstone has no structured key, import/export stops and reports its
table and token for operator review instead of guessing or deleting data.

The local DB, runtime, staging, reports, and PDF/CLI caches live under repo
`.cache`. Sync bookkeeping lives under
`.cache/config/sync_state/<vault-root-hash>.json`; only the
`.curator/sync/` JSONL files travel between devices. The Obsidian plugin drives
`wiki db autosync` for you — see the Plugin Guide.

**Automatic export after CLI commands (default-on since v0.30.0).** `auto_sync.enabled` defaults to `true`: every mutating CLI command (`wiki add`, `wiki build`, `wiki sync`, `wiki update`) writes this device's snapshot when it finishes, so peers always receive your latest knowledge even on devices where the Obsidian plugin is disabled. Set `auto_sync.enabled: false` in `.curator/settings.yml` to opt out. Without Syncthing the export is just a harmless local file.

> [!WARNING]
> Before v0.30.0 this export was opt-in **and** only ran on `wiki update`. A device that ingested via `wiki add`/`build` (or had the plugin disabled) silently never exported, so other devices kept converging on a stale snapshot — the classic symptom is the Dashboard showing an old, smaller source count on your other machine. `wiki db autosync --dry-run` now reports whether an export is pending (`would_export`), so you can spot a stale snapshot at a glance.

---

## 🧩 Configuration Management

Incurator allows you to safely and conveniently manage settings via the
`wiki config` command without manually editing YAML files. Machine-local blocks
such as `llm`, `search`, and `external` are stored in `.cache/config/config.yml`;
portable vault behavior remains in `.curator/settings.yml`.

### 1. Provider Configuration (`wiki config provider`)
Configure the LLM backends that power Incurator's intelligence. The system maintains two backend layers.

- **Primary Backend**: The main engine for all tasks. Choose the model that best fits your hardware specifications and budget.
- **Fallback Backend (Failover)**: A secondary engine that takes over if the primary engine fails due to network issues or API limits. Designating a different type (e.g., Cloud ↔ Local) from the primary engine further increases system stability.

> [!NOTE]
> `Primary` and `Fallback` share the same configuration options, and you can freely cross-select any of the providers listed below for either role.

> [!TIP]
> When a provider reports quota, rate-limit, or capacity exhaustion, Incurator surfaces the error explicitly and fails over to the configured Fallback backend instead of accepting an empty LLM answer. The Obsidian sidechat also renders these failures as quota/capacity messages so you can switch provider/model or wait for reset.

#### Supported Provider List
| Provider | Type | Key Features |
| :--- | :--- | :--- |
| `ollama` | Local | Use local models like DeepSeek or Llama 3 (Free, offline capable) |
| `antigravity-cli` | CLI | Gemini 4 Hydrogen / Neon / Carbon, Claude Sonnet / Opus 5.5 |
| `claude-code` | CLI | Opus / Sonnet / Haiku 5.5, Fable 5.2 |
| `codex-cli` | CLI | GPT-6.2 Sol, GPT-6.3 / 6.2 Astra, GPT-6.1 Sol / Terra, GPT-6 Astra / Sol / Luna, GPT-5.6 Luna, legacy GPT-5.6 Sol / Terra |
| `deepseek-api` | API key | `DEEPSEEK_API_KEY`, `deepseek-flash` / `deepseek-v4-pro`, 1M |

The backend resolves saved `deepseek-v4-flash` and `deepseek-v4-flash-vision-exp` presets to `deepseek-flash` when sending a request. For current Flash and Pro, legacy `medium` effort maps to `high`. Custom IDs and saved configuration stay intact.

```bash
# Set up both Primary and Fallback at once via the wizard
wiki config provider
```

#### Reasoning Effort

After choosing a model you can also pick a **reasoning effort**, which maps 1:1 to each CLI's thinking-depth option:

- `claude-code` → `claude --effort <low|medium|high|xhigh|max>`
- `codex-cli` → `codex -c model_reasoning_effort=<low|medium|high|xhigh|max|ultra>` (model-specific; `ultra` may automatically delegate work)
- `antigravity-cli` → `agy --model <base-slug> --effort <low|medium|high|xhigh>`
  (Antigravity CLI 1.1.5+; the available levels remain model-specific).

The wizard only shows the efforts a model actually supports (e.g. Gemini 4 Neon offers `low` through `xhigh`); models with a single effort are auto-selected. You can also set it directly:

```bash
# Set Primary to GPT-6.2 Sol with high effort
wiki config provider --primary codex-cli --model gpt-6.2-sol --effort high
wiki config provider --primary deepseek-api --model deepseek-flash
wiki config provider --primary deepseek-api --model deepseek-v4-pro --api-key-env DEEPSEEK_API_KEY
```

For DeepSeek, `--api-key-env` must be an environment variable name (for example
`DEEPSEEK_API_KEY`), not the raw `sk-...` key value.
Passing `--api-key sk-...` stores the key in the backend's encrypted local
secret store outside the shared vault and writes only a secret reference into
config. Secret key/store files are created and retained with private `0600`
permissions. The Obsidian plugin sends the key to this command through stdin
(`--value -`) so the raw credential is not exposed in a process argument list.

The choice is stored as `llm.primary_effort` / `llm.fallback_effort` in the
machine-local `.cache/config/config.yml`; leaving it empty uses each CLI's
default effort. Config updates merge the mapping freshly read under the target
lock, so an unrelated peer or process key is not lost by a stale full save.
Existing ordinary config permissions are preserved, while new ordinary config
files follow the process's normal umask.

**`antigravity-cli` needs an OS sandbox, on the CLI too.** `wiki add`, `wiki
build`, and `wiki update` feed the Antigravity CLI the source material you
ingested, and `agy`'s own `--sandbox` flag does not actually contain it — so the
backend wraps the spawn the same way the Obsidian plugin has since v0.23.0.
macOS has what it needs built in. **Linux requires `bubblewrap`**: install it
with `sudo apt install bubblewrap` or `sudo dnf install bubblewrap`. If no OS
sandbox is available — Linux without `bubblewrap`, or Windows, where CLI
sandboxing is not supported yet — Incurator refuses to run `antigravity-cli`
rather than run it uncontained, and fails over to your configured Fallback
backend. Set one (`wiki config provider --fallback ollama`) if you are on such a
machine. `claude-code` and `codex-cli` are unaffected; they run under their own
built-in limits.

On Linux, Antigravity has a private temporary filesystem. Files created there stay separate from the same paths on the host. On macOS the profile denies writes to the host temporary directory.

CLI-backed providers (`antigravity-cli`, `claude-code`, `codex-cli`) use the
account currently logged into that CLI on the machine running the backend.
If you need a different account, switch it in the provider CLI itself
(`agy`, `claude`, or `codex login`). DeepSeek is different: it uses an API key
from `DEEPSEEK_API_KEY`, an encrypted local `llm.deepseek-api.api_key_secret`,
or a legacy plaintext `llm.deepseek-api.api_key`, so account selection is
controlled by the key rather than a browser-login CLI session. Newly stored keys
should use the encrypted local secret path to avoid syncing secrets through the
vault.

### 2. Model Management (`wiki config models`)
View and change the specific models to be used by the current provider.

```bash
# View available models and the recommended list
wiki config models list

# Switch to a specific model immediately (Auto-downloads for Ollama if not present)
wiki config models use gemma2:9b
```

- `wiki config models list` recommends the best models suited for your system performance and provider characteristics.
- When you change a model via `wiki config models use`, the system instantly verifies the model's availability and reflects the change in the configuration file.

### 2-1. Search Model Provisioning (`wiki models`)
DB-native search uses separate local search models from the chat/curation LLM:
`llama-cpp::qwen3-embedding-0.6b` for chunk embeddings and
`llama-cpp::qwen3-reranker-0.6b` for answer-path reranking. `wiki models ensure`
downloads the configured GGUFs into `~/.cache/incurator/models/`, installs
`llama-cpp-python` when needed, and pins per-vault model paths when a vault is
available. `wiki models ensure --smoke` additionally runs a tiny live sanity
check that the embedding and reranker rank a relevant passage above an unrelated
one. Search remains usable in FTS5/RRF degraded mode if these models are missing.

You normally never run this by hand: `setup.sh` provisions on install/update, and
the Obsidian dashboard's **System** card shows the live embed/reranker model
identity + health — click the **Embed model** / **Reranker** rows to re-provision
(`wiki plugin models refresh`). To (re)build the vector index after the models are
healthy, run `wiki reindex --embed` (plain `wiki reindex` rebuilds FTS5/chunks only).
If you need a manual backend-only repair, name the target interpreter
explicitly — every venv in this project lives at the repository root:
`uv pip install --python '<repo>/.venv/bin/python' -e '<repo>/backend[rerank]'`.
Do not run `uv pip install -e .` from the repository root (the Python project
lives in `backend/`), and do not run an unqualified `-e './backend[rerank]'`,
which installs into whatever environment happens to be active.

### 3. Status Verification (`wiki status`)
A comprehensive dashboard that provides a multi-dimensional diagnosis of your vault's health and the operational status of your AI engines. This is the first command you should check whenever you have questions during system operation.

```bash
wiki status
```

If the latest sync report has findings, `wiki status` may ask whether to show
review details. Those details are integrity findings to inspect or repair; they
are not a runtime error from the status command itself.
If the state DB file exists but is missing base tables, `wiki status` now
bootstraps the schema automatically before reading stats.

Pass `--json` to print the machine-readable live payload (`{status, sources, jobs}`)
instead of the formatted table:

```bash
wiki status --json
```

The Obsidian plugin dashboard reads this live `--json` output directly, so it
always reflects the current backend state rather than a cached snapshot file.

This command aggregates and outputs data from three main areas in real-time. Here is the meaning and practical use of each item:

### 3-1. Reset Generated State (`wiki reset`)

```bash
wiki reset
wiki reset --force
```

Resets generated Curator state while preserving `.curator/settings.yml`, shared
chat sessions, Zotero profiles, and the vault's source folders. It removes the
local tracking database/cache and generated Collections. Use this when generated
backend state disagrees with the current vault; chat history is not reset.

#### ⚙️ System Configuration (Config)
Verifies if the system's 'brain' and 'eyes' are correctly set up.
-   **Primary / Fallback Models**: Shows the main LLM and the emergency fallback LLM currently responsible for knowledge extraction and synthesis. Ensure the intended models are active.
-   **Reranking**: Indicates whether the configured search reranker is available. High-quality answers should use a real reranker/cross-encoder or validated search-fine-tuned model; RRF-only is a degraded fallback.
-   **Query expansion**: Indicates whether recovery-only Tier-2 expansion can run. If unavailable, deterministic lexical/vector expansion still runs and the trace records the degraded stage.
-   **Search readiness**: Shows DB-native FTS5 readiness, embedded chunk counts, vector readiness, provider/model, and any degraded stage.
-   **Search index degradation**: If embeddings, query expansion, or reranking are unavailable, lexical FTS5 search remains usable. A missing index records `vector_unavailable`; a runtime query-embedding error, invalid result, or query/index dimension mismatch records `vector_failed`; and invalid reranker output records `reranker_failed` while preserving the complete RRF order. Vector-only queries report the vector failure without inventing lexical hits. Corpus embedding and reranking accept only exact-cardinality finite numeric provider output, and all ready embeddings for one provider/model must share one dimension. Run `wiki reindex` after fixing provider/model configuration to rebuild chunks and embeddings.

#### 📂 Knowledge Source Status (Sources)
Checks the 'entrance of the pipeline' where raw data is turned into knowledge.
-   **Raw source files**: The total number of files physically present in the vault folders.
-   **Sources summarized (L1)**: The number of sources with `l1_status=done`. `wiki add` creates a structural L1 Context immediately without an LLM call. The L1 page includes an English source guide for search plus size-aware source sections: raw text is inline for small/medium documents, while large documents keep previews and fetch exact evidence from the original source on demand. L2/L3 extraction is a separate step — run `wiki build` (queues jobs and automatically starts a detached background daemon to process them asynchronously, or `--wait` to run synchronously).
-   **Ingest runs**: The total number of ingestion runs performed. A higher number indicates that the knowledge base has been updated frequently.

#### 🧠 Knowledge Density (Collections)
Shows the processing status at each pipeline stage. L1 is created immediately; L2/L3 and the shared L4 Synthesis layer are processed by the MCP background worker, `wiki jobs run`, or `wiki build`. Use `wiki jobs cancel <id>` to cancel a queued job before a worker claims it, and `wiki jobs rerun <id>` to requeue a completed, failed, or cancelled job. Re-running an already queued job is a successful no-op.

-   **L1 Contexts**: Sources with `l1_status=done` in the DB.
-   **L2 Atoms**: Serving atomic facts extracted from each source in the DB.
-   **Fallback Atoms**: DB records for low-confidence fallback atoms.
-   **L3 Concepts**: Live cross-source community reports formed from L2 atoms.
-   **L4 Synthesis**: Current shared corpus-wide cross-cutting insights distilled from the community reports (DB `synthesis_nodes`, projected to `04_Synthesis/SYN-*.md`).

These counts come from authoritative DB serving records. Files under
`.curator/Collections/` are disposable projections and are never counted as
pipeline truth. A source is L3-ready only when a live report is grounded in its
spans; a successful pass with no eligible report is shown as `skipped`.
`wiki sync --reemit` removes orphan CTX projections and replaces L2-L4
projections from the current DB without modifying source files. It also
reconciles existing terminal L3/L4 badges against live reports and synthesis
nodes, repairing stale `done` values left by older versions.

> [!TIP]
> **Pipeline Status Diagnosis**: If L4 is 0, check the source L4 column. `pending`
> means the build/worker has not finished global L3/L4 yet; `skipped` means the
> build completed but no eligible community reports/syntheses exist for this
> corpus. Run `wiki build` (or let the background worker finish L3) only for the
> pending case.

**What each terminal layer status means.** These are deliberately distinct, and
`wiki source show <id>` prints the reason alongside them:

| Status | Meaning |
| :--- | :--- |
| `done` | The layer produced output that this source contributed to. |
| `skipped` | The layer ran fine, and this source contributed nothing to it. Not a failure. |
| `error` | The layer was attempted and raised. The reason is recorded. |

`skipped` and `error` are never interchangeable. Before v0.45.0 a failed L4
synthesis was recorded as `skipped`, which made a broken build look exactly like
an empty one — the whole point of a terminal status is that you can tell those
apart.

An L3 failure and an L4 failure are also distinct. Community/report construction
failing sets `l3_status='error'`; synthesis failing sets `l4_status='error'` and
leaves `l3_status` at whatever L3 genuinely achieved. When a build fails at more
than one layer, the single reason field carries a layer-tagged message such as
`l3: … ; l4: …`.

> **`wiki sync` never advances a layer status.** It clears stale error text once
> it has verified the graph, and that is all. Status is computed by the compiler
> (`wiki build`) and by nothing else. Earlier versions promoted L3/L4 to `done`
> whenever *any* `CON-*.md` file existed on disk, which made a genuinely skipped
> source indistinguishable from a completed one afterwards.

## Ingesting a long book

A textbook whose figures carry meaning gets those figures transcribed during
`wiki add`, one page at a time. That is slow on purpose: agentic CLI providers
cannot be called concurrently, so the loop is serial.

You will see it working:

```
  [Info] vision: 300 page(s) to transcribe, 70 already cached; serial.
  [Info] vision: 1/300 transcribed (page 1 of 673).
  [Info] vision: 2/300 transcribed (page 2 of 673).
```

**It is resumable.** One run transcribes at most `vision_max_pages_per_run`
pages (300 by default), and every page that completes is cached by its content
hash. Re-run the same command and it picks up where it stopped — the finished
pages are skipped, not redone. The same is true if you interrupt it, or if your
provider runs out of quota partway through:

```bash
wiki add "04_Resources/References/YourBook.md"
```

Run it again for the next batch. Nothing is lost between runs.

To see how far a background job got, ask for its history:

```bash
wiki jobs events 42
```

`wiki jobs list` shows where a job is now; `wiki jobs events` shows how it got
there, which is the difference between a job working slowly and one that
stopped.

A real extraction reads like this:

```
2026-08-18T07:34:09Z    1  status     phase=l2 stage=spans_stored spans=156
2026-08-18T07:34:53Z    2  extracted  phase=l2 batch=1 batches=3 units=32
2026-08-18T07:35:53Z    3  extracted  phase=l2 batch=2 batches=3 units=65
2026-08-18T07:39:20Z    4  extracted  phase=l2 batch=3 batches=3 units=105
2026-08-18T07:39:21Z    5  status     phase=l2 stage=publishing units=105
2026-08-18T07:39:47Z    6  done       pages_created=30 pages_updated=0 events_dropped=0
```

Read the **timestamps**, not just the lines. Batch 1 took 44 seconds, batch 2
took a minute, batch 3 took three and a half — so the job was slow, not stuck.
The test for "has it died?" is simply how old the last line is: a job whose
newest event is ten minutes old, on a source whose batches take one, is worth
looking at. `batch=2 batches=3` also tells you how much is left.

`wiki jobs list` answers the same question more coarsely; its percentage now
moves through L2 rather than sitting at 10% until the phase ends.

If the last line reports events that could not be recorded, the command says so
— a busy database can cost a line of history, and an incomplete history should
not be mistaken for a quiet job.

### Older reports and synchronization

Search, indexing and synthesis check linked reports against their supporting
claims even when an older device supplied no support hash. A broken ID list
or missing proof hides that report until corrected. Standalone legacy reports
with no relation links remain available. Raw inspection remains possible.

### Finding a source equation across languages

When a Korean question has English search terms and the first pass found
no equation, a paragraph in the leading result's note can supply a small
equation group. It needs two distinct matching words in the paragraph and
another in the heading. Tied sections and unverified locations are skipped.
A complete Korean derivation that independently confirms a formula quoted
and cited by the first result can use one additional evidence slot. This
does not change the verification status of the claim. Invalid Unicode and
excessively nested report IDs cannot block unrelated results.

### Timing of hybrid queries

For the bundled search models on Apple Silicon, a remote classifier and
local model loading can run at the same time in the single-use Obsidian
command. Local model configurations that need Ollama memory release keep
their normal order. For larger indexes, the CPU query encoder can overlap
the vector read after retrieval starts. A concurrent commit causes a fresh
read. Neither optimization saves an answer or translation, skips validation
or reduces the number of passages scored.

After Knowledge accepts a question and reuses both prepared models, the
first parallel vector lookup may also warm the operating system's file
cache. This applies to regular local state databases from 64 to 512 MiB on
the startup volume. A separate system process reads sequentially, discards
the output and has a one-second timeout. This can increase disk traffic
but reduce time spent waiting for scattered pages. SQLite still reads and
validates the current data even if the warm-up fails.

### Knowledge search integrity

The plugin can request a smaller initial pack using the optional positive
`wiki plugin context fetch --max-items` value. Other callers retain normal
token-only admission. Expand retrieves additional ranked evidence. Verification
reports recorded links and conflicts within scope. Inspect the primary evidence
before treating a derived interpretation as fact. Alias lookup follows valid
merges to the surviving entity. Invalid query or stored vectors are reported
instead of silently producing an arbitrary similarity ranking.

For a filtered search, only invalid numeric rows in the requested families
count against coverage. `vector_partial` means valid matches still
participated in ranking. `vector_failed` means every eligible stored row
was unusable or the vector stage failed. A family with no candidates is
an ordinary empty result. Metal corpus indexing checks the normalized
length before accepting the batch so a failed check can still trigger
the single CPU retry.

### Choosing evidence for Obsidian chat

`wiki plugin context fetch` accepts an optional `--knowledge-mode` for a
single question. Leave it out to keep the previous automatic behavior.
Off skips this command entirely. The three enabled choices use the same
existing database and workspace source restrictions.

| Mode | When to use it | What the backend retrieves |
| --- | --- | --- |
| `search` | Find a known term, citation or equation. | The original wording, literal references and matching source passages. Retrieval runs locally without a translation model, vector search, graph traversal or neural reranking. |
| `research` | Compare results or ask for an overview across papers. | English query derivation and the automatic hybrid, synthesis or exploration route, with ranked originals alongside derived evidence when available. |
| `discovery` | Investigate a potential connection or design a test. | Source passages and scoped graph exploration. If exploration is disabled or no relations exist, check the warning for a fallback to permitted local retrieval. |

For example, try `wiki plugin context fetch --query "residual learning" --knowledge-mode search --max-items 3`.
A Korean term may miss an English-only paper in Search. Use Research to
cross that language boundary. A miss never starts semantic search on its
own. The chat answer can still use your selected provider. Retrieval mode
does not alter existing indexes or install additional models.

A cited graph edge or report can guide inspection, but only the referenced
passage tells you what the paper actually says. Check the path and page
when supplied. If the original is missing, leave the interpretation open.

For a plain Korean Search, a Latin identifier followed by a common
particle, such as `RANSAC에서`, also matches the identifier `RANSAC`.
Quoted phrases, exclusions, wikilinks and mathematical references retain
their original constraints.

Search also recognizes compound particles such as `만으로` in Korean
questions about equations. When no display is found, it can use a small
local glossary to find English or mixed-language Markdown passages. For
example, a question about a vector, matrix and rotation can match two of
those concepts in the paragraph and the third in the section heading.
Each concept counts once across both languages. The glossary recognizes
`vector` and `vector를` as the same word and skips identifiers such as
`vector_count` and `vector2`. Tied sections are skipped.
This lookup uses no translation model.

In Discovery, a source passage comes first when available. A related
community report or synthesis can appear next even in a two-item window.
Relevant representatives of both layers take precedence over repeated
graph paths. Open additional results using Expand.

Discovery can also prioritize up to three distinct, relevant entity
descriptions over bare relationship labels. They remain derived leads.
Check the supporting passages before relying on a proposed connection.
A previously proposed mechanism with a new name is still prior work.

In a method lookup, a high-ranking qualification can bring a matching
earlier claim from that PDF into the same evidence window. Each passage
has its own source location. Only an independently verified condition
link is labeled as such.

A named paper may contain a whole page of text in one paragraph.
For a method question, deep retrieval can take a short continuous
excerpt from that page when shorter paragraphs provide too little
evidence. A change in the wording of a condition can also bring in
separate passages describing a method, a failure or a relaxed minimum.
Check the exact wording and the scope of each passage.

If a PDF region was stored only as an image, the result explains how to
read it. Research and Discovery still look for a readable original and
warn when the selected evidence contains none.
Readable text around an image stays in the passage.

In Research and Discovery, a PDF column break can interrupt a sentence.
If a second verified paragraph on that same page and in that section
matches the interrupted phrase unambiguously, the answer model can
receive it as a separate citation. The original text stays unchanged.

Research and Discovery also check for a condition on another page of
the same PDF. A strong connection to the retrieved passage can supply
one additional citation. The original passage keeps its own position
and text. The link appears only when both passages fit and their pages
are verified. Coverage depends on the indexed text and shared terminology.
Check the full paper if a boundary case remains unclear.

Method questions use distinctive terms in the paragraph itself to avoid
heading-only matches. A citation shared across pages is insufficient on
its own to link a limitation. A labeled PDF excerpt can be cited by the
supplied reference label and page for the text shown. In the sidebar, turning Knowledge off leaves
requested source checks available. The Codex CLI blocks direct reads of
the vault's private session store even during those checks.

If an appendix supplies two useful passages, including a condition, a
redundant third one can give way to a uniquely supported definition on
another page. The question must also target the definition's heading.
A shared number alone is insufficient.

When a longer quotation would exceed the remaining budget, the system
can retain the verified condition from the same passage if there is room
for both the main passage and that condition.

When asking for a method and its exception, include the complete title
and ask for page numbers. If the main text and appendix repeat a specific
limitation, their shared citation and technical context can help surface
both. A specific page request still keeps its own scope.

### PDF coverage when the outline is missing

New imports of PDFs without a table of contents keep the text before
the first detected heading, including opening pages, and separate
sections at physical page boundaries. If two headings share a page,
each keeps its text. A bibliography line beginning with a four-digit
year does not count as a numbered heading. Explicit PDF outlines keep
their existing behavior.

This change leaves registered sources and their citations intact. A
paper indexed earlier can still lack sections. Rebuilding vectors uses
existing passages and cannot fill those gaps. Restoring missing passages
requires a separate source refresh. Existing citations can still retrieve
matching text under the earlier section boundaries.

When detecting PDF headings, the importer skips lines inside fenced code
examples and display equations on the same page. A heading-like line in
an example stays in that example, and a display keeps its delimiters.

### Checking PDF citations

A search citation points to the physical page in the PDF viewer, counted
from the first page of the file. Printed page labels can differ. When a
passage belongs on a different page from its old section marker, the
citation drops the old heading. If the page cannot be confirmed, the
link opens the file. Run `wiki reindex` to refresh page locations for
existing passages, including short paragraphs, without changing their IDs.
