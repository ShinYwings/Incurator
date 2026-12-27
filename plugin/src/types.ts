
export interface ZoteroImportProfile {
  name: string;
  templatePath: string;
  outputFolder: string;
  outputSubfolder: string;
  outputFilename: string;
  assetFolder: string;
  assetSubfolder: string;
  bibliographyStyle: string;
  /** Epoch ms of the last time this profile was used for an import or created.
   *  Drives most-recently-used-first ordering in the wizard (v0.21.0). */
  lastUsedAt?: number;
  /** @deprecated use assetFolder + assetSubfolder */
  imageFolder?: string;
}

export interface FileScrollPosition {
  scroll: number;
  line: number;
  ch: number;
  updatedAt?: number;
}

export interface LastMarkdownScrollPosition extends FileScrollPosition {
  path: string;
}

// ─── LLM Provider ───────────────────────────────────────────────
export type LLMProvider = "antigravity" | "claude" | "openai" | "ollama" | "deepseek";
export type CodexReasoningEffort = "" | "low" | "medium" | "high" | "xhigh" | "max" | "ultra";
export type ClaudeEffort = "" | "low" | "medium" | "high" | "xhigh" | "max";

export interface ProviderUsage {
  requests: number;
  inputTokens: number;
  cachedInputTokens: number;
  outputTokens: number;
  reasoningOutputTokens: number;
  lastUsedAt?: number;
}

export interface ModelOption {
  id: string;
  label: string;
  supportsVision: boolean;

  contextWindow?: number;
  // Reasoning/effort levels the underlying CLI accepts for this model.
  // Empty/undefined means the model has no selectable effort dimension.
  efforts?: string[];
  defaultEffort?: string;
}

export type ModelCatalogue = Partial<Record<LLMProvider, ModelOption[]>>;

// ─── Session Data (sync-safe, stored in .curator/sessions.json) ───────
export interface SessionData {
  chatSessions: ChatSession[];
  activeChatSessionId?: string;
  deletedSessionIds?: string[];
}

export const DEFAULT_SESSION_DATA: SessionData = {
  chatSessions: [],
  activeChatSessionId: undefined,
  deletedSessionIds: [],
};

// ─── Plugin Settings ────────────────────────────────────────────
export interface MCPServerConfig {
  name: string;
  command: string;
  args: string[];
  env?: Record<string, string>;
  enabled: boolean;
}

/** Name the plugin's own DeepSeek key is stored under.
 *
 *  Distinct from the backend's `deepseek-api-key`: the two are configured
 *  separately and may be different accounts or tiers. They share the encrypted
 *  store, not the value. */
export const OBSIDIAN_DEEPSEEK_SECRET = "obsidian-deepseek-api-key";

export type KnowledgeMode = "search" | "research" | "discovery";

// Missing and unrecognized profiles must stay on the lightweight path.
export function knowledgeModeFor(settings: Pick<PluginSettings, "sidechatKnowledgeMode">): KnowledgeMode {
  const mode = settings.sidechatKnowledgeMode;
  return mode === "research" || mode === "discovery" ? mode : "search";
}

export interface PluginSettings {
  provider: LLMProvider;
  model: string;
  sidechatKnowledgeEnabled: boolean;
  sidechatKnowledgeMode?: KnowledgeMode;
  codexReasoningEffort: CodexReasoningEffort;
  claudeEffort: ClaudeEffort;
  agentEffort: string;
  antigravityPrintTimeoutSec: number;
  providerUsage: Record<LLMProvider, ProviderUsage>;
  diffMode: "inline" | "side-by-side";
  streamingEnabled: boolean;
  quickQueryEnabled: boolean;
  mcpServers: MCPServerConfig[];
  maxContextLength: number;
  deepseekApiKey: string;
  ollamaHost: string;
  pdfCaptureMode: "text" | "image" | "both";
  pdfWindowRadius: number;
  pdfOutlineEnabled: boolean;
  pdfRagEnabled: boolean;
  pdfRagTopK: number;
  pdfVisionFallback: boolean;
  pdfFullDocumentIndex: boolean;
  incuratorEnabled: boolean;
  incuratorBackendCommand: string;
  incuratorBackendArgs: string[];
  incuratorRepoPath: string;
  incuratorDefaultDestination: string;
  incuratorDefaultImportMode: "copy" | "reference";
  /** Vault-relative base folder for images extracted from non-Zotero add-source
   *  PDFs; each PDF gets a filename subfolder, while "" lets the backend default
   *  to 05_Assets/<slug>/ (PLUGIN_SCHEMA §1.1). */
  incuratorPdfAssetFolder: string;
  incuratorStatusPolling: boolean;
  // Cross-device knowledge auto-sync over Syncthing (one-writer-per-file).
  // Optional + read with `!== false` so older saved settings default to enabled.
  autoSyncEnabled?: boolean;     // master switch for all auto-sync behavior
  autoSyncOnLoad?: boolean;      // run autosync once when Obsidian opens
  autoSyncWatch?: boolean;       // watch .curator/sync for peer files (desktop only)
  autoSyncNotify?: boolean;      // toast only when peers actually delivered changes
  zoteroBasePath: string;
  /** In-memory mirror of `.curator/zotero_profiles.json` (v0.30.0). Persisted
   *  as [] in data.json — the synced vault file is the durable store, so
   *  profiles follow the vault across devices (PLUGIN_SCHEMA). */
  zoteroProfiles: ZoteroImportProfile[];
  /** In-memory mirror of the recent-item LRU in `.curator/zotero_profiles.json`. */
  recentZoteroItems: string[];
  lastMarkdownScrollPosition?: LastMarkdownScrollPosition;
  fileScrollPositions?: Record<string, FileScrollPosition>;
}

export const DEFAULT_SETTINGS: PluginSettings = {
  zoteroBasePath: "",
  zoteroProfiles: [],
  recentZoteroItems: [],
  provider: "antigravity",
  model: "",
  sidechatKnowledgeEnabled: true,
  sidechatKnowledgeMode: "search",
  codexReasoningEffort: "low",
  claudeEffort: "medium",
  agentEffort: "",
  antigravityPrintTimeoutSec: 300,
  providerUsage: {
    antigravity: {
      requests: 0,
      inputTokens: 0,
      cachedInputTokens: 0,
      outputTokens: 0,
      reasoningOutputTokens: 0,
    },
    claude: {
      requests: 0,
      inputTokens: 0,
      cachedInputTokens: 0,
      outputTokens: 0,
      reasoningOutputTokens: 0,
    },
    openai: {
      requests: 0,
      inputTokens: 0,
      cachedInputTokens: 0,
      outputTokens: 0,
      reasoningOutputTokens: 0,
    },
    ollama: {
      requests: 0,
      inputTokens: 0,
      cachedInputTokens: 0,
      outputTokens: 0,
      reasoningOutputTokens: 0,
    },
    deepseek: {
      requests: 0,
      inputTokens: 0,
      cachedInputTokens: 0,
      outputTokens: 0,
      reasoningOutputTokens: 0,
    },
  },
  deepseekApiKey: "",
  ollamaHost: "http://localhost:11434",
  diffMode: "inline",
  streamingEnabled: true,
  quickQueryEnabled: true,
  mcpServers: [],
  maxContextLength: 128000,
  pdfCaptureMode: "text",
  pdfWindowRadius: 1,
  pdfOutlineEnabled: true,
  pdfRagEnabled: true,
  pdfRagTopK: 5,
  pdfVisionFallback: true,
  pdfFullDocumentIndex: true,
  incuratorEnabled: true,
  incuratorBackendCommand: "wiki",
  incuratorBackendArgs: [],
  incuratorRepoPath: "",
  incuratorDefaultDestination: "04_Resources",
  incuratorDefaultImportMode: "reference",
  incuratorPdfAssetFolder: "",
  incuratorStatusPolling: true,
  autoSyncEnabled: true,
  autoSyncOnLoad: true,
  autoSyncWatch: true,
  autoSyncNotify: true,
  fileScrollPositions: {},
};

export function getModelOption(
  catalogue: ModelCatalogue,
  provider: LLMProvider,
  model: string
): ModelOption | undefined {
  return catalogue[provider]?.find((option) => option.id === model);
}

export function getDefaultModel(
  catalogue: ModelCatalogue,
  provider: LLMProvider
): string {
  const options = catalogue[provider] || [];
  return options[0]?.id || "";
}

export function normalizeModelEffort(
  option: ModelOption | undefined,
  stored: string,
  resetToDefault = false
): string {
  const efforts = option?.efforts ?? [];
  if (efforts.length === 0) return "";
  const declaredDefault = option?.defaultEffort;
  const fallback = declaredDefault && efforts.includes(declaredDefault)
    ? declaredDefault
    : efforts[0];
  if (resetToDefault) return fallback;
  return efforts.includes(stored) ? stored : fallback;
}

export function normalizePluginModelEffort(
  settings: PluginSettings,
  catalogue: ModelCatalogue,
  resetToDefault = false
): boolean {
  const option = getModelOption(catalogue, settings.provider, settings.model);
  const current = settings.provider === "openai"
    ? settings.codexReasoningEffort
    : settings.provider === "claude"
      ? settings.claudeEffort
      : settings.agentEffort;
  const normalized = normalizeModelEffort(option, current, resetToDefault);
  if (normalized === current) return false;
  if (settings.provider === "openai") {
    settings.codexReasoningEffort = normalized as CodexReasoningEffort;
  } else if (settings.provider === "claude") {
    settings.claudeEffort = normalized as ClaudeEffort;
  } else {
    settings.agentEffort = normalized;
  }
  return true;
}

export function modelSupportsVision(
  catalogue: ModelCatalogue,
  provider: LLMProvider,
  model: string
): boolean {
  const option = getModelOption(catalogue, provider, model);
  if (option) return option.supportsVision === true;
  // Unknown Ollama models default to no vision to avoid sending images to text-only models
  if (provider === "ollama") {
    const lower = model.toLowerCase();
    if (lower.includes("vision") || lower.includes("llava") || lower.includes("minicpm-v") || lower.includes("pixtral") || lower.includes("-vl")) {
      return true;
    }
    return false;
  }
  return true;
}

// ─── Chat Messages ──────────────────────────────────────────────
export interface ContextRef {
  type: "file" | "selection" | "line-range" | "pdf-page" | "text" | "image";
  label: string;
  content: string;
  /** Keep this context chip after sending and refresh it from the source tab/file. */
  isPinned?: boolean;
  /** When false, keep the chip visible but exclude it from model prompts. */
  includeInPrompt?: boolean;
  /** Original view type for pinned open-tab context. */
  sourceViewType?: string;
  /** Exact session-local identity for an automatically discovered open tab. */
  openTabKey?: string;
  /** False when a discovered tab has identity only and cannot yet be sent. */
  autoContextReady?: boolean;
  /** Base64-encoded image for PDF page captures */
  imageBase64?: string;
  fileHash?: string;
  backendStatus?: IncuratorSourceStatus;
  windowPages?: PdfWindowPage[];
  outline?: PdfOutlineItem[];
  pageLabels?: string[];
  ragHits?: PdfRagHit[];
  textQuality?: PdfTextQuality;
  isScannedLike?: boolean;
  filePath?: string;
  lineStart?: number;
  lineEnd?: number;
  pageNum?: number;
  zoteroAttachmentKey?: string;
  /**
   * When set, this crop image still needs VLM transcription. The base64 data
   * is consumed by materializeContextRefs at send-time, which calls
   * transcribePdfCrop and then clears this field.  This defers the expensive
   * VLM call from capture-time to query-send-time.
   */
  pendingCropBase64?: string;
}

/** Opaque complete SQLite rows, including the encoded observation arrays. */
export type PromptEvidence = Record<string, {trace_id: string; [field: string]: unknown}>;

export interface ChatDiagnosticContext {
  contractVersion: 1;
  vaultId: string;
  sessionId: string;
  turnId: string;
  assistantMessageId: string;
  launchId: string;
}

export interface ChatMessage {
  turnId?: string;
  promptTraceIds?: string[];
  id: string;
  role: "user" | "assistant" | "system" | "tool";
  content: string;
  name?: string;
  tool_calls?: Array<{
    id: string;
    type: "function";
    function: { name: string; arguments: string };
  }>;
  tool_call_id?: string;
  timestamp: number;
  contextRefs?: ContextRef[];
  /** For streaming: is the message still being received? */
  isStreaming?: boolean;
  appliedEdits?: boolean;
  /** True once this message's edit diff was auto-opened, so it never re-opens. */
  diffAutoOpened?: boolean;
  /**
   * Set when the model hit its output-token cap and the answer is still cut off
   * AFTER auto-continue exhausted its retries (v0.24.0). Surfaces a manual
   * "Continue" affordance. Persisted; never re-triggers auto-continue on reload.
   */
  truncated?: boolean;
  /** Number of auto-continuation rounds already spent on this message (cap 3). */
  continuationsDone?: number;
  revertData?: { filepath: string; originalContent: string | null }[];
}

export interface ChatSession {
  revisionId?: string;
  promptEvidence?: PromptEvidence;
  id: string;
  title: string;
  createdAt: number;
  updatedAt: number;
  messages: ChatMessage[];
}

// ─── PDF Context ────────────────────────────────────────────────
export type PdfTextSource = "pdfjs" | "obsidian-text-layer" | "dom" | "none";

export interface PdfTextQuality {
  score: number;
  charCount: number;
  wordCount: number;
  lineCount: number;
  brokenCharRatio: number;
  whitespaceRatio: number;
  isScannedLike: boolean;
  source: PdfTextSource;
  reason?: string;
}

export interface PdfWindowPage {
  pageNum: number;
  text: string;
  textQuality?: PdfTextQuality;
}

export interface PdfOutlineItem {
  title: string;
  pageNum?: number;
  level: number;
}

export interface PdfRagHit {
  pageNum: number;
  score: number;
  snippet: string;
  sectionTitle?: string;
}

export interface PdfPageContext {
  pageNum: number;
  pageCount?: number;
  /** PDF PageLabels array, 0-based physical page index -> printed label. */
  pageLabels?: string[];
  text: string;
  imageBase64?: string;
  selectedImageBase64?: string;
  windowPages?: PdfWindowPage[];
  outline?: PdfOutlineItem[];
  /**
   * Whether `outline` reflects a completed outline lookup. An empty `outline`
   * is ambiguous on its own — the document may genuinely have no ToC, or the
   * async parse may not have finished — so consumers that must fail closed
   * (v0.41.0 local PDF tools) use this discriminator.
   */
  outlineResolved?: boolean;
  textQuality?: PdfTextQuality;
  ragHits?: PdfRagHit[];
  isScannedLike?: boolean;
  documentId?: string;
  documentName?: string;
  filePath?: string;
  fileHash?: string;
  zoteroAttachmentKey?: string;
}

export type IncuratorSourceState =
  | "unknown"
  | "untracked"
  | "l1_ready"
  | "l2_ready"
  | "l3_ready"
  | "l4_ready"
  | "queued"
  | "running"
  | "stale"
  | "missing"
  | "moved"
  | "hash_drift"
  | "moved_and_hash_drift"
  | "error";

export interface IncuratorSourceStatus {
  state: IncuratorSourceState;
  l1Complete?: boolean;
  l2Complete?: boolean;
  l3Complete?: boolean;
  l4Complete?: boolean;
  sourceId?: number;
  sourcePath?: string;
  destinationRelpath?: string;
  contextId?: string;
  pageCount?: number;
  currentPath?: string;
  candidatePath?: string;
  requiresRebind?: boolean;
  message?: string;
  updatedAt?: number;
  /** Which pipeline layer is currently running, e.g. "l1", "l2", "l3", "l4" */
  runningLayer?: string;
}

// ─── Active Context ─────────────────────────────────────────────
export interface ActiveContext {
  /** Currently active file path (vault-relative) */
  filePath?: string;
  /** Absolute filesystem path to the active file */
  absolutePath?: string;
  /** Full file content */
  fileContent?: string;
  /** Type of active view */
  viewType: "markdown" | "pdf" | "canvas" | "other";
  /** Human-readable active view label, useful when there is no vault file. */
  displayName?: string;
  /** Selected text in editor */
  selectedText?: string;
  /** Selection line range */
  selectionStart?: number;
  selectionEnd?: number;
  /** PDF-specific context */
  pdfPage?: PdfPageContext;
  /** Currently open workspace tabs/leaves */
  openTabs?: OpenTabContext[];
}

export interface ExternalPdfState {
  docId: string;
  name: string;
  path?: string;
  zoom: number;
  darkMode: boolean;
  tocOpen: boolean;
  currentPage: number;
  zoteroAttachmentKey?: string;
  targetAnnotationKey?: string;
}

export interface OpenTabContext {
  label: string;
  viewType: string;
  /** Portable source identity used for exact open-tab deduplication. */
  sourceIdentity: string;
  filePath?: string;
  /** Current page identity, including when the PDF body is not materialized. */
  pageNum?: number;
  isActive: boolean;
  /** Whether this leaf is currently rendered rather than hidden in a tab group. */
  isVisible: boolean;
  content?: string;
  selectedText?: string;
  pdfPage?: PdfPageContext;
}

// ─── Curator Query (v0.2.1) ─────────────────────────────────────
export interface CuratorQueryTrace {
  matched_concepts: string[];
  source_ids: number[];
  source_paths: string[];
  section_ids?: string[];
  synthesis_node_ids?: string[];
  community_report_ids?: string[];
  memory_path_ids?: string[];
  insight_candidate_ids?: string[];
  prompt_trace_ids?: string[];
  source_span_ids?: string[];
  trace_id?: string;
  route?: string;
  pack_id?: string | null;
  snapshot?: Record<string, unknown> | null;
  budget?: Record<string, unknown> | null;
  latency_ms: number;
  l3_complete: boolean;
}

export interface CuratorQueryResult {
  ok: boolean;
  answer?: string;
  cache_hit?: boolean;
  fallback?: string;
  fallback_hits?: Array<{ path?: string; title?: string; score?: number; snippet?: string }>;
  question: string;
  input_language?: string;
  english_query?: string;
  final_output_language?: string;
  trace?: CuratorQueryTrace;
  error?: string;
  // v0.3.1 curation-native trace fields (additive; omitted by legacy responses).
  route?: "local" | "global" | "explore" | "source-section";
  trace_id?: string;
  pack_id?: string | null;
  snapshot?: Record<string, unknown> | null;
  budget?: Record<string, unknown> | null;
  prompt_trace_ids?: string[];
  source_span_ids?: string[];
  community_report_ids?: string[];
  synthesis_node_ids?: string[];
  memory_path_ids?: string[];
  insight_candidate_ids?: string[];
  warnings?: string[];
  context_pack?: CuratorContextPack;
}

export interface CuratorContextItem {
  kind: string;
  record_id: string;
  layer?: string;
  title?: string;
  summary?: string;
  detail?: string;
  claim?: string;
  truth_state?: string;
  freshness_state?: string;
  support_state?: string;
  formula_state?: string;
  source_span_ids?: string[];
  locator?: Record<string, unknown> | null;
  token_cost?: number;
  expansion_handle?: string;
  verification_handle?: string;
}

export interface CuratorContextEvidence {
  id: string;
  kind: string;
  title?: string;
  text?: string;
  score?: number;
  source_span_ids?: string[];
  community_report_id?: string | null;
  synthesis_node_id?: string | null;
  memory_path_id?: string | null;
  locator?: Record<string, unknown> | null;
}

export interface CuratorContextPack {
  ok: boolean;
  /** The curation lens this pack was built under (v0.75.0). An EMPTY
   *  `applied_filters` means the lens ran and narrowed nothing, which is a
   *  different fact from no lens at all. Only filters that genuinely narrow
   *  retrieval appear there; everything else the workspace declared is under
   *  `declared`. */
  policy?: {
    workspace_id?: string;
    project?: string;
    /** Empty means the lens ran and narrowed nothing — a different fact from no
     *  lens. Only filters that genuinely narrow retrieval appear here. */
    applied_filters?: { filter: string; value: unknown }[];
    excluded?: string[];
    /** What the workspace asked for in fields the answering path does not act on
     *  yet. Deliberately outside `applied_filters` so it cannot be read as
     *  something that took effect. */
    declared?: Record<string, unknown>;
  };
  /** The vault persona. The model writing the answer is handed this pack and
   *  nothing else, so a persona that stops at the backend shapes nothing. */
  persona?: {
    area?: string;
    text?: string;
    knowledge_artifacts?: string[];
    verification_philosophy?: string;
    output_intent?: string;
    disambiguation_keywords?: string[];
  };
  operation?: "context_fetch" | "context_expand" | "context_verify" | string;
  contract_version?: string;
  pack_id?: string;
  root_pack_id?: string;
  expansion_refused?: Array<Record<string, unknown>>;
  trace_id?: string;
  retrieval_execution_id?: string;
  route?: "local" | "global" | "explore" | "source-section" | string;
  route_reason?: string;
  workspace_id?: string;
  snapshot?: Record<string, unknown>;
  budget?: Record<string, unknown>;
  coverage?: Record<string, unknown>;
  actions?: Array<Record<string, unknown>>;
  items?: CuratorContextItem[];
  item?: CuratorContextItem;
  dependencies?: string[];
  contradictions?: string[];
  evidence?: CuratorContextEvidence[];
  source_span_ids?: string[];
  community_report_ids?: string[];
  synthesis_node_ids?: string[];
  memory_path_ids?: string[];
  warnings?: string[];
  next?: Array<Record<string, unknown>>;
  error?: string;
  error_type?: string;
  expected_snapshot_id?: string;
  current_snapshot_id?: string;
  resolution?: string;
}

// Plan F P7: locked ContextService feedback types (SYSTEM_BEHAVIOR §31.6).
export type CuratorFeedbackType =
  | "relevant"
  | "irrelevant"
  | "incorrect"
  | "stale"
  | "insufficient"
  | "duplicate"
  | "new_insight"
  | "correction"
  | "promotion_request";

// Plan F P7: append-only feedback event result. Feedback never mutates source
// truth, generated records, or ranking; the backend returns this acknowledgement.
export interface CuratorContextFeedbackResult {
  ok: boolean;
  operation?: "context_feedback" | string;
  pack_id?: string;
  trace_id?: string;
  snapshot?: Record<string, unknown>;
  target?: Record<string, unknown>;
  feedback_id?: string;
  feedback_type?: CuratorFeedbackType | string;
  review_status?: string;
  ranking_or_truth_mutated?: boolean;
  resulting_lineage?: Record<string, unknown>;
  error?: string;
  error_type?: string;
}

// v0.3.1: sessionless promotion of a Q&A answer into 02_Wiki (no Exhibition file).
export interface PromoteAnswerResult {
  ok: boolean;
  promoted_to?: string;
  error?: string;
}

// ---------------------------------------------------------------------------
// v0.3.1 curation-native trace/insight payloads (PLUGIN_SCHEMA §10–11)
// ---------------------------------------------------------------------------

export interface IncuratorPromptTrace {
  ok: boolean;
  traceId?: string;
  promptId?: string;
  promptVersion?: string;
  family?: string;
  validatorStatus?: "ok" | "repaired" | "failed" | "pending";
  validatorErrors?: string[];
  modelProvider?: string;
  modelName?: string;
  error?: string;
}

export interface IncuratorEvidenceTrace {
  route: string;
  traceId: string;
  promptTraceIds: string[];
  sourceSpanIds: string[];
  communityReportIds: string[];
  memoryPathIds: string[];
  insightCandidateIds: string[];
}

export interface IncuratorCuratePlan {
  ok: boolean;
  planId?: string;
  workspaceId?: string;
  curateSpecHash?: string;
  route?: string;
  promptProfile?: string;
  selectedSources?: string[];
  excludedSources?: Array<{ path: string; reason: string }>;
  allowedModes?: string[];
  knownGaps?: string[];
  validationErrors?: string[];
  error?: string;
}

export interface IncuratorInsightCandidate {
  id: string;
  classification:
    | "correction"
    | "contradiction"
    | "derived_insight"
    | "style_only"
    | "promotion_request"
    | "ambiguous";
  statement: string;
  status: "pending" | "accepted" | "rejected" | "promoted" | "needs_review";
  affectedNodeIds: string[];
  confidence: number;
}

export interface IncuratorInsightListResult {
  ok: boolean;
  candidates: IncuratorInsightCandidate[];
  error?: string;
}

export interface IncuratorInsightPromoteResult {
  ok: boolean;
  insightId?: string;
  promotedTo?: string;
  error?: string;
}

export interface IncuratorSynthesisSummary {
  id: string;
  title: string;
  confidence: number;
  sourceSpanIds: string[];
  communityReportIds: string[];
  promptRunId?: string;
  updatedAt?: string;
}

export interface IncuratorSynthesisListResult {
  ok: boolean;
  synthesis: IncuratorSynthesisSummary[];
  error?: string;
}

export interface IncuratorSynthesisAuditResult {
  ok: boolean;
  audit?: {
    ok: boolean;
    kind: "synthesis" | "report" | "answer";
    id: string;
    synthesis?: Record<string, unknown>;
    community_reports?: unknown[];
    entities?: unknown[];
    relations?: unknown[];
    knowledge_units?: unknown[];
    source_spans?: unknown[];
    prompt_runs?: unknown[];
    query_trace?: unknown;
    dependency_warnings?: string[];
    warnings?: string[];
  };
  synthesisId?: string;
  error?: string;
}

export interface GitStatusResult {
  ok: boolean;
  repo?: {
    is_repo?: boolean;
    root?: string;
    branch?: string;
    upstream?: string;
    ahead?: number;
    behind?: number;
    remote_url?: string;
  };
  working_tree?: {
    clean?: boolean;
    staged?: number;
    unstaged?: number;
    untracked?: number;
    conflicted?: number;
  };
  warnings?: string[];
  error?: string;
  message?: string;
}

export interface GitHistoryCommit {
  hash: string;
  author?: string;
  date?: string;
  subject: string;
  patch?: string;
}

export interface GitHistoryResult {
  ok: boolean;
  file_path?: string;
  query_excerpt?: string;
  exact_match?: boolean;
  commits?: GitHistoryCommit[];
  error?: string;
  message?: string;
}

export interface GitPushResult {
  ok: boolean;
  branch?: string;
  upstream?: string;
  stdout?: string;
  stderr?: string;
  error?: string;
  message?: string;
}

// ─── MCP Protocol Types ─────────────────────────────────────────
export interface MCPTool {
  name: string;
  description: string;
  inputSchema: Record<string, unknown>;
}

export interface MCPToolResult {
  content: Array<{ type: string; text?: string }>;
  isError?: boolean;
}

// ─── LLM Request/Response ───────────────────────────────────────
export interface LLMMessage {
  role: "user" | "assistant" | "system" | "tool";
  content: string | LLMContentPart[];
  /** DeepSeek tool replay only. Never part of the saved chat session. */
  reasoning_content?: string;
  name?: string;
  tool_calls?: Array<{
    id: string;
    type: "function";
    function: { name: string; arguments: string };
  }>;
  tool_call_id?: string;
}

export type LLMContentPart =
  | { type: "text"; text: string }
  | { type: "image"; mimeType: string; data: string };

export type StreamEventType = "text" | "thinking" | "status" | "tool" | "done";

/**
 * Normalized stream terminal reason, mapped from each provider's own field
 * (Gemini `finishReason`, OpenAI/Ollama `finish_reason`, Claude `stop_reason`).
 * `length` means the model hit its output-token cap and the answer is cut off —
 * the chat layer treats this as `truncated` and may auto-continue.
 */
export type StreamFinishReason =
  | "stop"
  | "length"
  | "tool_calls"
  | "content_filter"
  | "error";

export interface StreamChunk {
  text: string;
  done: boolean;
  /** Normalized terminal reason; only meaningful on a `done` (or terminal) chunk. */
  finishReason?: StreamFinishReason;
  /** True when the provider stopped due to its output-token cap (`length`). */
  truncated?: boolean;
  reasoning_content?: string;
  eventType?: StreamEventType;
  status?: string;
  toolName?: string;
  tool_calls?: Array<{
    index: number;
    id?: string;
    type?: "function";
    function?: { name?: string; arguments?: string };
  }>;
}
