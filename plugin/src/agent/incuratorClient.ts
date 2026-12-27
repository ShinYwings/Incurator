import type { ChatDiagnosticContext } from "../types";
import { logger } from "../utils/logger";
import type {
  CuratorQueryResult,
  CuratorContextPack,
  CuratorContextFeedbackResult,
  CuratorFeedbackType,
  IncuratorCuratePlan,
  IncuratorInsightListResult,
  IncuratorInsightPromoteResult,
  IncuratorPromptTrace,
  IncuratorSynthesisAuditResult,
  IncuratorSynthesisListResult,
  IncuratorSourceStatus,
  IncuratorSourceState,
  GitHistoryResult,
  GitPushResult,
  GitStatusResult,
  PdfOutlineItem,
  PdfRagHit,
  PdfWindowPage,
  KnowledgeMode,
  PluginSettings,
  PromoteAnswerResult,
} from "../types";
import { INITIAL_EVIDENCE_ITEMS } from "../context/providerContextFormat";
import localBuildManifest from "../generated/buildManifest.json";
import { joinVaultPath, resolveProfileAssetSpec } from "../zotero/assetLocalization";
import { sanitizePathSegment } from "../zotero/templateRenderer";

type BackendJsonRunner = (cmdArgs: string[], stdinData?: string, signal?: AbortSignal, diagnostics?: ChatDiagnosticContext) => Promise<unknown>;

export interface DbAutosyncResult {
  ok: boolean;
  inserted?: number;
  updated?: number;
  deleted?: number;
  /**
   * Rows the backend refused — a truncated or malformed peer export. They are
   * NOT in this vault. Omitting this from the UI would report a silent loss as
   * a clean sync, which is what the backend counter exists to prevent.
   */
  rejected?: number;
  importedFiles?: number;
  conflicts?: string[];
  exported?: string | null;
  error?: string;
}

function readString(record: unknown, key: string): string {
  if (!record || typeof record !== "object") return "";
  const value = (record as Record<string, unknown>)[key];
  return typeof value === "string" ? value : "";
}

function stringList(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((entry) => typeof entry === "string");
}

function normalizePolicy(raw: unknown): CuratorContextPack["policy"] {
  if (!raw || typeof raw !== "object") return undefined;
  const policy = raw as Record<string, unknown>;
  const filters = policy.applied_filters;
  // Only an explicit empty list establishes that retrieval was unrestricted.
  // Dropping a broken entry could silently make that assertion false.
  if (!Array.isArray(filters) || !filters.every((entry) => {
    if (!entry) return false;
    const {filter, value} = entry;
    if (filter === "exploration_enabled") return typeof value === "boolean";
    if (filter === "max_explore_followups") return Number.isInteger(value);
    return ["source_include", "source_exclude", "allowed_routes"].includes(filter) && stringList(value);
  })) return undefined;
  const declared: Record<string, unknown> | undefined =
    policy.declared && typeof policy.declared === "object" && !Array.isArray(policy.declared)
      ? {...policy.declared} : undefined;
  if (declared && !stringList(declared.avoid_merges)) delete declared.avoid_merges;
  return {
    workspace_id: readString(policy, "workspace_id") || undefined,
    project: readString(policy, "project") || undefined,
    applied_filters: filters,
    excluded: stringList(policy.excluded) ? policy.excluded : undefined,
    declared,
  };
}

function normalizePersona(raw: unknown): CuratorContextPack["persona"] {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return undefined;
  const persona = raw as Record<string, unknown>;
  return {
    area: readString(persona, "area") || undefined,
    text: readString(persona, "text") || undefined,
    verification_philosophy: readString(persona, "verification_philosophy") || undefined,
    output_intent: readString(persona, "output_intent") || undefined,
    knowledge_artifacts: stringList(persona.knowledge_artifacts) ? persona.knowledge_artifacts : undefined,
    disambiguation_keywords: stringList(persona.disambiguation_keywords) ? persona.disambiguation_keywords : undefined,
  };
}

export interface IncuratorHit {
  title?: string;
  path?: string;
  snippet: string;
  score?: number;
  sourceId?: number;
  pageNum?: number;
}

export interface IncuratorIngestRequest {
  sourcePath?: string;
  filePath?: string;
  zoteroAttachmentKey?: string;
  displayName?: string;
  destinationRelpath: string;
  importMode?: "copy" | "reference";
}

export interface ZoteroStatus {
  ok: boolean;
  state: string;
  dataDir?: string;
  dbPath?: string;
  rootsChecked: string[];
  issues: Array<Record<string, unknown>>;
  error?: string;
}

export interface ZoteroPdfResolution {
  ok: boolean;
  path?: string;
  /** Effective ATTACHMENT key the backend resolved to. Differs from the input
   * when a parent item key (from zotero_app_url) was resolved to its child PDF
   * attachment — needed so annotation lookups use the child key. */
  attachmentKey?: string;
  state?: string;
  error?: string;
  /** Set with state="attachment_file_denied": the folder the user must grant.
   *  Carried explicitly rather than parsed back out of `error`, which is prose. */
  grant_folder?: string;
  dbPath?: string;
  zoteroDb?: string;
  rootsChecked: string[];
  pathsChecked: string[];
}

export interface PdfTranscribeResult {
  ok: boolean;
  latex?: string;
  model?: string;
  error?: string;
}

export interface IncuratorStatusEvent {
  type: "status";
  status: IncuratorSourceStatus;
}

export interface AccessRoot {
  label: string;
  path: string;
  /** `not_downloaded` is deliberately distinct from `denied`: iCloud has the
   *  bytes, no permission was revoked, and a folder picker would be a no-op. */
  state: "ok" | "denied" | "missing" | "not_downloaded";
  grantFolder: string;
  detail: string;
}

export interface AccessReport {
  /** `sys.platform` of the backend process ("darwin", "linux", …). Empty when
   *  the backend did not answer. */
  platform: string;
  roots: AccessRoot[];
}

/* Removed in v0.80.1 with the sidechat's prose git router: `getGitStatus`,
   `getGitHistory` and `pushGitChanges` had exactly one caller between them —
   `runGitSidechatCommand` — and deleting it orphaned all three. The backend
   commands they wrapped (`wiki plugin git status|history|push`) are unchanged
   and still reachable from the CLI.

   `getGitLog`, `getGitDiffStat` and `commitGitChanges` are left alone: they were
   already unreachable before this change, so they are not this change's mess to
   clean up. */
export class IncuratorClient {
  public needsUpdate = false;
  public backendVersion = "unknown";
  public updateMessage = "";
  public updateActionLabel = "Run Setup";
  // Repo root reported by the backend (null for non-editable site-packages installs).
  public repoPath: string | null = null;
  /**
   * The backend launcher that actually answered, shown in a version-mismatch
   * message. Without it "expected X, got Y" cannot distinguish "this install is
   * out of date" from "you are talking to a different install entirely" — the
   * failure mode that hid a stale Anaconda editable install in the field.
   */
  public backendCommandLabel = "";

  constructor(
    private readonly settings: PluginSettings,
    public readonly pluginVersion: string = "0.3.1",
    private readonly backendJson?: BackendJsonRunner,
    private readonly metadata?: {getCache(path: string): {headings?: {heading: string}[]} | null}
  ) {}

  get available(): boolean {
    return this.settings.incuratorEnabled !== false && !!this.backendJson;
  }

  // The sidebar client can outlive a change of launcher. A build check
  // cannot attest a new command, even if its predecessor replies later.
  private checkedLauncher?: string;
  private pendingVersion?: { launcher: string; promise: Promise<void> };

  get launcherIdentity(): string {
    const {incuratorBackendCommand, incuratorBackendArgs, incuratorRepoPath} = this.settings;
    return JSON.stringify([incuratorBackendCommand, incuratorBackendArgs, incuratorRepoPath]);
  }

  async checkBackendVersion(): Promise<void> {
    if (!this.available) return;
    // A cold sidebar starts this check for the update banner. A first Send
    // can safely share it only if it targets the very same launcher.
    const launcher = this.launcherIdentity;
    if (this.pendingVersion?.launcher === launcher) return this.pendingVersion.promise;
    const check = {launcher, promise: this.readBackendVersion(launcher)};
    this.pendingVersion = check;
    try {
      await check.promise;
    } finally {
      if (this.pendingVersion === check) this.pendingVersion = undefined;
    }
  }

  private async readBackendVersion(launcherKey: string): Promise<void> {
    this.checkedLauncher = undefined;
    const result = await this.callBackendJson(["plugin", "version"]);
    if (launcherKey !== this.launcherIdentity) return;
    if (result && typeof result === "object") {
      const record = result as Record<string, unknown>;
      // Build identity comes from the packaged build manifest on BOTH sides and
      // nowhere else (SYSTEM_BEHAVIOR §11.2). Installed package metadata is
      // never consulted: an editable install freezes it at whatever version
      // `pip install -e` was first run at, so it can report an ancient version
      // while executing current repository code — comparing it produced an
      // "update needed" banner that re-running setup could never clear.
      //
      // The backend seeds `build.backend_version` unconditionally and only then
      // overlays the manifest, so this field is always populated by any backend
      // that reports `build` at all. There is deliberately no metadata fallback
      // here; an absent value means the backend is too old to state its build
      // identity, which is itself the thing to report.
      const buildVersion = readString(record.build, "backend_version");
      const repoPath = record.repo_path;
      this.repoPath = typeof repoPath === "string" && repoPath ? repoPath : null;
      const launcher = this.backendCommandLabel
        ? ` from ${this.backendCommandLabel}`
        : "";

      if (!buildVersion) {
        this.backendVersion = "unknown";
        this.needsUpdate = true;
        this.updateMessage =
          `Incurator backend did not report a build identity${launcher}. ` +
          "Run setup to refresh this device.";
        this.updateActionLabel = "Run Setup";
        return;
      }

      this.backendVersion = buildVersion;
      this.checkedLauncher = launcherKey;
      const expectedBackendVersion = readString(localBuildManifest, "backend_version");
      if (!expectedBackendVersion) {
        // Our own bundle failed to state what it expects, so there is nothing
        // to compare against. Claiming a mismatch here would be the same
        // unclearable-banner bug in reverse.
        this.needsUpdate = false;
        this.updateMessage = "";
        this.updateActionLabel = "Run Setup";
        return;
      }
      this.needsUpdate = this.backendVersion !== expectedBackendVersion;
      this.updateMessage = this.needsUpdate
        ? `Incurator backend version mismatch. Expected ${expectedBackendVersion}, ` +
          `got ${this.backendVersion}${launcher}. Run setup to update this device.`
        : "";
      this.updateActionLabel = "Run Setup";
    }
  }

  async getSourceStatus(
    input?: string | {
      sourcePath?: string;
      fileHash?: string;
      zoteroAttachmentKey?: string;
    },
    signal?: AbortSignal,
  ): Promise<IncuratorSourceStatus> {
    const sourcePath = typeof input === "string" ? input : input?.sourcePath;
    const fileHash = typeof input === "string" ? undefined : input?.fileHash;
    const zoteroKey =
      typeof input === "string" ? undefined : input?.zoteroAttachmentKey;
    if (
      (!sourcePath && !fileHash && !zoteroKey) ||
      this.settings.incuratorEnabled === false
    ) {
      return { state: "unknown", message: "No source path available" };
    }

    const args = ["plugin", "source", "status"];
    if (fileHash) args.push("--file-hash", fileHash);
    if (sourcePath) args.push("--source-path", sourcePath);
    // A Reference-Mode source stores the vault-side STUB in `relpath`, never
    // the external PDF path — so looking it up by the PDF returns "untracked"
    // even when it is fully registered and built. `logical_source_id`
    // (`zotero:<key>`) is the identity that survives, and the backend's
    // `get_source_row` already matches on it; the plugin simply never sent it,
    // so an added Zotero PDF kept rendering "Add source" and stayed clickable.
    if (zoteroKey) args.push("--path", `zotero:${zoteroKey}`);
    const result = await this.callBackendJson(args, undefined, signal);
    if (!result || typeof result !== "object") return { state: "unknown", sourcePath };
    const record = result as Record<string, unknown>;
    if (record.registered === false) {
      return {
        state: "untracked",
        sourcePath,
        message: "Source is not registered in Incurator.",
        updatedAt: Date.now(),
      };
    }
    if (this.pickRecord(result).error) {
      return {
        state: "untracked",
        sourcePath,
        message: this.readString(this.pickRecord(result), ["error", "message"]),
      };
    }
    return this.normalizeStatus(result, sourcePath);
  }

  async ingestPdf(request: IncuratorIngestRequest): Promise<IncuratorSourceStatus> {
    const path = request.sourcePath || request.filePath;
    if (!path && !request.zoteroAttachmentKey) {
      return { state: "unknown", message: "No PDF path or Zotero attachment key available" };
    }

    const imported = await this.callBackendJson([
      "plugin", "source", "import",
      ...(path ? ["--file-path", path] : []),
      ...(request.zoteroAttachmentKey ? ["--zotero-attachment-key", request.zoteroAttachmentKey] : []),
      "--destination", request.destinationRelpath,
      "--policy", request.importMode === "copy" ? "mirror_03_to_04" : "reference",
    ]);
    if (!imported) {
      return {
        state: "unknown",
        sourcePath: path,
        destinationRelpath: request.destinationRelpath,
        message: "Incurator backend command is not available",
      };
    }
    const importRecord = this.pickRecord(imported);
    if (importRecord.ok === false || importRecord.error) {
      return {
        state: "error",
        sourcePath: path,
        destinationRelpath: request.destinationRelpath,
        message: this.readString(importRecord, ["error", "message"]) || "Source registration failed",
      };
    }
    const sourceId = this.readNumber(importRecord, ["sourceId", "source_id", "id"]);
    const relpath = this.readString(importRecord, ["relpath", "source_path", "path"]);
    const assetDir = this.resolvePdfAssetDir(request);
    const registered = await this.callBackendJson([
      "plugin", "source", "register",
      ...(sourceId ? ["--source-id", String(sourceId)] : []),
      ...(relpath ? ["--relpath", relpath] : []),
      ...(assetDir ? ["--asset-dir", assetDir] : []),
      "--build",
    ]);
    const status = this.normalizeStatus(registered || imported, path);
    status.sourceId = status.sourceId || sourceId;
    status.destinationRelpath = status.destinationRelpath || request.destinationRelpath || relpath;
    status.sourcePath = status.sourcePath || path;
    return status;
  }

  /**
   * Resolve the vault-relative folder for images extracted from an added PDF
   * (PLUGIN_SCHEMA §1.1). Zotero-backed PDFs reuse the first import profile's
   * asset spec with a per-item subfolder (display name, falling back to the
   * attachment key); other PDFs use a sanitized filename subfolder under the
   * `incuratorPdfAssetFolder` setting. Returns "" to omit --asset-dir so the
   * backend falls back to `05_Assets/<slug>/`.
   */
  private resolvePdfAssetDir(request: IncuratorIngestRequest): string {
    if (request.zoteroAttachmentKey) {
      const profile = this.settings.zoteroProfiles?.[0];
      if (profile) {
        const spec = resolveProfileAssetSpec(profile);
        const item = sanitizePathSegment(request.displayName || request.zoteroAttachmentKey);
        return joinVaultPath(spec.assetFolder, item);
      }
    }
    const baseFolder = (this.settings.incuratorPdfAssetFolder || "").trim();
    if (!baseFolder) return "";
    const path = request.filePath || request.sourcePath || "";
    const filename = path.split(/[\\/]/).pop() || "source";
    const slug = sanitizePathSegment(filename.replace(/\.pdf$/i, "")) || "source";
    return joinVaultPath(baseFolder, slug);
  }

  /**
   * Fire-and-forget auto-indexing for a PDF opened in the viewer.
   * Registers the file as an in-place reference and generates instant L1
   * (structural, no LLM) so backend PDF RAG becomes available
   * within seconds; L2/L3 are queued to the background worker.
   */
  async registerSource(filePath: string): Promise<IncuratorSourceStatus | null> {
    if (!filePath || this.settings.incuratorEnabled === false) return null;
    try {
      return await this.ingestPdf({
        filePath,
        sourcePath: filePath,
        destinationRelpath: "04_Resources",
        importMode: "reference",
      });
    } catch {
      return null;
    }
  }

  async getGitLog(limit = 10): Promise<{ ok: boolean; commits?: unknown[]; error?: string; message?: string }> {
    if (this.settings.incuratorEnabled === false) {
      return { ok: false, error: "backend_disabled", message: "Incurator backend is disabled." };
    }
    const result = await this.callBackendJson([
      "plugin", "git", "log",
      "--limit", String(limit),
    ]);
    return this.pickRecord(result) as { ok: boolean; commits?: unknown[]; error?: string; message?: string };
  }

  async getGitDiffStat(): Promise<{ ok: boolean; stat?: string; staged_stat?: string; error?: string; message?: string }> {
    if (this.settings.incuratorEnabled === false) {
      return { ok: false, error: "backend_disabled", message: "Incurator backend is disabled." };
    }
    const result = await this.callBackendJson(["plugin", "git", "diff", "--stat"]);
    return this.pickRecord(result) as { ok: boolean; stat?: string; staged_stat?: string; error?: string; message?: string };
  }

  async commitGitChanges(message: string): Promise<{ ok: boolean; commit?: string; error?: string; message?: string }> {
    if (this.settings.incuratorEnabled === false) {
      return { ok: false, error: "backend_disabled", message: "Incurator backend is disabled." };
    }
    const result = await this.callBackendJson([
      "plugin", "git", "commit",
      "--message", message,
    ]);
    return this.pickRecord(result) as { ok: boolean; commit?: string; error?: string; message?: string };
  }

  /**
   * Cross-device knowledge sync: import peer snapshots (and merge any Syncthing
   * conflict files), then export this device's snapshot if anything changed.
   * Runs in the backend subprocess so the Obsidian UI thread never parses JSONL.
   */
  async dbAutosync(): Promise<DbAutosyncResult> {
    if (this.settings.incuratorEnabled === false) {
      return { ok: false, error: "backend_disabled" };
    }
    const result = await this.callBackendJson(["db", "autosync", "--json", "--skip-reindex"]);
    if (!result) return { ok: false, error: "Empty response from backend" };
    const r = this.pickRecord(result);
    if (r.error) return { ok: false, error: r.error as string };
    return {
      ok: true,
      inserted: (r.inserted as number) ?? 0,
      updated: (r.updated as number) ?? 0,
      deleted: (r.deleted as number) ?? 0,
      rejected: (r.rejected as number) ?? 0,
      importedFiles: (r.imported_files as number) ?? 0,
      conflicts: Array.isArray(r.conflicts) ? (r.conflicts as string[]) : [],
      exported: (r.exported as string | null) ?? null,
    };
  }

  /**
   * Tell the backend a registered source moved inside the vault.
   *
   * Distinct from {@link rebindSource}, which re-points an EXTERNAL file and
   * therefore refuses Zotero-managed sources (Zotero owns the PDF path). A
   * vault-internal move changes only where our own entry lives: the content is
   * identical, so the backend keeps the content hash, every layer status, and
   * the whole derived closure. Zotero stubs move freely — the logical source id
   * identifies the document, not its folder.
   *
   * Fire-and-forget: a rename must never block Obsidian's own file handling.
   */
  async relocateSource(fromPath: string, toPath: string): Promise<boolean> {
    if (!fromPath || !toPath || this.settings.incuratorEnabled === false) return false;
    try {
      const result = await this.callBackendJson([
        "plugin", "source", "relocate",
        "--from", fromPath,
        "--to", toPath,
      ]);
      return Boolean((result as { ok?: boolean } | null)?.ok);
    } catch {
      // An unregistered file is the common case and is not an error worth
      // surfacing on every rename.
      return false;
    }
  }

  /**
   * Tell the backend a registered source's file left the vault.
   *
   * The backend MARKS the source and keeps its knowledge; it never retires the
   * dependency closure on our say-so. `wiki source rm` stays the explicit,
   * user-driven way to do that, so an accidental delete in Obsidian cannot
   * destroy extracted L1-L4 knowledge.
   */
  async markSourceFileMissing(fromPath: string, missing = true): Promise<boolean> {
    if (!fromPath || this.settings.incuratorEnabled === false) return false;
    try {
      const cmd = ["plugin", "source", "missing", "--from", fromPath];
      if (!missing) cmd.push("--restored");
      const result = await this.callBackendJson(cmd);
      return Boolean((result as { ok?: boolean } | null)?.ok);
    } catch {
      return false;
    }
  }

  async rebindSource(args: {
    sourceId?: number;
    sourcePath?: string;
    newPath: string;
    apply: boolean;
  }): Promise<IncuratorSourceStatus> {
    const cmd = [
      "plugin", "source", "rebind",
      "--new-path", args.newPath,
      args.apply ? "--apply" : "",
    ].filter(Boolean);
    if (args.sourceId) cmd.push("--source-id", String(args.sourceId));
    if (args.sourcePath) cmd.push("--source-path", args.sourcePath);
    const result = await this.callBackendJson(cmd);
    const status = this.normalizeStatus(result, args.sourcePath);
    status.candidatePath = status.candidatePath || args.newPath;
    return status;
  }

  async search(query: string, topK = 6): Promise<IncuratorHit[]> {
    if (!query.trim() || this.settings.incuratorEnabled === false) return [];
    const result = await this.callBackendJson([
      "plugin", "pdf", "search",
      "--query", query,
      "--limit", String(topK),
    ]);
    return this.normalizeHits(result);
  }

  async getPdfContext(args: {
    signal?: AbortSignal;
    filePath?: string;
    sourceId?: number;
    relpath?: string;
    sourcePath?: string;
    fileHash?: string;
    zoteroAttachmentKey?: string;
    zoteroCustomPaths?: string;
    query?: string;
    pageNum?: number;
    radius?: number;
    maxPages?: number;
  }): Promise<{
    pages: PdfWindowPage[];
    outline: PdfOutlineItem[];
    totalPages: number;
    sourceTracked: boolean;
    isEmptyPdf: boolean;
    contextSource?: "durable_l1_projection" | "ephemeral_parse";
    degradedReason?: string;
  } | null> {
    if (
      this.settings.incuratorEnabled === false ||
      (!args.filePath && !args.sourceId && !args.relpath && !args.sourcePath && !args.fileHash && !args.zoteroAttachmentKey)
    ) return null;
    const cmd = [
      "plugin", "pdf", "context",
      "--query", args.query || "",
      "--page-num", String(args.pageNum ?? 0),
      "--radius", String(args.radius ?? 2),
      "--max-pages", String(args.maxPages ?? 8),
    ];
    if (args.filePath) cmd.push("--file-path", args.filePath);
    if (args.sourceId) cmd.push("--source-id", String(args.sourceId));
    if (args.relpath) cmd.push("--relpath", args.relpath);
    if (args.sourcePath) cmd.push("--source-path", args.sourcePath);
    if (args.fileHash) cmd.push("--file-hash", args.fileHash);
    if (args.zoteroAttachmentKey) cmd.push("--zotero-attachment-key", args.zoteroAttachmentKey);
    if (args.zoteroCustomPaths) cmd.push("--zotero-custom-paths", args.zoteroCustomPaths);
    const result = await this.callBackendJson(cmd, undefined, args.signal);
    if (!result || typeof result !== "object") return null;
    const r = result as Record<string, unknown>;
    if (r["ok"] === false) return null;
    return {
      pages: this.normalizeWindowPages(r["pages"]),
      outline: this.normalizeOutline(r["outline"]),
      totalPages: typeof r["total_pages"] === "number" ? r["total_pages"] : 0,
      sourceTracked: r["source_tracked"] === true,
      isEmptyPdf: r["is_empty_pdf"] === true,
      contextSource:
        r["context_source"] === "durable_l1_projection" || r["context_source"] === "ephemeral_parse"
          ? r["context_source"]
          : undefined,
      degradedReason: typeof r["degraded_reason"] === "string" ? r["degraded_reason"] : undefined,
    };
  }

  async getPdfToc(filePath: string): Promise<PdfOutlineItem[]> {
    if (!filePath || this.settings.incuratorEnabled === false) return [];
    const result = await this.callBackendJson([
      "plugin", "pdf", "toc",
      "--file-path", filePath,
    ]);
    return this.normalizeOutline(result);
  }

  async getPdfRagHits(args: {
    signal?: AbortSignal;
    query: string;
    sourcePath?: string;
    documentId?: string;
    topK: number;
  }): Promise<PdfRagHit[]> {
    if (!args.query.trim() || this.settings.incuratorEnabled === false) return [];
    const result = await this.callBackendJson([
      "plugin", "pdf", "search",
      "--query", args.query,
      ...(args.sourcePath ? ["--source-path", args.sourcePath] : []),
      "--limit", String(args.topK),
    ], undefined, args.signal);
    return this.normalizeRagHits(result);
  }

  async transcribePdfRegion(args: {
    imageFile?: string;
    text?: string;
    workspacePath?: string;
    /** "page" for a whole rendered page; omit for a user-drawn crop. */
    scope?: "page" | "region";
  }): Promise<PdfTranscribeResult> {
    if (this.settings.incuratorEnabled === false) {
      return { ok: false, error: "backend_disabled" };
    }
    const result = await this.callBackendJson([
      "plugin", "pdf", "transcribe",
      ...(args.imageFile ? ["--image-file", args.imageFile] : []),
      ...(args.text ? ["--text", args.text] : []),
      ...(args.workspacePath ? ["--workspace-path", args.workspacePath] : []),
      ...(args.scope ? ["--scope", args.scope] : []),
    ]);
    return this.normalizePdfTranscribeResult(result);
  }

  async curatorQuery(
    question: string,
    opts: {
      workspacePath?: string;
      forceNew?: boolean;
      chatDiagnostics?: ChatDiagnosticContext;
      inputLanguage?: string;
      englishQuery?: string;
      finalOutputLanguage?: string;
    } = {}
  ): Promise<CuratorQueryResult> {
    const empty: CuratorQueryResult = { ok: false, question, error: "Incurator backend query command is not available" };
    if (!question.trim() || this.settings.incuratorEnabled === false) return empty;

    const result = await this.callBackendJson([
      "plugin", "query",
      "--question", question,
      ...(opts.inputLanguage ? ["--input-language", opts.inputLanguage] : []),
      ...(opts.englishQuery ? ["--english-query", opts.englishQuery] : []),
      ...(opts.finalOutputLanguage ? ["--final-output-language", opts.finalOutputLanguage] : []),
      ...(opts.workspacePath ? ["--workspace-path", opts.workspacePath] : []),
      ...(opts.forceNew ? ["--force-new"] : []),
    ], undefined, undefined, opts.chatDiagnostics);
    return this.normalizeCuratorQueryResult(result, question, empty);
  }

  async fetchContext(
    query: string,
    opts: {
      signal?: AbortSignal;
      knowledgeMode?: KnowledgeMode;
      chatDiagnostics?: ChatDiagnosticContext;
      workspacePath?: string;
      limitTokens?: number;
    } = {}
  ): Promise<CuratorContextPack> {
    const empty: CuratorContextPack = {
      ok: false,
      operation: "context_fetch",
      error: "Incurator backend context command is not available",
    };
    if (!query.trim() || this.settings.incuratorEnabled === false) return empty;

    // A legacy fetch may silently run the full pipeline. A named mode must
    // never fall back to that path, even if the launcher changes mid-check.
    if (opts.knowledgeMode) {
      opts.signal?.throwIfAborted();
      const launcher = this.launcherIdentity;
      // An in-place update preserves the command. Only reuse a positive
      // match and never replay the question that encountered a mismatch.
      if (this.checkedLauncher !== launcher || this.backendVersion !== this.pluginVersion) {
        await this.checkBackendVersion();
      }
      opts.signal?.throwIfAborted();
      if (!this.available || launcher !== this.launcherIdentity ||
          this.checkedLauncher !== launcher || this.backendVersion !== this.pluginVersion) {
        return {...empty, error: "Knowledge modes require a matching Incurator backend."};
      }
    }

    const result = await this.callBackendJson([
      "plugin", "context", "fetch",
      "--query", query,
      ...(opts.workspacePath ? ["--workspace-path", opts.workspacePath] : []),
      ...(opts.limitTokens ? ["--limit-tokens", String(opts.limitTokens)] : []),
      ...(opts.knowledgeMode ? ["--knowledge-mode", opts.knowledgeMode] : []),
      // Older launchers reject unknown options. Retain their original
      // fetch and project locally until a matching version is confirmed.
      ...(this.backendVersion === this.pluginVersion && this.checkedLauncher === this.launcherIdentity
        ? ["--max-items", String(INITIAL_EVIDENCE_ITEMS)] : []),
    ], undefined, opts.signal, opts.chatDiagnostics);
    return this.normalizeContextPack(result, empty);
  }

  async expandContext(args: {
    packId: string;
    handles: string[];
    expectedSnapshotId: string;
    workspacePath?: string;
    limitTokens?: number;
  }): Promise<CuratorContextPack> {
    const empty: CuratorContextPack = {
      ok: false,
      operation: "context_expand",
      error: "Incurator backend context command is not available",
    };
    if (!args.packId || !args.handles.length || !args.expectedSnapshotId || this.settings.incuratorEnabled === false) {
      return empty;
    }

    const result = await this.callBackendJson([
      "plugin", "context", "expand",
      "--pack-id", args.packId,
      "--expected-snapshot-id", args.expectedSnapshotId,
      ...(args.limitTokens ? ["--limit-tokens", String(args.limitTokens)] : []),
      ...(args.workspacePath ? ["--workspace-path", args.workspacePath] : []),
      ...args.handles.flatMap((handle) => ["--handle", handle]),
    ]);
    return this.normalizeContextPack(result, empty);
  }

  async verifyContext(args: {
    packId: string;
    verificationHandle: string;
    expectedSnapshotId: string;
    workspacePath?: string;
  }): Promise<CuratorContextPack> {
    const empty: CuratorContextPack = {
      ok: false,
      operation: "context_verify",
      error: "Incurator backend context command is not available",
    };
    if (!args.packId || !args.verificationHandle || !args.expectedSnapshotId || this.settings.incuratorEnabled === false) {
      return empty;
    }

    const result = await this.callBackendJson([
      "plugin", "context", "verify",
      "--pack-id", args.packId,
      "--verification-handle", args.verificationHandle,
      "--expected-snapshot-id", args.expectedSnapshotId,
      ...(args.workspacePath ? ["--workspace-path", args.workspacePath] : []),
    ]);
    return this.normalizeContextPack(result, empty);
  }

  async feedbackContext(args: {
    traceId: string;
    packId: string;
    feedbackType: CuratorFeedbackType;
    statement: string;
    client?: string;
    purpose?: string;
    targetItemId?: string;
    targetRecordId?: string;
    reviewedSpanIds?: string[];
    workspacePath?: string;
  }): Promise<CuratorContextFeedbackResult> {
    const empty: CuratorContextFeedbackResult = {
      ok: false,
      operation: "context_feedback",
      error: "Incurator backend context command is not available",
    };
    if (!args.traceId || !args.packId || !args.feedbackType || !args.statement.trim() || this.settings.incuratorEnabled === false) {
      return empty;
    }

    const result = await this.callBackendJson([
      "plugin", "context", "feedback",
      "--trace-id", args.traceId,
      "--pack-id", args.packId,
      "--feedback-type", args.feedbackType,
      "--statement", args.statement,
      ...(args.client ? ["--client", args.client] : []),
      ...(args.purpose ? ["--purpose", args.purpose] : []),
      ...(args.targetItemId ? ["--target-item-id", args.targetItemId] : []),
      ...(args.targetRecordId ? ["--target-record-id", args.targetRecordId] : []),
      ...(args.workspacePath ? ["--workspace-path", args.workspacePath] : []),
      ...(args.reviewedSpanIds ?? []).flatMap((id) => ["--reviewed-span-id", id]),
    ]);
    return (result as CuratorContextFeedbackResult) ?? empty;
  }

  async promoteAnswer(
    question: string,
    answer: string,
    workspacePath?: string,
    sourceSpanIds?: string[]
  ): Promise<PromoteAnswerResult> {
    const empty: PromoteAnswerResult = { ok: false, error: "Incurator backend promote command is not available" };
    if (!question || !answer || this.settings.incuratorEnabled === false) return empty;

    // Pass the answer's query-trace source_span_ids so the promoted 02_Wiki/ note
    // gets a `## Sources` section linking the original source documents — making
    // them visible in Obsidian's Graph view / Backlinks (the hidden DAG can't).
    const result = await this.callBackendJson([
      "plugin", "promote",
      "--question", question,
      "--answer", answer,
      ...(workspacePath ? ["--workspace-path", workspacePath] : []),
      ...(sourceSpanIds && sourceSpanIds.length
        ? ["--source-span-ids", JSON.stringify(sourceSpanIds)]
        : []),
    ]);
    return this.normalizePromoteResult(result, empty);
  }

  // -- v0.3.1 curation-native interfaces ------------------------------------

  async getCuratePlan(workspacePath: string): Promise<IncuratorCuratePlan> {
    const empty: IncuratorCuratePlan = { ok: false, error: "Incurator backend is not available" };
    if (!workspacePath || this.settings.incuratorEnabled === false) return empty;
    const result = await this.callBackendJson([
      "plugin", "curate", "plan", "--workspace-path", workspacePath,
    ]);
    return (result as IncuratorCuratePlan) ?? empty;
  }

  async getPromptTrace(traceId: string, workspacePath = ""): Promise<IncuratorPromptTrace> {
    const empty: IncuratorPromptTrace = { ok: false, error: "Incurator backend is not available" };
    if (!traceId || this.settings.incuratorEnabled === false) return empty;
    const result = await this.callBackendJson([
      "plugin", "prompt", "trace", "--trace-id", traceId,
      ...(workspacePath ? ["--workspace-path", workspacePath] : []),
    ]);
    return (result as IncuratorPromptTrace) ?? empty;
  }

  async listInsightCandidates(
    workspacePath: string, status = "pending"
  ): Promise<IncuratorInsightListResult> {
    const empty: IncuratorInsightListResult = { ok: false, candidates: [], error: "Incurator backend is not available" };
    if (this.settings.incuratorEnabled === false) return empty;
    const result = await this.callBackendJson([
      "plugin", "insight", "list",
      ...(workspacePath ? ["--workspace-path", workspacePath] : []),
      "--status", status,
    ]);
    return (result as IncuratorInsightListResult) ?? empty;
  }

  async promoteInsight(
    insightId: string, workspacePath = ""
  ): Promise<IncuratorInsightPromoteResult> {
    const empty: IncuratorInsightPromoteResult = { ok: false, insightId, error: "Incurator backend is not available" };
    if (!insightId || this.settings.incuratorEnabled === false) return empty;
    const result = await this.callBackendJson([
      "plugin", "insight", "promote", "--insight-id", insightId,
      ...(workspacePath ? ["--workspace-path", workspacePath] : []),
    ]);
    return (result as IncuratorInsightPromoteResult) ?? empty;
  }

  async listSynthesisNodes(
    workspacePath = "", limit = 50
  ): Promise<IncuratorSynthesisListResult> {
    const empty: IncuratorSynthesisListResult = { ok: false, synthesis: [], error: "Incurator backend is not available" };
    if (this.settings.incuratorEnabled === false) return empty;
    const result = await this.callBackendJson([
      "plugin", "synthesis", "list",
      ...(workspacePath ? ["--workspace-path", workspacePath] : []),
      "--limit", String(limit),
    ]);
    return (result as IncuratorSynthesisListResult) ?? empty;
  }

  async getSynthesisAudit(
    synthesisId: string, workspacePath = ""
  ): Promise<IncuratorSynthesisAuditResult> {
    const empty: IncuratorSynthesisAuditResult = { ok: false, synthesisId, error: "Incurator backend is not available" };
    if (!synthesisId || this.settings.incuratorEnabled === false) return empty;
    const result = await this.callBackendJson([
      "plugin", "synthesis", "show", "--synthesis-id", synthesisId,
      ...(workspacePath ? ["--workspace-path", workspacePath] : []),
    ]);
    return (result as IncuratorSynthesisAuditResult) ?? empty;
  }

  async getZoteroStatus(): Promise<ZoteroStatus> {
    const result = await this.callBackendJson([
      "plugin", "zotero", "status",
      ...this.zoteroCustomPathArgs(),
    ]);
    return this.normalizeZoteroStatus(result);
  }

  async initZotero(dataDir = "", linkedBaseDir = ""): Promise<ZoteroStatus> {
    const result = await this.callBackendJson([
      "plugin", "zotero", "init",
      ...(dataDir ? ["--data-dir", dataDir] : []),
      ...(linkedBaseDir ? ["--linked-base-dir", linkedBaseDir] : []),
      ...this.zoteroCustomPathArgs(),
    ]);
    return this.normalizeZoteroStatus(result);
  }

  async searchZoteroItems(query: string, limit = 20): Promise<unknown[]> {
    const result = await this.callBackendJson([
      "plugin", "zotero", "search",
      "--query", query,
      "--limit", String(limit),
      ...this.zoteroCustomPathArgs(),
    ]);
    const record = this.pickRecord(result);
    if (record.ok === false) throw new Error(this.readString(record, ["error", "state"]) || "Zotero search failed");
    return this.readArray(result);
  }

  async getZoteroItemMetadata(itemKey: string, citationStyle = ""): Promise<unknown> {
    const result = await this.callBackendJson([
      "plugin", "zotero", "metadata",
      "--item-key", itemKey,
      ...(citationStyle ? ["--citation-style", citationStyle] : []),
      ...this.zoteroCustomPathArgs(),
    ]);
    const record = this.pickRecord(result);
    if (record.ok === false || !record.metadata) {
      throw new Error(this.readString(record, ["error", "state"]) || "Failed to fetch Zotero metadata");
    }
    return record.metadata;
  }

  async getZoteroAnnotations(attachmentKey: string): Promise<unknown[]> {
    const result = await this.callBackendJson([
      "plugin", "zotero", "annotations",
      "--attachment-key", attachmentKey,
      ...this.zoteroCustomPathArgs(),
    ]);
    const record = this.pickRecord(result);
    if (record.ok === false) throw new Error(this.readString(record, ["error", "state"]) || "Failed to fetch Zotero annotations");
    return this.readArray(record.annotations);
  }

  async resolveZoteroPdf(attachmentKey: string): Promise<ZoteroPdfResolution> {
    const result = await this.callBackendJson([
      "plugin", "zotero", "resolve-pdf",
      "--attachment-key", attachmentKey,
      ...this.zoteroCustomPathArgs(),
    ]);
    const record = this.pickRecord(result);
    return {
      ok: record.ok === true,
      path: this.readString(record, ["path"]),
      attachmentKey: this.readString(record, ["attachment_key", "attachmentKey"]),
      state: this.readString(record, ["state"]),
      error: this.readString(record, ["error", "message"]),
      dbPath: this.readString(record, ["db_path", "dbPath"]),
      zoteroDb: this.readString(record, ["zotero_db", "zoteroDb"]),
      rootsChecked: this.readArray(record.roots_checked).filter((item): item is string => typeof item === "string"),
      pathsChecked: this.readArray(record.paths_checked).filter((item): item is string => typeof item === "string"),
    };
  }

  private zoteroCustomPathArgs(): string[] {
    return [];
  }

  /** Persist a provider secret so it outlives the plugin process.
   *
   *  The key is deliberately stripped from `data.json` (PLUGIN_SCHEMA §2.4) so it
   *  cannot ride Obsidian Sync or a git-tracked vault, and its only other restore
   *  path was `process.env`, which a GUI-launched Obsidian does not have — so it
   *  was memory-only and every update lost it. The backend stores it encrypted
   *  under a machine-local path.
   *
   *  The plugin's key and the backend's own are configured SEPARATELY on purpose,
   *  so this uses its own name. What is shared is the encryption, not the value. */
  async setSecret(name: string, value: string): Promise<boolean> {
    if (!value.trim()) return false;
    // Secret values must never be command-line arguments: process listings and
    // crash diagnostics can expose argv to other processes on the same host.
    // The backend accepts `--value -` as a stdin sentinel, so only the sentinel
    // appears in argv and the actual key travels through the private pipe.
    const result = await this.callBackendJson(
      ["plugin", "secret", "set", "--name", name, "--value", "-"],
      value
    );
    return Boolean(result && typeof result === "object" && (result as Record<string, unknown>).ok === true);
  }

  /** Read a stored provider secret, or "" when there is none.
   *
   *  Absence is a normal first-run state, not an error: the caller should prompt
   *  for a key rather than surface a failure. */
  async getSecret(name: string): Promise<string> {
    const result = await this.callBackendJson(["plugin", "secret", "get", "--name", name]);
    if (!result || typeof result !== "object") return "";
    const record = result as Record<string, unknown>;
    return typeof record.value === "string" ? record.value : "";
  }

  /** Forget a stored provider secret. Used by sign-out.
   *
   *  Clearing `settings.deepseekApiKey` is NOT a sign-out on its own. The key
   *  lives in a second place — the backend's encrypted machine-local store —
   *  and `restoreDeepseekKeyFromStore()` reads it back at launch, so without
   *  this call the user signs out, restarts, and is silently signed in again.
   *
   *  Resolves true only on a confirmed delete; a missing backend or an absent
   *  key both resolve false, and neither should block the rest of sign-out. */
  async deleteSecret(name: string): Promise<boolean> {
    const result = await this.callBackendJson(["plugin", "secret", "rm", "--name", name]);
    if (!result || typeof result !== "object") return false;
    return (result as Record<string, unknown>).deleted === true;
  }

  /** Which folders Incurator can read, and which to grant when it cannot.
   *
   *  The backend owns this: `file_access.probe` classifies a path and
   *  `grant_root` names the folder. The plugin renders rows and decides nothing
   *  — a second implementation of "what is a root" in TypeScript is a second
   *  thing to drift. */
  async accessReport(): Promise<AccessReport> {
    const result = await this.callBackendJson(["plugin", "access"]);
    const payload = result as { roots?: unknown; platform?: unknown } | null;
    // The BACKEND's platform. It is the process that holds the permission, so
    // its OS decides what the fix is; the plugin's own platform is irrelevant
    // and would be wrong the moment the backend runs anywhere else.
    const platform = typeof payload?.platform === "string" ? payload.platform : "";
    const roots = payload?.roots;
    if (!Array.isArray(roots)) return { platform, roots: [] };
    const parsed = roots.flatMap((raw) => {
      const row = raw as Record<string, unknown>;
      const path = typeof row.path === "string" ? row.path : "";
      if (!path) return [];
      return [{
        label: typeof row.label === "string" ? row.label : path,
        path,
        state: (typeof row.state === "string" ? row.state : "missing") as AccessRoot["state"],
        // The folder to open in a picker. Read it — the Zotero resolution path
        // has emitted this field for releases and its normaliser never did,
        // which is why no surface could name a folder.
        grantFolder: typeof row.grant_folder === "string" ? row.grant_folder : "",
        detail: typeof row.detail === "string" ? row.detail : "",
      }];
    });
    return { platform, roots: parsed };
  }

  private async callBackendJson(cmdArgs: string[], stdinData?: string, signal?: AbortSignal, diagnostics?: ChatDiagnosticContext): Promise<unknown | null> {
    if (!this.backendJson) return null;
    try {
      signal?.throwIfAborted();
      const result = diagnostics
        ? await this.backendJson(cmdArgs, stdinData, signal, diagnostics)
        : await this.backendJson(cmdArgs, stdinData, signal);
      signal?.throwIfAborted();
      return result;
    } catch (err) {
      if (signal?.aborted) throw err;
      logger.warn("Backend JSON command failed:", err);
      return null;
    }
  }

  private normalizeCuratorQueryResult(
    result: unknown,
    question: string,
    empty: CuratorQueryResult
  ): CuratorQueryResult {
    if (!result || typeof result !== "object") return empty;
    const r = result as Record<string, unknown>;
    return {
      ok: r.ok === true,
      answer: typeof r.answer === "string" ? r.answer : undefined,
      cache_hit: typeof r.cache_hit === "boolean" ? r.cache_hit : undefined,
      fallback: typeof r.fallback === "string" ? r.fallback : undefined,
      fallback_hits: Array.isArray(r.fallback_hits)
        ? (r.fallback_hits as CuratorQueryResult["fallback_hits"])
        : undefined,
      question: typeof r.question === "string" ? r.question : question,
      input_language: typeof r.input_language === "string" ? r.input_language : undefined,
      english_query: typeof r.english_query === "string" ? r.english_query : undefined,
      final_output_language: typeof r.final_output_language === "string" ? r.final_output_language : undefined,
      trace: r.trace as CuratorQueryResult["trace"],
      error: typeof r.error === "string" ? r.error : undefined,
      route: typeof r.route === "string" ? (r.route as CuratorQueryResult["route"]) : undefined,
      trace_id: typeof r.trace_id === "string" ? r.trace_id : undefined,
      pack_id: typeof r.pack_id === "string" || r.pack_id === null ? r.pack_id : undefined,
      snapshot:
        r.snapshot && typeof r.snapshot === "object" && !Array.isArray(r.snapshot)
          ? (r.snapshot as Record<string, unknown>)
          : r.snapshot === null
            ? null
            : undefined,
      budget:
        r.budget && typeof r.budget === "object" && !Array.isArray(r.budget)
          ? (r.budget as Record<string, unknown>)
          : r.budget === null
            ? null
            : undefined,
      prompt_trace_ids: Array.isArray(r.prompt_trace_ids) ? (r.prompt_trace_ids as string[]) : undefined,
      source_span_ids: Array.isArray(r.source_span_ids) ? (r.source_span_ids as string[]) : undefined,
      community_report_ids: Array.isArray(r.community_report_ids) ? (r.community_report_ids as string[]) : undefined,
      synthesis_node_ids: Array.isArray(r.synthesis_node_ids) ? (r.synthesis_node_ids as string[]) : undefined,
      memory_path_ids: Array.isArray(r.memory_path_ids) ? (r.memory_path_ids as string[]) : undefined,
      insight_candidate_ids: Array.isArray(r.insight_candidate_ids) ? (r.insight_candidate_ids as string[]) : undefined,
      warnings: Array.isArray(r.warnings) ? (r.warnings as string[]) : undefined,
    };
  }

  private withVerifiedHeading<T extends {locator?: Record<string, unknown> | null}>(item: T): T {
    const loc = item?.locator;
    if (!this.metadata || !loc || loc.locator_status !== "exact" || loc.block_id || loc.external_uri ||
        (loc.source_kind !== "vault_markdown" && loc.source_kind !== "promoted_wiki") ||
        typeof loc.relpath !== "string" || !/\.md$/i.test(loc.relpath) ||
        typeof loc.heading !== "string" || !loc.heading) return item;
    // Import assigns a section title even to headingless notes. Validate
    // against the exact vault file, since its title can also be a real H1.
    const heading = loc.heading.normalize("NFC");
    // macOS can supply a decomposed file path while Obsidian indexes NFC.
    const normalized = loc.relpath.normalize("NFC");
    const original = this.metadata.getCache(loc.relpath);
    const cache = original ?? (normalized !== loc.relpath ? this.metadata.getCache(normalized) : null);
    const relpath = !original && cache ? normalized : loc.relpath;
    const match = cache?.headings?.find(h => h.heading.normalize("NFC") === heading);
    if (match) return {...item, locator: {...loc, relpath, heading: match.heading}};
    return {...item, locator: {...loc, relpath, heading: null, page_number: null, locator_status: "fallback_file"}};
  }

  private normalizeContextPack(
    result: unknown,
    empty: CuratorContextPack
  ): CuratorContextPack {
    if (!result || typeof result !== "object") return empty;
    const r = result as Record<string, unknown>;
    return {
      ok: r.ok === true,
      operation: typeof r.operation === "string" ? r.operation : undefined,
      contract_version: typeof r.contract_version === "string" ? r.contract_version : undefined,
      pack_id: typeof r.pack_id === "string" ? r.pack_id : undefined,
      root_pack_id: typeof r.root_pack_id === "string" ? r.root_pack_id : undefined,
      expansion_refused: Array.isArray(r.expansion_refused) ? r.expansion_refused : undefined,
      trace_id: typeof r.trace_id === "string" ? r.trace_id : undefined,
      retrieval_execution_id:
        typeof r.retrieval_execution_id === "string" ? r.retrieval_execution_id : undefined,
      route: typeof r.route === "string" ? r.route : undefined,
      route_reason: typeof r.route_reason === "string" ? r.route_reason : undefined,
      workspace_id: typeof r.workspace_id === "string" ? r.workspace_id : undefined,
      policy: normalizePolicy(r.policy),
      persona: normalizePersona(r.persona),
      snapshot:
        r.snapshot && typeof r.snapshot === "object" && !Array.isArray(r.snapshot)
          ? (r.snapshot as Record<string, unknown>)
          : undefined,
      budget:
        r.budget && typeof r.budget === "object" && !Array.isArray(r.budget)
          ? (r.budget as Record<string, unknown>)
          : undefined,
      coverage:
        r.coverage && typeof r.coverage === "object" && !Array.isArray(r.coverage)
          ? (r.coverage as Record<string, unknown>)
          : undefined,
      actions: Array.isArray(r.actions) ? (r.actions as Array<Record<string, unknown>>) : undefined,
      // Missing or malformed arrays are unknown. Never normalize them to
      // empty lists that a consumer might read as a clean check.
      dependencies: Array.isArray(r.dependencies) && r.dependencies.every(id => typeof id === "string")
        ? r.dependencies : undefined,
      contradictions: Array.isArray(r.contradictions) && r.contradictions.every(id => typeof id === "string")
        ? r.contradictions : undefined,
      // Verify returns one record. Apply the same Obsidian locator check as
      // fetch so a refresh cannot restore an unverified heading.
      item: r.item && typeof r.item === "object" && !Array.isArray(r.item)
        ? this.withVerifiedHeading(r.item as NonNullable<CuratorContextPack["item"]>) : undefined,
      items: Array.isArray(r.items)
        ? (r.items as NonNullable<CuratorContextPack["items"]>).map(item => this.withVerifiedHeading(item))
        : undefined,
      evidence: Array.isArray(r.evidence)
        ? (r.evidence as NonNullable<CuratorContextPack["evidence"]>).map(item => this.withVerifiedHeading(item))
        : undefined,
      source_span_ids: Array.isArray(r.source_span_ids) ? (r.source_span_ids as string[]) : undefined,
      community_report_ids: Array.isArray(r.community_report_ids)
        ? (r.community_report_ids as string[])
        : undefined,
      synthesis_node_ids: Array.isArray(r.synthesis_node_ids) ? (r.synthesis_node_ids as string[]) : undefined,
      memory_path_ids: Array.isArray(r.memory_path_ids) ? (r.memory_path_ids as string[]) : undefined,
      warnings: Array.isArray(r.warnings) ? (r.warnings as string[]) : undefined,
      next: Array.isArray(r.next) ? (r.next as Array<Record<string, unknown>>) : undefined,
      error: typeof r.error === "string" ? r.error : undefined,
      error_type: typeof r.error_type === "string" ? r.error_type : undefined,
      expected_snapshot_id:
        typeof r.expected_snapshot_id === "string" ? r.expected_snapshot_id : undefined,
      current_snapshot_id:
        typeof r.current_snapshot_id === "string" ? r.current_snapshot_id : undefined,
      resolution: typeof r.resolution === "string" ? r.resolution : undefined,
    };
  }

  private normalizePromoteResult(
    result: unknown,
    empty: PromoteAnswerResult
  ): PromoteAnswerResult {
    if (!result || typeof result !== "object") return empty;
    const r = result as Record<string, unknown>;
    return {
      ok: r.ok === true,
      promoted_to: typeof r.promoted_to === "string" ? r.promoted_to : undefined,
      error: typeof r.error === "string" ? r.error : undefined,
    };
  }

  private normalizeZoteroStatus(result: unknown): ZoteroStatus {
    const record = this.pickRecord(result);
    return {
      ok: record.ok === true,
      state: this.readString(record, ["state"]) || (record.ok === true ? "ready" : "unknown"),
      dataDir: this.readString(record, ["data_dir", "dataDir"]),
      dbPath: this.readString(record, ["db_path", "dbPath"]),
      rootsChecked: this.readArray(record.roots_checked).filter((item): item is string => typeof item === "string"),
      issues: this.readArray(record.issues).filter((item): item is Record<string, unknown> => !!item && typeof item === "object" && !Array.isArray(item)),
      error: this.readString(record, ["error", "message"]),
    };
  }

  private normalizeStatus(value: unknown, sourcePath?: string): IncuratorSourceStatus {
    const record = this.pickRecord(value);
    let state = this.normalizeState(
      this.readString(record, ["state", "status", "ingest_state", "result"]) || "unknown"
    );
    const l1 = this.readBoolean(record, ["l1_complete"]) || this.readString(record, ["l1_status"]) === "done";
    const l2 = this.readBoolean(record, ["l2_complete"]) || this.readString(record, ["l2_status"]) === "done";
    const l3 = this.readBoolean(record, ["l3_complete"]) || this.readString(record, ["l3_status"]) === "done";
    const l4 = this.readBoolean(record, ["l4_complete"]) || this.readString(record, ["l4_status"]) === "done";
    const layerError = Boolean(
      this.readString(record, ["layer_error", "error_reason"]) ||
      ["l1", "l2", "l3", "l4"].some((layer) => this.readString(record, [`${layer}_status`]) === "error")
    );
    const pendingJobs = this.readArray(record.jobs_pending);
    if (record.ok === false) {
      state = "error";
    } else if (layerError) {
      state = "error";
    } else if (state === "unknown" || state === "queued" || state === "l1_ready" || state === "l2_ready" || state === "l3_ready" || state === "l4_ready") {
      if (l4) state = "l4_ready";
      else if (l3) state = "l3_ready";
      else if (l2) state = "l2_ready";
      else if (l1 && pendingJobs.length > 0) state = "queued";
      else if (l1) state = "l1_ready";
    }
    if (state === "unknown" && record.ok === true) {
      state = record.context_id || record.contextId ? "l1_ready" : "queued";
    }

    let runningLayer: string | undefined;
    if (state === "running") {
      for (const layer of ["l4", "l3", "l2", "l1"]) {
        const layerStatus = this.readString(record, [`${layer}_status`]);
        if (layerStatus === "running") {
          runningLayer = layer;
          break;
        }
      }
    }

    return {
      state,
      l1Complete: l1,
      l2Complete: l2,
      l3Complete: l3,
      l4Complete: l4,
      sourceId: this.readNumber(record, ["sourceId", "source_id", "id"]),
      sourcePath: this.readString(record, ["sourcePath", "source_path", "file_path", "path"]) || sourcePath,
      destinationRelpath: this.readString(record, [
        "destinationRelpath",
        "destination_relpath",
        "destination",
      ]),
      contextId: this.readString(record, ["contextId", "context_id", "document_id"]),
      pageCount: this.readNumber(record, ["pageCount", "page_count", "pages"]),
      currentPath: this.readString(record, ["currentPath", "current_path", "external_path"]),
      candidatePath: this.readString(record, ["candidatePath", "candidate_path"]),
      requiresRebind: this.readBoolean(record, ["requiresRebind", "requires_rebind"]),
      message: this.readString(record, ["message", "detail", "error"]),
      updatedAt: Date.now(),
      runningLayer,
    };
  }

  private normalizeHits(value: unknown): IncuratorHit[] {
    return this.readArray(value).map((item) => {
      const record = this.pickRecord(item);
      return {
        title: this.readString(record, ["title", "name"]),
        path: this.readString(record, ["path", "source_path", "file_path"]),
        snippet: this.readString(record, ["snippet", "text", "content", "summary"]) || "",
        score: this.readNumber(record, ["score", "rank"]),
        sourceId: this.readNumber(record, ["sourceId", "source_id", "id"]),
        pageNum: this.readNumber(record, ["pageNum", "page_num", "page"]),
      };
    }).filter((hit) => hit.snippet || hit.path || hit.title);
  }

  private normalizeWindowPages(value: unknown): PdfWindowPage[] {
    return this.readArray(value).map((item) => {
      const record = this.pickRecord(item);
      return {
        pageNum: this.readNumber(record, ["pageNum", "page_num", "page"]) || 0,
        text: this.readString(record, ["text", "content", "snippet"]) || "",
      };
    }).filter((page) => page.pageNum > 0 && page.text.trim());
  }

  private normalizeOutline(value: unknown): PdfOutlineItem[] {
    return this.readArray(value).map((item) => {
      const record = this.pickRecord(item);
      return {
        title: this.readString(record, ["title", "label", "name"]) || "Untitled",
        pageNum: this.readNumber(record, ["pageNum", "page_num", "page"]),
        level: this.readNumber(record, ["level", "depth"]) || 0,
      };
    }).filter((item) => item.title.trim());
  }

  private normalizeRagHits(value: unknown): PdfRagHit[] {
    return this.readArray(value).map((item) => {
      const record = this.pickRecord(item);
      return {
        pageNum: this.readNumber(record, ["pageNum", "page_num", "page"]) || 0,
        score: this.readNumber(record, ["score", "rank"]) || 0,
        snippet: this.readString(record, ["snippet", "text", "content"]) || "",
        sectionTitle: this.readString(record, ["sectionTitle", "section_title", "section"]),
      };
    }).filter((hit) => hit.pageNum > 0 && hit.snippet.trim());
  }

  private normalizePdfTranscribeResult(value: unknown): PdfTranscribeResult {
    if (!value || typeof value !== "object") {
      return { ok: false, error: "Empty response from backend" };
    }
    const record = this.pickRecord(value);
    return {
      ok: record.ok === true,
      latex: this.readString(record, ["latex"]) || undefined,
      model: this.readString(record, ["model"]) || undefined,
      error: this.readString(record, ["error"]) || undefined,
    };
  }

  private readArray(value: unknown): unknown[] {
    if (Array.isArray(value)) return value;
    const record = this.pickRecord(value);
    for (const key of ["items", "results", "hits", "pages", "outline", "window"]) {
      const nested = record[key];
      if (Array.isArray(nested)) return nested;
    }
    return [];
  }

  private pickRecord(value: unknown): Record<string, unknown> {
    if (!value || typeof value !== "object") return {};
    const record = value as Record<string, unknown>;
    for (const key of ["data", "result", "source", "status"]) {
      const nested = record[key];
      if (nested && typeof nested === "object" && !Array.isArray(nested)) {
        return nested as Record<string, unknown>;
      }
    }
    return record;
  }

  private readString(record: Record<string, unknown>, keys: string[]): string | undefined {
    for (const key of keys) {
      const value = record[key];
      if (typeof value === "string" && value.trim()) return value.trim();
    }
    return undefined;
  }

  private readNumber(record: Record<string, unknown>, keys: string[]): number | undefined {
    for (const key of keys) {
      const value = record[key];
      if (typeof value === "number" && Number.isFinite(value)) return value;
      if (typeof value === "string") {
        const parsed = Number(value);
        if (Number.isFinite(parsed)) return parsed;
      }
    }
    return undefined;
  }

  private readBoolean(record: Record<string, unknown>, keys: string[]): boolean | undefined {
    for (const key of keys) {
      const value = record[key];
      if (typeof value === "boolean") return value;
      if (typeof value === "number") return value !== 0;
      if (typeof value === "string") {
        const lower = value.toLowerCase();
        if (["true", "1", "yes"].includes(lower)) return true;
        if (["false", "0", "no"].includes(lower)) return false;
      }
    }
    return undefined;
  }

  private normalizeState(value: string): IncuratorSourceState {
    const lower = value.toLowerCase();
    if (lower.includes("error") || lower.includes("fail")) return "error";
    if (lower.includes("l1_ready")) return "l1_ready";
    if (lower.includes("l2_ready")) return "l2_ready";
    if (lower.includes("l3_ready")) return "l3_ready";
    if (lower.includes("l4_ready")) return "l4_ready";
    if (lower.includes("curated")) return "l4_ready";
    if (lower.includes("index") || lower.includes("ready") || lower.includes("done")) return "l3_ready";
    if (lower.includes("queue") || lower.includes("pending")) return "queued";
    if (lower.includes("run") || lower.includes("ingest") || lower.includes("process")) return "running";
    if (lower.includes("stale")) return "stale";
    if (lower.includes("moved") && lower.includes("hash")) return "moved_and_hash_drift";
    if (lower.includes("hash_drift") || (lower.includes("hash") && lower.includes("drift"))) return "hash_drift";
    if (lower.includes("moved")) return "moved";
    if (lower.includes("missing")) return "missing";
    if (lower.includes("untracked") || lower.includes("not_found")) return "untracked";
    return "unknown";
  }
}
