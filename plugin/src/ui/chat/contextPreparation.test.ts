import { describe, expect, it, vi } from "vitest";

const notice = vi.hoisted(() => vi.fn());
vi.mock("obsidian", () => ({
  ItemView: class {}, WorkspaceLeaf: class {}, MarkdownView: class {},
  Modal: class {}, SuggestModal: class {}, FuzzySuggestModal: class {},
  TFile: class {}, FileSystemAdapter: class {}, Plugin: class {},
  PluginSettingTab: class {}, Component: class {}, MarkdownRenderChild: class {},
  Notice: class { constructor(message: string) { notice(message); } }, Menu: class {}, Setting: class {},
  setIcon: vi.fn(), moment: (value: string) => ({ format: () => value }),
}));
vi.mock("../externalPdfView", () => ({
  ExternalPdfView: class {}, EXTERNAL_PDF_VIEW_TYPE: "external-pdf", EXTERNAL_PDF_CONTEXT_EVENT: "pdf-context",
}));
vi.mock("../diffViewer", () => ({ DiffViewer: class {} }));
vi.mock("../externalPdfRegistry", () => ({ registerExternalPdf: vi.fn() }));
vi.mock("../../context/pdfReferenceContext", () => ({ resolveSelectionReferencesBlockAsync: vi.fn(async () => "explicit reference") }));

import { ChatSidebarView } from "./ChatSidebarView";
import { renderCuratorQueryTrace } from "../incuratorQueryTrace";
import { IncuratorClient } from "../../agent/incuratorClient";
import { LLMClient } from "../../agent/llmClient";
import { inputBudget } from "../../context/fullContext";
import { DEFAULT_SETTINGS } from "../../types";
import { mergeSessionData } from "../../utils/sessionData";
import { composePdfContextText } from "../../context/pdfCapture";

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => { resolve = done; });
  return { promise, resolve };
}

function harness(tabs: any[] = []) {
  const fetchContext = vi.fn(async () => ({ ok: false }));
  const getPdfContext = vi.fn(async () => ({ pages: [], outline: [] }));
  const view: any = Object.create(ChatSidebarView.prototype);
  Object.assign(view, {
    plugin: { settings: { ...DEFAULT_SETTINGS }, },
    app: { workspace: { getActiveFile: () => ({ path: "01_Workspaces/Lab/note.md" }) } },
    incuratorStatusByPath: new Map(),
    getIncuratorClient: () => ({ available: true, fetchContext, getPdfContext }),
    getPromptIncludedTabs: () => tabs,
    contextWorkspacePath: () => "/vault/01_Workspaces/Lab",
    workspaceNotesFor: vi.fn(async () => "workspace notes"),
    setPrepareStatus: vi.fn(), logContextTiming: vi.fn(),
    toAbsolutePath: (path: string) => path,
    refStatusKey: () => "pdf", getOpenTabKey: () => "pdf",
    ensureIncuratorStatusForRef: vi.fn(async () => undefined),
  });
  return { view, fetchContext, getPdfContext };
}

describe("Sources & Trace actions through the real client", () => {
  function panel() {
    notice.mockClear();
    const {view} = harness();
    const root = {ok: true, pack_id: "PACK-1", trace_id: "QTR-1", snapshot: {snapshot_id: "SNAP-1"}};
    const item = {kind: "source_span", record_id: "A", expansion_handle: "EXP-A", verification_handle: "VER-A"};
    const next = {item_id: "B", handle: "EXP-B", snapshot_id: "SNAP-1"};
    const pack = {...root, items: [{...item, claim: "old"}], next: [next]};
    const backend = vi.fn<(args: string[]) => Promise<any>>();
    const client = new IncuratorClient(view.plugin.settings, "0.85.1", backend, {getCache: () => null});
    view.getIncuratorClient = () => client;
    view.lastQueryTrace = {question: "Q?", context_pack: pack, source_span_ids: ["A"]};
    view.lastLookup = {result: view.lastQueryTrace, workspacePath: "/captured", query: "selection Q?"};
    view.renderMessages = vi.fn();
    const event = (handle: string) => ({
      stopPropagation: vi.fn(), detail: {pack_id: root.pack_id, snapshot_id: "SNAP-1", handle},
    });
    const action = (name: "verify" | "expand") => view.handleContextTraceAction(
      "context:" + name, event(name === "verify" ? "VER-A" : "EXP-B"));
    const expanded = {...root, operation: "context_expand", root_pack_id: root.pack_id, pack_id: "PACK-child",
      items: [{kind: "source_span", record_id: "B", expansion_handle: "EXP-B"}],
      budget: {used_tokens: 80, limit_tokens: 100}, expansion_refused: []};
    return {view, root, item, pack, next, backend, action, expanded, event};
  }

  it("renders Expand for the omitted record and Verify for the displayed record only", () => {
    const {view} = panel();
    const events: CustomEvent[] = [];
    const clicks: (() => void)[] = [];
    // Exercise the actual DOM callbacks. Only Obsidian's element factory is replaced.
    const el = (): any => ({
      style: {}, createDiv: el, createSpan: el, setText() {}, setAttribute() {}, querySelector() {},
      addEventListener() {}, dispatchEvent: (event: CustomEvent) => events.push(event),
      createEl: (tag: string, opts: any) => ({...el(), addEventListener: (_: string, fn: () => void) => {
        if (tag === "button" && /Expand|Verify/.test(opts.text)) clicks.push(fn);
      }}),
    });
    renderCuratorQueryTrace(el(), view.lastQueryTrace, view.app, {interactive: false});
    expect(clicks).toHaveLength(0);
    renderCuratorQueryTrace(el(), view.lastQueryTrace, view.app);
    clicks.forEach(click => click());
    expect(events.map(e => e.detail.handle).sort()).toEqual(["EXP-B", "VER-A"]);
  });

  it("replaces a verified record and checks its heading without mutating the wire locator", async () => {
    const {backend, root, item, pack, action} = panel();
    const locator = {source_kind: "vault_markdown", relpath: "Geometry.md", heading: "Missing", locator_status: "exact"};
    backend.mockResolvedValue({...root, operation: "context_verify", item: {...item, summary: "verified", locator}});
    await action("verify");
    expect(pack.items[0]).toMatchObject({summary: "verified", locator: {heading: null, locator_status: "fallback_file"}});
    expect(pack.items[0]).not.toHaveProperty("claim");
    expect(locator.heading).toBe("Missing");
    expect(notice).toHaveBeenCalledWith(expect.stringMatching(/checks unavailable/));
  });

  it("shows conflicting records, the check scope and missing support", async () => {
    const {backend, root, item, action} = panel();
    backend.mockResolvedValue({...root, operation: "context_verify", item: {...item, truth_state: "orphaned_support"},
      warnings: ["checked recorded links only; semantic consistency not evaluated"],
      dependencies: ["KNU-1"], contradictions: ["KNU-2"]});
    await action("verify");
    expect(notice).toHaveBeenCalledWith(expect.stringMatching(/1 dependencies.*1 conflicts.*incomplete.*consistency/i));
  });

  it("retains refused handles, then admits the matching expansion child without changing answer citations", async () => {
    const {backend, action, expanded, pack, next, view} = panel();
    backend.mockResolvedValueOnce({...expanded, items: [], expansion_refused: [{...next, reason: "budget_exhausted"}]});
    await action("expand");
    expect.soft(pack.next).toEqual([next]);
    expect.soft(notice).toHaveBeenCalledWith(expect.stringMatching(/budget/i));
    backend.mockResolvedValueOnce(expanded);
    await action("expand");
    expect(pack.items.map(i => i.record_id)).toEqual(["A", "B"]);
    expect(pack.next).toHaveLength(0);
    expect(pack).toMatchObject({pack_id: "PACK-1", budget: {used_tokens: 80}});
    expect(view.lastQueryTrace.source_span_ids).toEqual(["A"]);
    expect(backend.mock.calls[1][0]).toContain("/captured");
  });

  it.each(["verify", "expand"] as const)("rejects unrelated or empty %s replies", async name => {
    const {backend, action, expanded, pack, item, root, next} = panel();
    const reply = name === "expand" ? expanded : {...root, operation: "context_verify", item};
    const wrong = name === "expand"
      ? [{root_pack_id: "other"}, {pack_id: root.pack_id}, {items: []}, {items: [item]},
        {items: [{...expanded.items[0], record_id: "C"}]}]
      : [{pack_id: "other"}, {item: null}, {item: {...item, verification_handle: "wrong"}},
        {item: {...item, kind: "entity"}}, {item: {...item, record_id: "C"}}];
    for (const mismatch of [...wrong, {trace_id: "other"}, {snapshot: {snapshot_id: "old"}}]) {
      backend.mockResolvedValueOnce({...reply, ...mismatch});
      await action(name);
    }
    expect(pack.items).toEqual([{...item, claim: "old"}]);
    expect(pack.next).toEqual([next]);
    expect(notice).not.toHaveBeenCalledWith(expect.stringMatching(/evidence (expanded|verified)/));
  });

  it("rejects stale handles before calling the backend and binds feedback to the actual row", async () => {
    const {backend, view, event, root, pack} = panel();
    const old = event("VER-A");
    old.detail.snapshot_id = "old";
    await view.handleContextTraceAction("context:verify", old);
    await view.handleContextTraceAction("context:expand", event("EXP-A"));
    expect(backend).not.toHaveBeenCalled();
    Object.assign(pack.items[0], {source_span_ids: ["A"]});
    const feedback = {...event(""), detail: {...event("").detail, item_id: "A", trace_id: "QTR-1",
      feedback_type: "relevant", reviewed_span_ids: ["other"]}};
    const ack = {...root, operation: "context_feedback", target: {item_id: "A"}, feedback_type: "relevant"};
    backend.mockResolvedValueOnce({...ack, pack_id: "other"}).mockResolvedValueOnce(ack);
    await view.handleContextTraceFeedback(feedback);
    expect(notice).not.toHaveBeenCalledWith("Feedback recorded.");
    await view.handleContextTraceFeedback(feedback);
    expect(notice).toHaveBeenCalledWith("Feedback recorded.");
    expect(backend.mock.calls[0][0]).toContain("/captured");
    expect(backend.mock.calls[0][0]).not.toContain("other");
  });

  it("keeps the old pack when a refresh lacks an identity or returns another operation", async () => {
    const {backend, view, pack, root, event} = panel();
    for (const reply of [{ok: true}, {...root, operation: "context_verify"}]) {
      backend.mockResolvedValueOnce(reply);
      await view.handleContextTraceRefetch(event(""));
      expect(view.lastQueryTrace.context_pack).toBe(pack);
    }
  });

  it("keeps root identity on conflict and rejects stale clicks and out-of-order refreshes", async () => {
    const {backend, view, action, root, event} = panel();
    backend.mockResolvedValueOnce({ok: false, error_type: "snapshot_conflict", expected_snapshot_id: "SNAP-1",
      current_snapshot_id: "SNAP-2", resolution: "refetch_or_rebase"});
    await action("verify");
    expect.soft(view.lastQueryTrace.context_pack).toMatchObject({...root, ok: false, current_snapshot_id: "SNAP-2"});
    const refetch = () => view.handleContextTraceRefetch(event(""));
    const first = deferred<any>();
    backend.mockReturnValueOnce(first.promise).mockResolvedValueOnce({...root, operation: "context_fetch", pack_id: "fresh"});
    const slow = refetch();
    await refetch();
    first.resolve({...root, operation: "context_fetch", pack_id: "late"});
    await slow;
    expect.soft(view.lastQueryTrace.context_pack.pack_id).toBe("fresh");
    backend.mockResolvedValue({ok: false});
    await refetch();
    await view.handleContextTraceFeedback({...event(""), detail: {...event("").detail, item_id: "A",
      trace_id: "QTR-1", feedback_type: "relevant"}});
    expect(backend).toHaveBeenCalledTimes(3);
  });
});

describe("sidechat preparation scheduling", () => {
  it.each([[false, "research", "off"], [true, undefined, "search"], [true, "invalid", "search"],
    [true, "research", "research"], [true, "discovery", "discovery"]])(
    "renders the effective mode for enabled=%s and saved profile=%s", (enabled, mode, expected) => {
      const {view} = harness();
      view.knowledgeToggleEl = {};
      Object.assign(view.plugin.settings, {sidechatKnowledgeEnabled: enabled, sidechatKnowledgeMode: mode});
      view.syncKnowledgeToggle();
      expect(view.knowledgeToggleEl.value).toBe(expected);
    });

  it.each(["search", "research", "discovery"])("keeps explicit PDF pages but gates automatic semantic hits for %s", async mode => {
    const {view, fetchContext, getPdfContext} = harness([
      {label: "paper", isActive: true, viewType: "pdf", filePath: "paper.pdf", pdfPage: {pageNum: 1}},
    ]);
    view.plugin.settings.sidechatKnowledgeMode = mode;
    getPdfContext.mockResolvedValue({sourceTracked: true, pages: [{pageNum: 1, text: "PRIMARY"}], outline: []} as any);
    const getPdfRagHits = vi.fn(async () => []);
    view.getIncuratorClient = () => ({available: true, fetchContext, getPdfContext, getPdfRagHits});
    expect(await view.buildIncuratorProviderContext({}, "Explain geometry")).toContain("PRIMARY");
    expect(getPdfRagHits).toHaveBeenCalledTimes(mode === "search" ? 0 : 1);
  });

  it("uses the previous question only for an unambiguous follow-up with Knowledge", async () => {
    const {view, fetchContext} = harness();
    const q = "평면의 교선은 어떻게 구해?";
    const user: any = {role: "user", content: q};
    const latest = {role: "user", content: "왜?"};
    Object.assign(view.plugin.settings, {sidechatKnowledgeEnabled: true, provider: "openai"});
    Object.assign(view.plugin, {getAvailableModels: () => ({}), sessionData: {chatSessions: []}});
    Object.assign(view, {pendingContextRefs: [], loadCursorStyleRules: () => "",
      messages: [user, {role: "assistant", content: "Never search this answer"}, latest,
        {role: "assistant", content: "", isStreaming: true}]});
    const ask = () => view.buildLLMMessages({openTabs: []});
    await ask();
    expect(fetchContext).toHaveBeenLastCalledWith(q + "\n\n왜?", expect.anything());
    latest.content = "다른 최적화 방법은?";
    await ask();
    expect(fetchContext).toHaveBeenLastCalledWith(latest.content, expect.anything());
    latest.content = "왜?";
    for (const failure of ["Stopped before the answer was ready.", "❌ Error: timeout"]) {
      view.messages[1].content = failure;
      await ask();
      expect(fetchContext).toHaveBeenLastCalledWith(latest.content, expect.anything());
    }
    view.messages[1].content = "answered";
    user.contextRefs = [{type: "file", filePath: "Other.md", sourceViewType: "auto"}];
    await ask();
    expect(fetchContext).toHaveBeenLastCalledWith(latest.content, expect.anything());
  });

  it("preserves the Knowledge lens, source citations and complete equations in a fresh CLI question", async () => {
    const {view} = harness();
    const question = "노트에서 이 확률 분포의 정의를 찾아줘";
    // One cut lands inside a display. The other falls before the separator
    // because the backend counts Unicode code points and JS counts UTF-16 units.
    const display = "정".repeat(1200) + "\n…\n$$p=" + "x".repeat(894) + "$$";
    const inline = "𝛼".repeat(1200) + "\n…\n$p=𝛼$";
    const backend = vi.fn(async () => ({
      ok: true,
      persona: {text: "Geometry research", verification_philosophy: "proof", output_intent: "researcher"},
      policy: {
        workspace_id: "Lab", excluded: ["explore"],
        applied_filters: [{filter: "source_include", value: ["Lab/**"]},
          {filter: "exploration_enabled", value: false}, {filter: "max_explore_followups", value: 0}],
        declared: {avoid_merges: ["A != B"]},
      },
      items: [display, inline].map((detail, i) => ({
        kind: i ? "source_span" : "search_hit", detail, record_id: "SPAN-" + i, source_span_ids: ["SPAN-" + i],
        locator: {source_kind: "vault_markdown", relpath: "Lab/Probability.md", heading: "Proof", locator_status: "exact"},
      })),
    }));
    const settings = view.plugin.settings;
    Object.assign(settings, {provider: "openai", sidechatKnowledgeEnabled: true, maxContextLength: 128000});
    Object.assign(view.plugin, {getAvailableModels: () => ({}), sessionData: {chatSessions: []}});
    Object.assign(view, {
      messages: [{role: "user", content: question}, {role: "assistant", content: "", isStreaming: true}],
      pendingContextRefs: [], loadCursorStyleRules: () => "", workspaceNotesFor: async () => "",
      getIncuratorClient: () => new IncuratorClient(settings, "0.87.0", async args =>
        args[1] === "version" ? {build: {backend_version: "0.87.0"}} : backend()),
    });
    const messages = await view.buildLLMMessages({openTabs: []});
    const prompt = Object.create(LLMClient.prototype).messagesToCliPrompt(messages);
    expect(backend).toHaveBeenCalledTimes(1);
    expect(prompt.match(/Usually 2–4 sentences suffice/g)).toHaveLength(1);
    for (const part of [question, "Geometry research", "Verification: proof", "researcher", "workspace Lab",
      "source_include=Lab/**", "exploration_enabled=false", "max_explore_followups=0", "lens_excluded: explore",
      "keep_distinct (requested, not enforced): A != B", "id: search_hit SPAN-0", "id: source_span SPAN-1",
      "[[Lab/Probability#Proof]]", display, inline]) {
      expect.soft(prompt.includes(part), part.slice(-48)).toBe(true);
    }
    expect(Buffer.byteLength(prompt)).toBeLessThan(inputBudget(settings.maxContextLength, settings.provider));
  });

  it.each(["switch", "delete"])("invalidates a selection search and pending preparation on session %s", async action => {
    const {view, fetchContext} = harness();
    const other = {id: "B", messages: [{role: "assistant", content: "B answer"}]};
    Object.assign(view.plugin, {sessionData: {activeChatSessionId: "A", chatSessions: [{id: "A"}, other]},
      llmClient: {abort: vi.fn()}, saveSessionData: vi.fn()});
    Object.assign(view, {messages: [{role: "assistant", content: "A answer"}], renderMessages: vi.fn(),
      renderContextChips: vi.fn(), syncSessionControls: vi.fn(), persistCurrentSession: vi.fn()});
    fetchContext.mockResolvedValue({ok: true} as any);
    const prepare = () => view.buildIncuratorProviderContext({}, "이거?", [
      {type: "selection", label: "A", content: "PRIVATE_A"},
    ]);
    await prepare();
    expect(view.lastQueryTrace.question).toBe("이거?");
    const late = deferred<any>();
    fetchContext.mockReturnValueOnce(late.promise);
    const pending = prepare();
    if (action === "switch") await view.onSessionChange("B");
    else await view.deleteChatSessionById("A");
    late.resolve({ok: true, trace_id: "STALE"});
    await pending;
    expect(view.messages[0].content).toBe("B answer");
    expect(view.lastQueryTrace).toBeNull();
    expect(view.lastLookup).toBeUndefined();
  });

  it.each(["expand", "verify"])("discards a late %s result when another pack has become active", async action => {
    const {view} = harness();
    const wait = deferred<any>();
    const request = vi.fn(() => wait.promise);
    view.getIncuratorClient = () => ({available: true, expandContext: request, verifyContext: request});
    view.lastQueryTrace = {context_pack: {ok: true, pack_id: "A", trace_id: "QTR-A", snapshot: {snapshot_id: "1"},
      items: [{verification_handle: "same", record_id: "A", kind: "source_span"}],
      next: [{handle: "same", item_id: "B", snapshot_id: "1"}]}};
    view.lastLookup = {result: view.lastQueryTrace, workspacePath: "/captured"};
    view.renderMessages = vi.fn();
    const pending = view.handleContextTraceAction("context:" + action, {
      stopPropagation: vi.fn(), detail: {pack_id: "A", snapshot_id: "1", handle: "same"},
    });
    const item = {verification_handle: "same", record_id: "B"};
    view.lastQueryTrace = {context_pack: {pack_id: "B", items: [item]}};
    wait.resolve({ok: true, items: [{record_id: "A"}], item: {record_id: "A"}});
    await pending;
    expect(request).toHaveBeenCalledWith(expect.objectContaining({workspacePath: "/captured"}));
    expect(view.lastQueryTrace.context_pack.items).toEqual([item]);
    expect(view.renderMessages).not.toHaveBeenCalled();
  });

  it("never starts a send for a session that changed during prompt preparation", async () => {
    const {view} = harness();
    const next = [{role: "user", content: "new draft"}];
    Object.assign(view.plugin, {assertActivePluginBundle: vi.fn(), refreshActiveContext: () => ({openTabs: []})});
    Object.assign(view, {messages: [], pendingContextRefs: [], inputEl: {value: "explain", style: {}},
      sendBtn: {setAttribute: vi.fn()}, renderContextChips: vi.fn(), renderMessages: vi.fn(),
      persistCurrentSession: vi.fn(), maybeAutoOpenDiff: vi.fn(), streamAssistantWithContinuation: vi.fn(),
      buildLLMMessages: async () => { view.messages = next; return []; }});
    await view.handleSend();
    expect(view.streamAssistantWithContinuation).not.toHaveBeenCalled();
    expect(view.maybeAutoOpenDiff).not.toHaveBeenCalled();
    expect(view.messages).toBe(next);
  });

  it("keeps the complete session during Continue and never restores it over a different one", async () => {
    const {view} = harness();
    const partial = {role: "assistant", content: "partial", truncated: true, turnId:"saved-turn"};
    const original = [{role: "user", content: "A"}, partial, {role: "user", content: "later"}];
    const wait = deferred<any>();
    Object.assign(view.plugin, {refreshActiveContext: () => ({openTabs: []})});
    Object.assign(view, {messages: original, sendBtn: {setAttribute: vi.fn()},
      buildLLMMessages: vi.fn(() => wait.promise), runContinuationRounds: vi.fn(),
      renderMessages: vi.fn(), maybeAutoOpenDiff: vi.fn(), persistCurrentSession: vi.fn()});
    const pending = view.continueTruncatedMessage(partial);
    const during = view.messages;
    const saved = view.cloneMessages(during);
    const switched = [{role: "user", content: "B"}];
    view.messages = switched;
    wait.resolve([]);
    await pending;
    expect(during).toBe(original);
    expect(saved[1]).toMatchObject({truncated: true, isStreaming: false});
    expect(view.messages).toBe(switched);
    expect(view.buildLLMMessages.mock.calls[0][2]).toEqual(original.slice(0, 2));
    expect(view.runContinuationRounds).not.toHaveBeenCalled();
    expect(view.persistCurrentSession).not.toHaveBeenCalled();
  });

  it("searches the current selected text, preserves attribution and refetches in the same workspace", async () => {
    const {view, fetchContext} = harness([{isActive: true, viewType: "markdown", selectedText: "incidental"}]);
    const question = "이게 뭐야? 내가 쓴 관련 노트가 있어?";
    const ref = {type: "line-range", label: "Note:L4", content: "Gaussian Splatting", isPinned: true};
    fetchContext.mockResolvedValue({ok: true, operation: "context_fetch", trace_id: "QTR-test",
      pack_id: "PACK-test", snapshot: {snapshot_id: "SNAP-test"}} as any);
    const pack = await view.buildIncuratorProviderContext({}, question, [
      {...ref, content: "SECRET", includeInPrompt: false}, ref,
    ]);
    const search = ref.content + "\n\n" + question;
    expect(fetchContext).toHaveBeenCalledWith(search, expect.objectContaining({workspacePath: "/vault/01_Workspaces/Lab"}));
    expect(view.workspaceNotesFor).toHaveBeenCalledWith(search, expect.any(String), question, "search", expect.any(Promise));
    expect(pack).toContain('query="' + question + '"');
    expect(view.lastQueryTrace.question).toBe(question);
    expect(view.lastQueryTrace.trace).toBeUndefined();
    view.contextWorkspacePath = () => "/other";
    view.plugin.settings.sidechatKnowledgeMode = "research";
    view.renderMessages = vi.fn();
    await view.handleContextTraceRefetch({stopPropagation: vi.fn(), detail: {pack_id: "PACK-test"}});
    expect(fetchContext.mock.calls[1]).toEqual(fetchContext.mock.calls[0]);
    expect(view.lastQueryTrace.trace).toBeUndefined();
    const stale = deferred<any>();
    fetchContext.mockReturnValueOnce(stale.promise);
    const refreshing = view.handleContextTraceRefetch({stopPropagation: vi.fn(), detail: {pack_id: "PACK-test"}});
    view.lastQueryTrace = {question: "새 질문"};
    stale.resolve({ok: true, trace_id: "OLD"});
    await refreshing;
    expect(view.lastQueryTrace).toEqual({question: "새 질문"});
  });

  it("uses only the included active highlight for automatic queries when no explicit selection exists", async () => {
    const {view, fetchContext} = harness([{isActive: false, selectedText: "INACTIVE"},
      {isActive: true, viewType: "markdown", selectedText: "ResNet"}]);
    await view.buildIncuratorProviderContext({}, "이건?", [{type: "file", label: "x", sourceViewType: "auto", content: "ALL"}]);
    expect(fetchContext).toHaveBeenCalledWith("ResNet\n\n이건?", expect.anything());
    await view.buildIncuratorProviderContext({}, "다른 질문", [{type: "image", label: "Crop", content: "IMAGE"}]);
    expect(fetchContext).toHaveBeenLastCalledWith("다른 질문", expect.anything());
    await view.buildIncuratorProviderContext({}, "이건?", undefined, false);
    expect(fetchContext).toHaveBeenCalledTimes(2);
    expect(view.workspaceNotesFor).toHaveBeenCalledTimes(2);
    await view.buildIncuratorProviderContext({}, "이건?", [{type: "pdf-page", label: "Selected Text",
      filePath: "A.pdf", pageNum: 2, content: "Dual conic"}]);
    expect(fetchContext).toHaveBeenLastCalledWith("Dual conic\n\n이건?", expect.anything());
    await view.buildIncuratorProviderContext({}, "이건?", [{type: "pdf-page", label: "A p.2 (Selection)",
      filePath: "A.pdf", pageNum: 2, content: "WHOLE PAGE"}]);
    expect(fetchContext).toHaveBeenLastCalledWith("이건?", expect.anything());
  });

  it("skips automatic knowledge when off but retains explicit PDF references", async () => {
    const { view, fetchContext } = harness([{ label: "paper", isActive: true, viewType: "pdf", pdfPage: { text: "visible", pageNum: 1 } }]);
    const text = await view.buildIncuratorProviderContext({}, "Explain equation 4", undefined, false);
    expect(fetchContext).not.toHaveBeenCalled();
    expect(view.workspaceNotesFor).not.toHaveBeenCalled();
    expect(text).toContain("explicit reference");
    expect(text).not.toContain("incurator_lookup_status");
  });

  it("distinguishes a failed search inside a successful pack and preserves independent evidence", async () => {
    const {view, fetchContext} = harness();
    const warnings = ["search unavailable: PRIVATE_FAILURE_PATH", "vector_failed: Error: PRIVATE_VECTOR"];
    const pack = {ok: true, warnings, items: []};
    fetchContext.mockResolvedValueOnce(pack);
    const empty = await view.buildIncuratorProviderContext({}, "Related notes?");
    expect(empty).toContain("<incurator_lookup_status>");
    expect(empty).not.toMatch(/PRIVATE|incurator_evidence_pack/);

    fetchContext.mockResolvedValueOnce({...pack, items: [{detail: "Independent graph support"}]} as any);
    const mixed = await view.buildIncuratorProviderContext({}, "Related notes?");
    expect(mixed).toContain("<incurator_lookup_status>");
    expect(mixed).toContain("Independent graph support");
    expect(mixed).not.toContain("PRIVATE");
    expect(pack.warnings[0]).toContain("PRIVATE_FAILURE_PATH");
  });

  it("marks only failed automatic lookups without forwarding backend diagnostics", async () => {
    const {view, fetchContext} = harness();
    const settings = view.plugin.settings;
    const backend = vi.fn(async () => ({ok: false, error: "SECRET", warnings: ["PRIVATE"],
      items: [{summary: "STALE"}]}));
    view.getIncuratorClient = () => new IncuratorClient(settings, "0.87.0", async args =>
      args[1] === "version" ? {build: {backend_version: "0.87.0"}} : backend());
    const prepare = (question = "이 수식을 설명해줘") => view.buildIncuratorProviderContext({}, question);
    const text = await prepare();
    expect(text).toContain("<incurator_lookup_status>");
    expect(text).toContain("workspace notes");
    expect(text).not.toMatch(/SECRET|PRIVATE|STALE|incurator_evidence_pack/);
    expect(view.lastQueryTrace).toBeFalsy();
    expect(await prepare("again")).not.toContain("incurator_lookup_status");
    expect(backend).toHaveBeenCalledOnce();

    view.getIncuratorClient = () => ({available: true, fetchContext});
    fetchContext.mockResolvedValue({ok: true, items: [], coverage: {sufficiency: "not_applicable"}} as any);
    const empty = await prepare();
    expect(empty).toContain("<incurator_evidence_pack");
    expect(empty).not.toContain("incurator_lookup_status");
    view.getIncuratorClient = () => ({available: false});
    expect(await prepare()).toContain("incurator_lookup_status");
  });

  it.each(["search", "research", "discovery"])("discloses a disabled backend only when %s requests evidence", async mode => {
    const {view, fetchContext} = harness();
    Object.assign(view.plugin.settings, {incuratorEnabled: false, sidechatKnowledgeMode: mode});
    const prepare = (query: string, refs?: any[], enabled = true) =>
      view.buildIncuratorProviderContext({}, query, refs, enabled);
    expect(await prepare("Related notes?")).toContain("<incurator_lookup_status>");
    expect(await prepare("Related notes?", undefined, false)).toBe("");
    expect(await prepare("again")).toBe("");
    expect(await prepare("rewrite this", [{type: "selection", label: "text", content: "passage"}])).toBe("");
    expect(view.workspaceNotesFor).not.toHaveBeenCalled();
    expect(fetchContext).not.toHaveBeenCalled();
  });

  it("starts evidence before a slow PDF read finishes and consults project notes once", async () => {
    const { view, fetchContext, getPdfContext } = harness([1, 2, 3].map((n) => ({
      label: `paper ${n}`, isActive: true, viewType: "pdf", filePath: `paper${n}.pdf`, pdfPage: { pageNum: 1 },
    })));
    const pdf = deferred<any>();
    getPdfContext.mockImplementation(() => pdf.promise);
    const pending = view.buildIncuratorProviderContext({}, "Explain geometry", undefined, true);
    await Promise.resolve();
    expect(fetchContext).toHaveBeenCalledTimes(1);
    expect(view.workspaceNotesFor).toHaveBeenCalledTimes(1);
    pdf.resolve({ pages: [], outline: [] });
    const text = await pending;
    expect(text.match(/workspace notes/g)).toHaveLength(1);
  });

  it("starts workspace reads alongside Discovery and passes the same evidence to both comparisons", async () => {
    const {view, fetchContext} = harness();
    view.plugin.settings.sidechatKnowledgeMode = "discovery";
    const result = deferred<any>();
    fetchContext.mockImplementation(() => result.promise);
    const pending = view.buildIncuratorProviderContext({}, "Explain geometry", undefined, true);
    await Promise.resolve();
    expect(fetchContext).toHaveBeenCalledTimes(1);
    expect(view.workspaceNotesFor).toHaveBeenCalledTimes(1);
    const evidence = view.workspaceNotesFor.mock.calls[0][4];
    const pack = {ok: true, items: [{kind: "source_span", record_id: "SPAN-a1234567"}]};
    result.resolve(pack);
    expect(await pending).toContain("SPAN-a1234567");
    expect(await evidence).toBe(pack);
  });

  it("consults workspace notes in a markdown-only turn and defaults missing setting to on", async () => {
    const { view, fetchContext } = harness();
    delete view.plugin.settings.sidechatKnowledgeEnabled;
    const text = await view.buildIncuratorProviderContext({}, "Explain geometry");
    expect(fetchContext).toHaveBeenCalledTimes(1);
    expect(view.workspaceNotesFor).toHaveBeenCalledTimes(1);
    expect(text).toContain("workspace notes");
  });

  it("uses the captured note's workspace after the active tab changes", async () => {
    const { view, fetchContext } = harness();
    delete view.contextWorkspacePath;
    view.app.vault = { adapter: { getBasePath: () => "/vault" } };
    await view.buildIncuratorProviderContext({ filePath: "01_Workspaces/Original/note.md" }, "Explain geometry");
    expect(fetchContext).toHaveBeenCalledWith("Explain geometry", expect.objectContaining({
      workspacePath: "/vault/01_Workspaces/Original",
    }));
    expect(view.workspaceNotesFor).toHaveBeenCalledWith("Explain geometry", "01_Workspaces/Original", "Explain geometry", "search", expect.any(Promise));
  });

  it("observes failed optional reads while document work is pending", async () => {
    const { view, fetchContext, getPdfContext } = harness([{ label: "paper", isActive: true, viewType: "pdf", filePath: "paper.pdf", pdfPage: { pageNum: 1 } }]);
    const pdf = deferred<any>();
    getPdfContext.mockImplementation(() => pdf.promise);
    fetchContext.mockRejectedValue(new Error("retrieval offline"));
    view.workspaceNotesFor.mockRejectedValue(new Error("note offline"));
    const pending = view.buildIncuratorProviderContext({}, "Explain geometry", undefined, true);
    // Let both rejections settle before unblocking the independent document read.
    await new Promise((resolve) => setTimeout(resolve, 0));
    pdf.resolve({ pages: [], outline: [] });
    const text = await pending;
    expect(text).toContain("explicit reference");
    expect(text).toContain("<incurator_lookup_status>");
    expect(text).not.toMatch(/retrieval offline|note offline/);
  });
});

describe("canonical edit review target", () => {
  it.each(["Research Notes/a.md", "/vault/Research Notes/a.md", "Research%20Notes/a.md"])(
    "opens review for %s when it resolves to the focused note",
    async (filepath) => {
      const { view } = harness();
      Object.assign(view, {
        getEditTargetContextForMessage: () => undefined,
        extractMultiEditProposals: () => [{ filepath, search: "old", replace: "new" }],
        resolveVaultFile: () => ({ path: "Research Notes/a.md" }),
        reviewFileEditProposals: vi.fn(async () => true),
      });
      view.app.workspace.getActiveViewOfType = () => ({ file: { path: "Research Notes/a.md" } });
      const msg = { content: "edit proposal" };
      await view.maybeAutoOpenDiff(msg);
      expect(view.reviewFileEditProposals).toHaveBeenCalledTimes(1);
      expect(msg).toMatchObject({ diffAutoOpened: true });
      await view.maybeAutoOpenDiff(msg);
      expect(view.reviewFileEditProposals).toHaveBeenCalledTimes(1);
    },
  );

  it("keeps review closed while a different note is focused", async () => {
    const { view } = harness();
    Object.assign(view, {
      getEditTargetContextForMessage: () => undefined,
      extractMultiEditProposals: () => [{ filepath: "/vault/a.md", search: "old", replace: "new" }],
      resolveVaultFile: () => ({ path: "a.md" }),
      reviewFileEditProposals: vi.fn(async () => true),
    });
    view.app.workspace.getActiveViewOfType = () => ({ file: { path: "b.md" } });
    await view.maybeAutoOpenDiff({ content: "edit proposal" });
    expect(view.reviewFileEditProposals).not.toHaveBeenCalled();
  });
});

describe("assembled Knowledge-off chat", () => {
  const tabs = ["Writing", "Notes", "Hidden"].map((name, i) => ({
    label: name, filePath: `Lab/${name}.md`, viewType: "markdown",
    isActive: i === 0, isVisible: i !== 2, content: `# Section ${i}\nDraftBody${i}`,
  }));
  function turn(question: string) {
    const { view, fetchContext } = harness();
    // Exercise the real tab inclusion and message assembly paths, including the
    // empty assistant row inserted by Send before preparation starts.
    delete view.getPromptIncludedTabs;
    delete view.getOpenTabKey;
    Object.assign(view, {
      activeContextIncludedKeys: new Set(), activeContextExcludedKeys: new Set(),
      loadCursorStyleRules: () => "", pendingContextRefs: [],
      messages: [
        { role: "user", content: "First question" },
        { role: "assistant", content: "<think>private-state</think>PriorAnswer" },
        { role: "user", content: question },
        { role: "assistant", content: "", isStreaming: true },
      ],
    });
    Object.assign(view.plugin, {
      sessionData: { chatSessions: [] }, getAvailableModels: () => ({}),
      readVaultNote: vi.fn(async () => null),
    });
    view.plugin.settings.sidechatKnowledgeEnabled = false;
    const ctx = { ...tabs[0], fileContent: tabs[0].content, openTabs: tabs };
    return { view, ctx, fetchContext };
  }

  it.each(["antigravity", "openai"])("sends included drafts and history once to %s", async (provider) => {
    const {view, ctx, fetchContext} = turn("지금 작성 중인 문서 목록 알려줘");
    view.plugin.settings.provider = provider;
    const messages = await view.buildLLMMessages(ctx);
    const text = JSON.stringify(messages);
    expect(messages.at(-1).role).toBe("user");
    expect(text).toContain("* Writing [markdown] (Lab/Writing.md)");
    expect(text).toContain("Lab/Notes.md");
    for (const word of ["DraftBody0", "DraftBody1", "PriorAnswer", "First question"]) {
      expect(text.split(word)).toHaveLength(2);
    }
    expect(text).not.toMatch(/Hidden|DraftBody2|private-state|edit_review_loop|workspace_notes|2–4 sentences/);
    expect(text.length).toBeLessThan(3500);
    expect(view.messages[1].content).toContain("private-state");
    expect(fetchContext).not.toHaveBeenCalled();
  });

  it("shares one reading budget across Korean notes and a saved pin without trimming dialogue", async () => {
    const {view, ctx, fetchContext} = turn("방사휘도에 대한 결론은?");
    view.plugin.settings.provider = "openai";
    view.plugin.settings.maxContextLength = 32000;
    const first = "처음 " + "측정 ".repeat(17000) + "방사휘도 결과 ALPHA";
    const second = "# " + "m".repeat(40000) + "\n## 방사휘도\n결과 BETA";
    const live = [{...tabs[0], content: first, selectedText: first},
      {...tabs[1], content: second}, tabs[2]];
    const saved = {type: "file", filePath: "older.md", label: "older.md", isPinned: true,
      content: "a".repeat(90000) + " 방사휘도 결과 OLD"};
    view.messages[0].contextRefs = [saved];
    view.messages[1].content = "Before " + "prior ".repeat(1300) + "after";
    const before = JSON.stringify(view.messages);
    const messages = await view.buildLLMMessages({...ctx, fileContent: first, openTabs: live});
    const payload = JSON.stringify(messages);
    expect(Buffer.byteLength(payload)).toBeLessThan(32000);
    for (const part of ["방사휘도에 대한 결론은?", "ALPHA", "BETA", "OLD", view.messages[1].content,
      "</primary_focus_selection>", "</background_reference_only>", "First question"]) {
      expect(payload).toContain(part);
    }
    expect(payload).not.toContain("DraftBody2");
    expect(fetchContext).not.toHaveBeenCalled();
    expect(JSON.stringify(view.messages)).toBe(before);
  });

  it("finds fresh evidence for a short same-note follow-up without replaying a topic in another file", async () => {
    const {view, ctx, fetchContext} = turn("그럼 그 근거는?");
    const content = "본문 ".repeat(100000) + "\n## 방사휘도\nFRESH_EVIDENCE";
    const tab = {...tabs[0], content};
    view.messages[0].content = "방사휘도에 대한 결론은?";
    view.messages[0].contextRefs = [{type: "file", label: tab.label, filePath: tab.filePath, sourceViewType: "auto", content: ""}];
    const ask = async (active = tab, openTabs = [active]) =>
      JSON.stringify((await view.buildLLMMessages({...ctx, filePath: active.filePath, fileContent: content, openTabs})).at(-1));
    expect(await ask()).toContain("FRESH_EVIDENCE");
    expect(fetchContext).not.toHaveBeenCalled();
    expect(await ask({...tab, filePath: "Different/Writing.md"})).not.toContain("FRESH_EVIDENCE");
    expect(await ask(tab, [tab, tabs[1]])).not.toContain("FRESH_EVIDENCE");
    expect(await ask({...tab, selectedText: "본문"} as typeof tab)).not.toContain("FRESH_EVIDENCE");
    view.messages[2].content = "그럼 손실함수는?";
    expect(await ask()).not.toContain("FRESH_EVIDENCE");
    view.messages[2].content = "왜?";
    view.messages[0].contextRefs.push({...view.messages[0].contextRefs[0], filePath: "other.md"});
    expect(await ask()).not.toContain("FRESH_EVIDENCE");
  });

  it("searches fresh editor text again on a follow-up and keeps the short highlight", async () => {
    const {view, ctx} = turn("Where is the spectrometer?");
    const selectedText = "$$x=1$$";
    const first = selectedText + " padding".repeat(30000) + " spectrometer FOUND";
    const active = {...tabs[0], content: first, selectedText};
    const ask = () => view.buildLLMMessages({...ctx, openTabs: [active], fileContent: active.content});
    const one = JSON.stringify(await ask());
    expect(one).toContain("spectrometer FOUND");
    expect(one).toContain("<primary_focus_selection>\\n$$x=1$$");
    active.content += " z".repeat(120000) + " radiometer UPDATED";
    view.messages[2].content = "Where is the radiometer?";
    const two = JSON.stringify(await ask());
    expect(two).toContain("radiometer UPDATED");
    expect(two).toContain("</background_reference_only>");
  });

  it("projects an oversized explicit line range for reading only and keeps exact edit input", async () => {
    const {view} = turn("What is the zephyr measurement?");
    view.plugin.settings.maxContextLength = 16000;
    const original = "abc\n".repeat(30000) + "zephyr measurement 283";
    const ref = {type: "line-range", filePath: "a.md", label: "a:L1-30001", lineStart: 1,
      lineEnd: 30001, content: original};
    view.messages[2].contextRefs = [ref];
    const text = JSON.stringify(await view.buildLLMMessages({openTabs: []}));
    expect(text.length).toBeLessThan(16000);
    expect(text).toContain("zephyr measurement 283");
    expect(text).toContain("a:L1-30001");
    expect(text).toContain("<primary_focus_selection>");
    expect(text).toContain("omitted");
    expect(text).not.toContain("<edit_review_loop>");
    expect(ref).toMatchObject({content: original, lineStart: 1, lineEnd: 30001});
    view.messages[2].content = "Please rewrite these lines.";
    const edited = await view.buildLLMMessages({openTabs: []});
    expect(edited.at(-1).content[0].text).toContain(original);
  });

  it("keeps a short visible source whole and shares it with the same exact pin", async () => {
    const {view, ctx} = turn("Find the occlusion parameter");
    const tab = {...tabs[0], content: "short ".repeat(80) + "EXACT_SHORT"};
    const pin = {type: "file", filePath: tab.filePath, label: tab.label, isPinned: true,
      content: tab.content};
    view.messages[2].contextRefs = [pin, {...pin, filePath: "Other.md"}];
    const long = {...tabs[1], content: "x ".repeat(110000) + "occlusion CORRECT"};
    const messages = await view.buildLLMMessages({...ctx, openTabs: [long, tab]});
    const text = JSON.stringify(messages);
    expect(text.split(tab.content)).toHaveLength(3);
    expect(text).toContain("occlusion CORRECT");
  });

  it.each([true, false])("allocates one full body before dividing identical live and attached files (pin=%s)", async isPinned => {
    const {view, ctx} = turn("Summarize this note");
    const content = "UNIQUE_START " + "hello ".repeat(10000) + "TAIL_ANSWER";
    const tab = {...tabs[0], content};
    view.messages[2].contextRefs = [{type: "file", label: tab.label, filePath: tab.filePath, content, isPinned}];
    const messages = await view.buildLLMMessages({...ctx, openTabs: [tab], fileContent: content});
    const payload = JSON.stringify(messages);
    expect(payload.split("UNIQUE_START")).toHaveLength(2);
    expect(payload).toContain("TAIL_ANSWER");
    if (!isPinned) expect(payload).toContain("<primary_focus_selection>\\n[See live tab]");
  });

  it.each(["line-range", "live"])("reserves the latest %s highlight before older pins", async kind => {
    const {view, ctx} = turn("Explain the selection");
    view.plugin.settings.maxContextLength = 32000;
    view.messages[1].content = "previous answer ".repeat(1430);
    view.messages[0].contextRefs = Array.from({length: 12}, (_, i) => ({
      type: "file", filePath: i + ".md", label: i + ".md", isPinned: true, content: "p".repeat(3000)
    }));
    const selectedText = "FocusSample ".repeat(8);
    const tab = {...tabs[0], content: "a".repeat(2500) + selectedText, selectedText};
    if (kind === "line-range") {
      view.messages[2].contextRefs = [{type: kind, label: "a:L1", content: selectedText, filePath: "a.md",
        lineStart: 1, lineEnd: 1}];
    }
    const messages = await view.buildLLMMessages({...ctx, openTabs: kind === "live" ? [tab] : []});
    expect(JSON.stringify(messages.at(-1))).toContain("<primary_focus_selection>\\n" + selectedText);
  });

  it("ignores a whitespace-only selection and keeps questions about changes on the reading path", async () => {
    const {view, ctx} = turn("방사휘도 변경 전 값이 뭐야?");
    view.plugin.settings.maxContextLength = 32000;
    const selectedText = " ".repeat(50000);
    const content = selectedText + "방사휘도 12345";
    const text = JSON.stringify(await view.buildLLMMessages({...ctx, fileContent: content,
      openTabs: [{...tabs[0], content, selectedText}]}));
    expect(text).toContain("방사휘도 12345");
    expect(text).not.toContain("<open_markdown_edit_targets>");
    expect(text).not.toContain("</primary_focus_selection>");
  });

  it("uses the current referenced line when the same words occur earlier and the highlight has cleared", async () => {
    const {view, ctx} = turn("이게 뭐야?");
    const content = "EARLY duplicate\n" + "filler\n".repeat(50000) + "duplicate LATE_DETAIL";
    view.messages[2].contextRefs = [{type: "line-range", label: "Writing:L50002", filePath: tabs[0].filePath,
      lineStart: 50002, lineEnd: 50002, content: "duplicate"}];
    const ask = () => view.buildLLMMessages({...ctx, fileContent: content, openTabs: [{...tabs[0], content}]});
    const text = JSON.stringify(await ask());
    expect(text).toContain("LATE_DETAIL");
    expect(text).not.toContain("EARLY");
    expect(text.split("</primary_focus_selection>")).toHaveLength(2);
    view.messages[2].contextRefs[0].lineStart = 2;
    const stale = JSON.stringify(await ask());
    expect(stale).not.toContain("LATE_DETAIL");
  });

  it("keeps a shifted heading's neighbors only in its own background without moving the chip", async () => {
    const {view, ctx} = turn("이게 뭐야?");
    const quote = "Synthetic heading A";
    const prefix = ("a".repeat(2000) + "\n").repeat(51) + "NEARBY\n\n### " + quote + "\n";
    const live = [{...tabs[0], content: prefix + "OTHER_SECTION"},
      {...tabs[1], filePath: "Other/Writing.md", content: prefix + "CORRECT_SECTION"}];
    const ref = {type: "line-range", filePath: live[1].filePath, label: "Writing:L53",
      lineStart: 53, lineEnd: 53, content: quote};
    view.messages[2].contextRefs = [{...ref}];
    const messages = await view.buildLLMMessages({...ctx, openTabs: live, fileContent: live[0].content});
    const prompt = JSON.stringify(messages.at(-1));
    expect(prompt).toContain("NEARBY\\n\\n### " + quote + "\\nCORRECT_SECTION");
    expect(prompt).not.toContain("OTHER_SECTION");
    expect(prompt.split("</primary_focus_selection>")).toHaveLength(2);
    expect(view.messages[2].contextRefs).toEqual([ref]);
  });

  it("reserves a current live note and enabled pin before older evidence even under pressure", async () => {
    const {view, ctx} = turn("방사휘도에 대한 결론은?");
    view.plugin.settings.maxContextLength = 32000;
    view.messages[1].content = "previous answer ".repeat(1430);
    view.messages[0].contextRefs = Array.from({length: 13}, (_, i) => ({
      type: "file", label: "Writing.md", filePath: tabs[0].filePath, isPinned: true,
      content: "old ".repeat(750) + i
    }));
    view.messages[2].contextRefs = [{type: "file", label: "Current.md", filePath: "Current.md",
      isPinned: true, content: "pin ".repeat(1000) + "방사휘도 PIN_VALUE"}];
    const tab = {...tabs[0], content: "live ".repeat(1500) + "방사휘도 LIVE_VALUE"};
    const text = JSON.stringify(await view.buildLLMMessages({...ctx, openTabs: [tab]}));
    expect(text).toContain("LIVE_VALUE");
    expect(text).toContain("PIN_VALUE");
  });

  it("reserves space for the actual text when many tabs have large outlines", async () => {
    const {view, ctx} = turn("방사휘도 값은?");
    view.plugin.settings.maxContextLength = 32000;
    const openTabs = Array.from({length: 8}, (_, i) => ({...tabs[0], filePath: i+".md",
      content: ("# " + "시작".repeat(100) + "\n").repeat(40) + "방사휘도 VALUE" + i}));
    const messages = await view.buildLLMMessages({...ctx, openTabs});
    const text = JSON.stringify(messages);
    expect(Buffer.byteLength(text)).toBeLessThan(32000);
    expect(text).toContain("VALUE7");
  });

  it("omits interrupted reasoning without deleting literal tags from code examples", async () => {
    const {view, ctx} = turn("Show the example again");
    view.messages[1].content = "Example `<think>inline</think>`\n```xml\n<thinking>literal</thinking>\n```\n<think>interrupted";
    const text = JSON.stringify(await view.buildLLMMessages(ctx));
    expect(text).toContain("<think>inline</think>");
    expect(text).toContain("<thinking>literal</thinking>");
    expect(text).not.toContain("interrupted");
  });

  it("uses a short selection to locate a distant answer in a current pin before both size limits", async () => {
    const {view, ctx} = turn("이게 뭐야?");
    const selectedText = "방사휘도";
    const pin = {type: "file", isPinned: true, label: "Notes.md", filePath: "Lab/Notes.md", content: ""};
    const openTabs = [{...tabs[0], selectedText}, {...tabs[1], content: "본문 ".repeat(300000) + "\n## 방사휘도\nPIN_RESULT"}];
    const refreshed = await view.refreshPinnedContextRef(pin, openTabs);
    expect(refreshed.content).toContain("PIN_RESULT");
    view.messages[2].contextRefs = [refreshed];
    const messages = await view.buildLLMMessages({...ctx, openTabs: [openTabs[0]]});
    expect(JSON.stringify(messages.at(-1))).toContain("PIN_RESULT");
  });

  it("keeps the live Markdown as an edit target once for Korean edits", async () => {
    const {view, ctx} = turn("이 문장을 고쳐줘");
    const text = JSON.stringify(await view.buildLLMMessages(ctx));
    expect(text).toContain("<edit_review_loop>");
    expect(text).toContain("<open_markdown_edit_targets>");
    expect(text).toContain("<<<< SEARCH");
    expect(text.split("DraftBody1")).toHaveLength(2);
  });

  it.each(["오타를 수정하면서 원문 서식은 유지해줘", "링크를 변경해줘", "링크를 바꿔줄래?", "Remove all links in this note", "Delete every image from this Markdown file",
    "Convert all Markdown image links to HTML.", "모든 이미지 링크를 상대 경로로 변환해줘",
    "노트의 모든 링크 지워줘", "Could you please delete these links?"])("keeps bulk edit instructions for %s", async (request) => {
    const {view, ctx} = turn(request);
    view.messages[2].contextRefs = [{type:"line-range", label:"Lines", filePath:"Lab/Writing.md", lineStart:1, lineEnd:1, content:"Link"}];
    const text = JSON.stringify(await view.buildLLMMessages(ctx));
    expect(text).toContain("<edit_review_loop>");
    expect(text).toContain("every match");
  });

  it.each(["모델 구조를 변경하면서 성능이 왜 떨어졌어?", "학습률을 변경하면서 어떤 현상이 나타났어?",
    "구조를 변경하면서 생긴 문제를 설명해줘", "방사휘도를 변경하면 왜 결과가 달라져?", "식을 수정하면 무슨 일이 일어나?", "계수를 바꿔도 괜찮아?",
    "왜 이걸 수정해야 해?", "Why does the Jacobian change sign?", "How does the algorithm fix this error?",
    "What does this fix?", "How does this change the result?", "모든 링크의 경로가 뭐야?"])("omits edit examples for %s", async (request) => {
    const {view, ctx} = turn(request);
    expect(JSON.stringify(await view.buildLLMMessages(ctx))).not.toContain("<edit_review_loop>");
  });

  it("keeps an exact budget-sized source line for SEARCH with an inline LaTeX selection", async () => {
    const {view, ctx} = turn("수식 고쳐줘");
    const source = "    Equation: $$x=1$$ remains.  ";
    const selectedText = "$$x=1$$";
    view.plugin.settings.maxContextLength = source.length;
    const tab = { ...tabs[0], content: source, selectedText };
    const parts = view.buildActiveContextParts({ ...ctx, openTabs: [tab] }, true, [], []);
    const text = parts[0].text;
    expect(text).toContain("Lab/Writing.md");
    expect(text.split(source)).toHaveLength(2);
    expect(text).toContain("<primary_focus_selection>");
    expect(text).toContain("</open_markdown_edit_targets>");
  });

  it.each([0, 10, 150000])("bounds edit hints when the source exceeds the window (offset %i)", (offset) => {
    const {view, ctx} = turn("수식 고쳐줘");
    const source = "A".repeat(500000) + "OMITTED_MIDDLE" + "B".repeat(99986);
    view.plugin.settings.maxContextLength = 500000;
    const tab = { ...tabs[0], content: source, selectedText: source.slice(offset) };
    const text = view.buildActiveContextParts({ ...ctx, openTabs: [tab] }, true, [], [])[0].text;
    expect(text.length).toBeLessThan(501000);
    expect(text.split(source.slice(0, 500000) + "\n[...truncated]")).toHaveLength(2);
    expect(text).not.toContain("OMITTED_MIDDLE");
    expect(text).toContain(offset === 0 ? "Entire file" : "BBBBBBBB");
    expect(text).toContain("</open_markdown_edit_targets>");
  });

  it("preserves literal dollar sequences in reading highlights", async () => {
    const {view, ctx} = turn("Explain this");
    const selectedText = "$$x=1$$";
    const tab = { ...tabs[0], content: "See " + selectedText, selectedText };
    const messages = await view.buildLLMMessages({ ...ctx, openTabs: [tab] });
    expect(messages.at(-1).content[0].text).toContain(selectedText);
    const pdf = { ...tab, viewType: "pdf", filePath: "Paper.pdf", pdfPage: { pageNum: 1, text: tab.content } };
    expect(view.buildActiveContextParts({ ...ctx, openTabs: [pdf] }, false, [], [])[0].text).toContain(selectedText);
  });

  it("does not follow links from an excluded editor but resolves user links", async () => {
    const {view, ctx} = turn("[[Requested]] 링크가 뭐야?");
    ctx.fileContent = "[[Excluded]]";
    view.activeContextExcludedKeys.add(view.getOpenTabKey(tabs[0]));
    const text = JSON.stringify(await view.buildLLMMessages(ctx));
    expect(view.plugin.readVaultNote.mock.calls.map((call: string[]) => call[0])).toEqual(["Requested"]);
    expect(text).not.toMatch(/DraftBody0|<edit_review_loop>/);
  });

  it("keeps pinned PDF pointer guidance on a Markdown turn", async () => {
    const {view, ctx} = turn("Explain this");
    view.messages[2].contextRefs = [{type:"pdf-page", label:"Crop", isPinned:true, content:"Eq. (3)"}];
    const text = JSON.stringify(await view.buildLLMMessages(ctx));
    expect(text).toContain("<resolved_cross_references>");
    expect(text).not.toContain("read_pdf_page_image");
  });

  it.each(["pdf", "external-pdf"])("reuses covered %s pages with their locators, tail, focus and related text intact", async (viewType) => {
    const {view} = turn("Explain the selected idea");
    const current = "CURRENT_START " + "x".repeat(3600) + " selected words CURRENT_TAIL";
    const windowPages = [{pageNum: 8, text: current}];
    const ragHits = [{pageNum: 31, snippet: "DISTANT", score: 1}];
    if (viewType === "pdf") {
      windowPages.push({pageNum: 7, text: "BEFORE " + "z".repeat(3200)}, {pageNum: 9, text: "AFTER " + "y".repeat(80)});
      ragHits.length = 0;
    }
    const pdfPage = {pageNum: 8, text: composePdfContextText(8, current, windowPages, ragHits),
      windowPages, ragHits, selectedImageBase64: "CROP_BYTES"};
    const tab = {label: "Paper", filePath: "Lab/Paper.pdf", isVisible: true, isActive: true,
      viewType, pageNum: 8, pdfPage, selectedText: "selected words"};
    const text = JSON.stringify(await view.buildLLMMessages({ ...tab, openTabs: [tab] }));
    for (const word of ["CURRENT_START", "CURRENT_TAIL", "selected words", "CROP_BYTES",
      ...(viewType === "pdf" ? ["BEFORE", "AFTER", "[...truncated]"] : ["DISTANT"])]) {
      expect(text.split(word)).toHaveLength(2);
    }
    expect(text).toContain("<primary_focus_selection>");
    expect(text).toContain("### Page 8");
    expect(text).toContain("local_viewer");
    expect(text).toContain("Paper.pdf");
  });

  it("keeps additional pages and conflicting captures, including literal page labels", async () => {
    const {view} = turn("Explain this page");
    const pdfPage = {pageNum: 2, text: "VIEWER_ONLY\n\n[Nearby PDF pages]\n\nPage 1:\nOTHER_PAGE",
      windowPages: [{pageNum: 2, text: "DIFFERENT_CAPTURE"}, {pageNum: 1, text: "OTHER_PAGE"}]};
    const tab = {label: "P", filePath: "P.pdf", isVisible: true, isActive: true, viewType: "pdf", pageNum: 2, pdfPage};
    const text = JSON.stringify(await view.buildLLMMessages({ ...tab, openTabs: [tab] }));
    expect(text).toContain("DIFFERENT_CAPTURE");
    expect(text).toContain("VIEWER_ONLY");
    expect(text.split("OTHER_PAGE")).toHaveLength(3);
  });

  it("keeps every question and version while sending a repeated pin and live edit target once", async () => {
    const {view, ctx} = turn("Please rewrite this");
    const pin = {type: "file", label: "Writing.md", filePath: tabs[0].filePath, isPinned: true,
      sourceViewType: "markdown", content: tabs[0].content};
    const old = "OLD_VERSION before the user rewrote the draft and updated the heading.";
    view.messages = [old, old, pin.content, pin.content, pin.content].map((content, i) => ({
      role: "user", content: i === 4 ? "Please rewrite this" : "Question " + i, contextRefs: [{ ...pin, content }],
    }));
    const original = JSON.stringify(view.messages);
    const payload = await view.buildLLMMessages(ctx);
    const text = JSON.stringify(payload);
    for (const word of ["DraftBody0", "OLD_VERSION", "Question 0", "Question 3", "Please rewrite this"]) {
      expect(text.split(word)).toHaveLength(2);
    }
    expect(payload.filter((msg: any) => msg.role === "user")).toHaveLength(5);
    expect(text).toContain("<open_markdown_edit_targets>");
    expect(text.match(/Pinned background context: Writing.md/g)).toHaveLength(5);
    expect(JSON.stringify(view.messages)).toBe(original);
  });

  it.each(["A".repeat(260), "가".repeat(110)])("retains full pins when the visible note is windowed and keeps equal bodies from other files %#", async prefix => {
    const {view} = turn("Explain");
    view.plugin.settings.maxContextLength = 256;
    const tab = { ...tabs[0], content: prefix + "FILE_TAIL" };
    const pin = {type: "file", label: "Writing.md", content: tab.content, filePath: tab.filePath, isPinned: true};
    view.messages[2].contextRefs = [pin, {...pin, filePath: "Elsewhere/Writing.md"}];
    const text = JSON.stringify(await view.buildLLMMessages({...tab, openTabs: [tab]}));
    expect(text.split("FILE_TAIL")).toHaveLength(3);
  });

  it("shares exact PDF pin text and images, preserving separate page revisions and primary crops", async () => {
    const {view} = turn("Discuss this image");
    const pdfPage = {pageNum: 3, text: "PAGE_BODY " + "p".repeat(90), fileHash: "revision-A", imageBase64: "SCAN", isScannedLike: true};
    const tab = {label: "P", filePath: "P.pdf", isVisible: true, isActive: true, viewType: "pdf", pageNum: 3, pdfPage};
    const pin = view.createPinnedPdfRef(tab);
    const crop = {type: "pdf-page", label: "P p.3 (Crop)", content: "CAPTION", pageNum: 3, imageBase64: "FIRST_CROP"};
    view.messages[0].contextRefs = [pin, {...pin, fileHash: "revision-B", imageBase64: "OLD_SCAN_BYTES"}, crop];
    view.messages[2].contextRefs = [pin, crop, {...crop, imageBase64: "SECOND_CROP", content: "OTHER_CAPTION"}];
    const payload = await view.buildLLMMessages({ ...tab, openTabs: [tab] });
    const text = JSON.stringify(payload);
    expect(text.split("PAGE_BODY")).toHaveLength(3);
    for (const image of ["SCAN", "OLD_SCAN_BYTES", "FIRST_CROP", "SECOND_CROP"]) {
      expect(text.split('"' + image + '"')).toHaveLength(2);
    }
    expect(JSON.stringify(payload.at(-1))).toContain("<primary_focus_selection>");
    expect(JSON.stringify(payload.at(-1))).toContain("FIRST_CROP");
  });

  it("retains a distinct capture for the same page number and preserves competing clipping boundaries", async () => {
    const {view} = turn("Explain");
    const current = {pageNum: 3, text: "CURRENT " + "c".repeat(100)};
    const alternate = {pageNum: 3, text: "ALTERNATE " + "a".repeat(80)};
    const tab = {label: "P", filePath: "P.pdf", isVisible: true, isActive: true, viewType: "pdf", pageNum: 3,
      pdfPage: { ...current, windowPages: [current, alternate]}};
    const ctx = { ...tab, openTabs: [tab] };
    const payload = JSON.stringify(await view.buildLLMMessages(ctx));
    expect(payload.split("CURRENT")).toHaveLength(2);
    expect(payload).toContain("ALTERNATE");
    view.plugin.settings.maxContextLength = 200;
    view.messages[2].contextRefs = [{...view.createPinnedPdfRef(tab), imageBase64: "FULL_PAGE_CAPTURE"}];
    const clipped = await view.buildLLMMessages(ctx);
    expect(clipped[0].content).toContain("[Context truncated");
    expect(JSON.stringify(clipped.at(-1))).toContain("FULL_PAGE_CAPTURE");
    expect(JSON.stringify(clipped).split("CURRENT")).toHaveLength(2);
  });

  it("preserves tiny text and repeated image-only focus without serializing missing fields", async () => {
    const {view} = turn("Explain");
    const image = {type: "image", label: "Illustration", imageBase64: "PICTURE_ONLY"};
    const tiny = {type: "text", label: "Value", content: "A"};
    view.messages[0].contextRefs = [image, tiny];
    view.messages[2].contextRefs = [image, tiny];
    const messages = await view.buildLLMMessages({openTabs: []});
    expect(JSON.stringify(messages)).not.toContain("undefined");
    expect(JSON.stringify(messages).split("PICTURE_ONLY")).toHaveLength(2);
    expect(JSON.stringify(messages[1])).not.toContain("Same text");
    expect(JSON.stringify(messages.at(-1))).toContain("primary_focus_selection");
  });

  it("refreshes external pins using the document identity even when another PDF has the same title", async () => {
    const {view} = turn("Explain");
    const tab = {label: "P", sourceIdentity: "document:target", isVisible: true, isActive: true, viewType: "external-pdf",
      pageNum: 3, pdfPage: {pageNum: 3, text: "old"}};
    const pin = view.createPinnedPdfRef(tab);
    const leaves = ["other", "target"].map((docId) => ({view: {
      getDisplayText: () => "P", getState: () => ({docId}),
      getActivePdfContext: vi.fn(() => ({pageNum: 3, text: docId, fileHash: "new"})),
    }}));
    view.app.workspace.getLeavesOfType = () => leaves;
    expect(await view.refreshPinnedContextRef(pin)).toMatchObject({content: "target", fileHash: "new"});
    expect(leaves[0].view.getActivePdfContext).not.toHaveBeenCalled();
    const captured = {...tab, pdfPage: {...tab.pdfPage, text: "captured at send"}};
    expect(await view.materializeContextRefs([pin], [captured])).toMatchObject([{content: "captured at send"}]);
  });

  it("honors the suppressed tab's single eye across capture, lists, links, bodies and chip changes", async () => {
    const {view, ctx} = turn("Explain this");
    const excluded = {type: "file", label: "Writing.md", filePath: tabs[0].filePath, content: tabs[0].content,
      isPinned: true, sourceViewType: "markdown", includeInPrompt: false};
    view.pendingContextRefs = [excluded];
    ctx.fileContent = "[[HiddenLink]]";
    expect(view.getPromptIncludedTabs(ctx)).toEqual([tabs[1]]);
    const captured = view.capturePromptContext(ctx);
    excluded.includeInPrompt = true;
    expect(view.getPromptIncludedTabs(ctx)).toEqual(tabs.slice(0, 2));
    const text = JSON.stringify(await view.buildLLMMessages(captured));
    expect(text).not.toMatch(/Writing|DraftBody0|HiddenLink/);
    expect(view.plugin.readVaultNote).not.toHaveBeenCalled();
    view.pendingContextRefs = [{...excluded, type: "selection", includeInPrompt: false}];
    expect(view.getPromptIncludedTabs(ctx)).toEqual(tabs.slice(0, 2));
  });

  it("leaves an independently disabled crop out of preparation without excluding its page", async () => {
    const {view} = turn("Explain");
    const tab = {label: "P", filePath: "P.pdf", isVisible: true, isActive: true, viewType: "pdf", pageNum: 3,
      pdfPage: {pageNum: 3, text: "LIVE_PDF"}};
    const pin = {...view.createPinnedPdfRef(tab), includeInPrompt: false};
    view.pendingContextRefs = [pin];
    expect(view.getPromptIncludedTabs({openTabs: [tab]})).toEqual([]);
    const crop = {...pin, label: "P p.3 (Crop)", pendingCropBase64: "CROP", content: "Caption"};
    view.pendingContextRefs = [crop];
    expect(view.getPromptIncludedTabs({openTabs: [tab]})).toEqual([tab]);
    expect(await view.materializeContextRefs([crop])).toEqual([]);
  });

  it("does not discard equal attachments from distinct paths, ranges or revisions in the composer", () => {
    const {view} = turn("Explain");
    const orig = {type: "file", label: "Draft", content: "word", filePath: "A/Draft.md"};
    for (const ref of [orig, orig, {...orig, filePath: "B/Draft.md"}, {...orig, fileHash: "new"},
      {...orig, type: "line-range", lineStart: 1}, {...orig, type: "line-range", lineStart: 2}]) {
      view.addContextRef(ref);
    }
    expect(view.pendingContextRefs).toHaveLength(5);
  });
});

describe("durable, interruptible sidebar Send", () => {
  function sender(question = "노트에서 이 확률 분포의 정의를 찾아줘") {
    const {view, fetchContext} = harness();
    const session = {id: "A", title: "untouched", updatedAt: 5, messages: [] as any[]};
    Object.assign(view.plugin, {
      assertActivePluginBundle: vi.fn(), refreshActiveContext: () => ({openTabs: []}),
      sessionData: {activeChatSessionId: session.id, chatSessions: [session]},
      saveSessionData: vi.fn(async () => {}), getAvailableModels: () => ({}),
    });
    Object.assign(view.plugin.settings, {sidechatKnowledgeEnabled: true});
    Object.assign(view, {
      messages: [], pendingContextRefs: [], inputEl: {value: question, style: {}}, inputRevision: 1,
      sendBtn: {setAttribute: vi.fn()}, renderContextChips: vi.fn(), renderMessages: vi.fn(),
      syncSessionControls: vi.fn(), maybeAutoOpenDiff: vi.fn(), loadCursorStyleRules: () => "",
      renderAssistantMessage: vi.fn(), streamAssistantWithContinuation: vi.fn(async (_: any, answer: any) => {
        answer.content = "완료";
        answer.isStreaming = false;
      }),
    });
    notice.mockClear();
    return {view, fetchContext, session, save: view.plugin.saveSessionData, question};
  }

  it.each(["search", "research", "discovery"])("freezes %s before waiting on the plugin bundle", async mode => {
    const {view, fetchContext, question} = sender();
    view.plugin.settings.sidechatKnowledgeMode = mode;
    view.plugin.assertActivePluginBundle = async () => {
      view.plugin.settings.sidechatKnowledgeEnabled = false;
      view.plugin.settings.sidechatKnowledgeMode = mode === "research" ? "search" : "research";
    };
    await view.handleSend();
    expect(fetchContext).toHaveBeenCalledWith(question, expect.objectContaining({knowledgeMode: mode}));
    expect(view.workspaceNotesFor).toHaveBeenCalledWith(question, expect.any(String), question, mode, expect.any(Promise));
    const [messages] = view.streamAssistantWithContinuation.mock.calls[0];
    expect(messages[0].content).toMatch(new RegExp(mode + " mode", "i"));
  });

  it("keeps a captured Off turn private when the next message changes to Discovery", async () => {
    const {view, fetchContext} = sender();
    view.plugin.settings.sidechatKnowledgeEnabled = false;
    view.plugin.assertActivePluginBundle = async () => {
      view.plugin.settings.sidechatKnowledgeEnabled = true;
      view.plugin.settings.sidechatKnowledgeMode = "discovery";
    };
    await view.handleSend();
    expect(fetchContext).not.toHaveBeenCalled();
    expect(view.workspaceNotesFor).not.toHaveBeenCalled();
    const [messages] = view.streamAssistantWithContinuation.mock.calls[0];
    expect(messages[0].content).toContain("Automatic prior-knowledge lookup is off");
    expect(messages[0].content).not.toContain("Discovery mode");
  });

  it.each(["다음 질문", "열린 탭 뭐 있어?"])("leaves the newer draft intact after saving %s", async question => {
    const {view} = sender(question);
    view.plugin.assertActivePluginBundle = async () => { view.inputEl.value = "새 초안"; };
    await view.handleSend();
    expect(view.inputEl.value).toBe("새 초안");
    expect(view.messages[0].content).toBe(question);
  });

  it("recognizes an identical retyped draft and consumes only captured chips", async () => {
    const {view, save, question} = sender();
    const original = {type: "selection", label: "old", content: "original"};
    const next = {type: "selection", label: "next", content: "next"};
    view.pendingContextRefs = [original];
    save.mockImplementationOnce(() => {
      view.inputRevision++;
      view.pendingContextRefs.push(next);
    });
    await view.handleSend();
    expect(view.inputEl.value).toBe(question);
    expect(view.pendingContextRefs).toEqual([next]);
  });

  it("checks the actual commit even when a queued local snapshot still contains the question", async () => {
    const {view, save, question} = sender();
    save.mockResolvedValueOnce({activeChatSessionId: undefined, messages: undefined});
    await view.handleSend();
    expect(view.inputEl.value).toBe(question);
    expect(view.streamAssistantWithContinuation).not.toHaveBeenCalled();
  });

  it.each(["first", "final", "replacement", "last deleted"])("keeps a synced winner separate during %s save", async stage => {
    const {view, save, question} = sender();
    const other = {id: stage === "replacement" ? "A" : "B", title: "synced",
      messages: [{role: "user" as const, id: "remote", timestamp: 2, content: "other transcript"}],
      createdAt: 2, updatedAt: Number.MAX_SAFE_INTEGER};
    const sync = () => {
      view.plugin.sessionData = mergeSessionData(view.plugin.sessionData, {
        chatSessions: stage === "last deleted" ? [] : [other], activeChatSessionId: other.id,
        deletedSessionIds: stage === "replacement" ? [] : ["A"],
      });
    };
    if (stage === "final") {
      save.mockResolvedValueOnce(undefined);
      view.streamAssistantWithContinuation.mockImplementationOnce(async (_: any, m: any) => {
        m.content = "answer in A";
        m.isStreaming = false;
        view.inputEl.value = "next draft";
      });
    }
    save.mockImplementationOnce(sync);
    await view.handleSend();
    expect(view.inputEl.value).toBe(stage === "final" ? "next draft" : question);
    expect(view.streamAssistantWithContinuation).toHaveBeenCalledTimes(stage === "final" ? 1 : 0);
    expect(view.messages.map((m: any) => m.content)).toEqual(stage === "last deleted" ? [] : ["other transcript"]);
    expect(view.plugin.sessionData.activeChatSessionId).toBeTruthy();
    await view.persistCurrentSession();
    expect(JSON.stringify(view.plugin.sessionData)).not.toContain(question);
    expect(notice).toHaveBeenCalledWith(expect.stringMatching(/conversation.*changed/i));
  });

  it("does not write into a synced fallback selected between saves", async () => {
    const {view, save, question, session} = sender();
    view.activateChatSession(session);
    const other = {id: "B", messages: [{role: "assistant", content: "original"}]};
    view.plugin.sessionData = {activeChatSessionId: "B", chatSessions: [other], deletedSessionIds: ["A"]};
    await view.handleSend();
    expect(save).not.toHaveBeenCalled();
    expect(view.streamAssistantWithContinuation).not.toHaveBeenCalled();
    expect(view.messages.map((m: any) => m.content)).toEqual(["original"]);
    expect(view.inputEl.value).toBe(question);
  });

  it.each(["send", "continue", "stream"])("rejects stale %s after an unrelated save accepts a newer revision of the open chat", async stage => {
    const {view, session, save, question, fetchContext} = sender();
    session.messages.push({id:"partial", role:"assistant", turnId:"old", content:"old answer", truncated:true});
    view.plugin.sessionData.chatSessions.push({id:"B", messages:[]});
    view.activateChatSession(session);
    view.runContinuationRounds = vi.fn();
    const peer = {id:"A", createdAt:1, updatedAt:Date.now() + 3600000, revisionId:"peer", title:"peer",
      messages:[{id:"answer", role:"assistant" as const, timestamp:1, turnId:"new", content:"peer answer"}]};
    // Deleting B merges all sessions, including A. The visible A still
    // refers to the old conversation until this view detects that change.
    const mergePeer = async () => {
      save.mockImplementationOnce(() => {
        view.plugin.sessionData = mergeSessionData(view.plugin.sessionData, {chatSessions:[peer]});
      });
      await view.deleteChatSessionById("B");
    };
    if (stage === "stream") {
      view.streamAssistantWithContinuation.mockImplementationOnce(async (_: unknown, answer: any) => {
        await mergePeer();
        answer.content = "late answer";
        view.inputEl.value = "next draft";
      });
      await view.handleSend();
    } else {
      await mergePeer();
      if (stage === "send") await view.handleSend();
      else await view.continueTruncatedMessage(view.messages[0]);
      expect(fetchContext).not.toHaveBeenCalled();
      expect(view.streamAssistantWithContinuation).not.toHaveBeenCalled();
      expect(view.runContinuationRounds).not.toHaveBeenCalled();
    }
    expect(save).toHaveBeenCalledTimes(stage === "stream" ? 2 : 1);
    expect(view.plugin.sessionData.chatSessions[0]).toMatchObject(peer);
    expect(view.messages[0].content).toBe("peer answer");
    expect(view.inputEl.value).toBe(stage === "stream" ? "next draft" : question);
    expect(notice).toHaveBeenCalledWith(expect.stringMatching(/conversation.*changed/i));
  });

  it("does not switch back after a manual activation during the first save", async () => {
    const {view, save, question} = sender();
    save.mockImplementationOnce(() => view.activateChatSession({id: "B", messages: [{role: "assistant", content: "B"}]}));
    await view.handleSend();
    expect(view.inputEl.value).toBe(question);
    expect(view.messages.map((m: any) => m.content)).toEqual(["B"]);
    expect(view.streamAssistantWithContinuation).not.toHaveBeenCalled();
  });

  it("preserves partial output on Stop but excludes its topic from follow-up retrieval", async () => {
    const {view, fetchContext, question} = sender();
    view.streamAssistantWithContinuation.mockImplementationOnce(async (_: any, m: any) => {
      m.content = "incomplete";
      view.request.controller.abort();
      view.request.controller.signal.throwIfAborted();
    });
    await view.handleSend();
    const prior = view.messages[1];
    expect(prior.content).toMatch(/incomplete[\s\S]*Stopped/);
    view.messages.push({role: "user", content: "왜?"}, {role: "assistant", content: "", isStreaming: true});
    const ask = () => view.buildIncuratorProviderContext({openTabs: []}, "왜?");
    await ask();
    expect(fetchContext).toHaveBeenLastCalledWith("왜?", expect.anything());
    prior.content = "❌ A is false. B is correct.";
    prior.truncated = true;
    await ask();
    expect(fetchContext).toHaveBeenLastCalledWith("왜?", expect.anything());
    prior.truncated = false;
    await ask();
    expect(fetchContext).toHaveBeenLastCalledWith(question + "\n\n왜?", expect.anything());
  });

  it("keeps both drafts available if a write fails during a new edit", async () => {
    const {view, save, question} = sender();
    save.mockImplementationOnce(async () => {
      view.inputEl.value = "다음 질문";
      throw new Error("disk full");
    });
    await view.handleSend();
    expect(view.inputEl.value).toBe("다음 질문");
    expect(notice).toHaveBeenCalledWith(expect.stringContaining(question));
    expect(view.messages).toEqual([]);
  });

  it("does not consume input or call the model when the active session has disappeared", async () => {
    const {view, save, question} = sender();
    view.plugin.sessionData.chatSessions = [];
    await view.handleSend();
    expect(save).not.toHaveBeenCalled();
    expect(view.inputEl.value).toBe(question);
    expect(view.messages).toEqual([]);
    expect(view.streamAssistantWithContinuation).not.toHaveBeenCalled();
  });

  it("leaves the next chat alone after a failed in-flight start", async () => {
    const {view, save} = sender();
    save.mockImplementationOnce(async () => {
      view.activateChatSession({id: "B", messages: [{role: "assistant", content: "other"}]});
      view.inputEl.value = "다음 질문";
      throw new Error("disk full");
    });
    await view.handleSend();
    expect(view.inputEl.value).toBe("다음 질문");
    expect(view.messages).toHaveLength(1);
    expect(view.messages[0].content).toBe("other");
    expect(view.failedStart).toBeUndefined();
    expect(view.streamAssistantWithContinuation).not.toHaveBeenCalled();
  });

  it.each(["노트에서 분포를 찾아줘", "열린 탭 뭐 있어?"])("retries an interrupted initial save once for %s", async question => {
    const {view, save, session} = sender(question);
    const chip = {type: "selection", label: "selection", content: "original"};
    const list = question.startsWith("열린");
    if (!list) view.pendingContextRefs = [chip];
    let attempt: string | undefined;
    save.mockImplementationOnce(() => {
      attempt = session.messages[0].id;
      throw new Error("disk full");
    });
    await view.handleSend();
    expect(view.inputEl.value).toBe(question);
    if (!list) expect(view.pendingContextRefs).toEqual([chip]);
    expect(view.streamAssistantWithContinuation).not.toHaveBeenCalled();
    expect(view.messages).toHaveLength(0);
    expect(session.messages).toHaveLength(0);
    expect(session.updatedAt).toBe(5);
    expect(notice).toHaveBeenCalledWith(expect.stringContaining("disk full"));
    await view.handleSend();
    expect(view.inputEl.value).toBe("");
    expect(session.messages.map(m => m.role)).toEqual(["user", "assistant"]);
    expect(session.messages[0].id).toBe(attempt);
    expect(view.streamAssistantWithContinuation).toHaveBeenCalledTimes(list ? 0 : 1);
  });

  it("saves the exact turn witness before launch and preserves a finished answer on final save failure", async () => {
    const {view, save, session} = sender();
    const saved: any[][] = [];
    const auto = {type: "file", label: "Auto.md", filePath: "Auto.md", sourceViewType: "auto", content: "note"};
    view.buildAutoContextRefs = () => [{...auto}];
    save.mockImplementation(async () => {
      saved.push(session.messages);
      if (saved.length === 2) throw new Error("disk full");
    });
    await view.handleSend();
    expect(saved.map(items => items.length)).toEqual([2, 2]);
    expect(saved[0][1]).toMatchObject({role:"assistant", id:view.messages[1].id,
      turnId:expect.any(String), content:"", isStreaming:false});
    expect(saved[0][1].turnId).toBe(saved[1][1].turnId);
    expect(view.messages[1]).toMatchObject({content: "완료", isStreaming: false});
    expect(view.request).toBeUndefined();
    expect(view.isGenerating).toBe(false);
    expect(notice).toHaveBeenCalledWith(expect.stringContaining("disk full"));
  });

  it("stops cleanly on a materialized attachment save error before calling the model", async () => {
    const {view, save, session} = sender();
    view.pendingContextRefs = [{type: "selection", label: "selection", content: "original"}];
    save.mockResolvedValueOnce(undefined).mockRejectedValueOnce(new Error("disk full"));
    await view.handleSend();
    expect(view.streamAssistantWithContinuation).not.toHaveBeenCalled();
    expect(session.messages[1]).toMatchObject({content: expect.stringContaining("disk full"), isStreaming: false});
    expect(view.isGenerating).toBe(false);
    expect(view.request).toBeUndefined();
  });

  it("cancels a pending Knowledge command immediately and rejects late ownership", async () => {
    const {view} = sender();
    const late = deferred<any>();
    const started = deferred<AbortSignal>();
    const backend = vi.fn<(args: string[], stdin?: string, signal?: AbortSignal, diagnostic?: unknown) => Promise<any>>()
      .mockImplementationOnce(async (_args, _stdin, signal) => {
        started.resolve(signal!);
        return late.promise;
      }).mockResolvedValueOnce({ok: true, trace_id: "fresh", items: []});
    const client = new IncuratorClient(view.plugin.settings, "0.87.0", async (...args) =>
      args[0][1] === "version" ? {build: {backend_version: "0.87.0"}} : backend(...args));
    view.getIncuratorClient = () => client;
    const send = view.handleSend();
    const signal = await started.promise;
    await view.handleSend();
    expect(signal?.aborted).toBe(true);
    await send;
    expect(view.streamAssistantWithContinuation).not.toHaveBeenCalled();
    expect(view.messages[1]).toMatchObject({isStreaming: false, content: expect.stringMatching(/stopped/i)});
    expect(view.lastLookup).toBeUndefined();
    view.inputEl.value = "노트에서 Gaussian Splatting을 찾아줘";
    await view.handleSend();
    late.resolve({ok: true, trace_id: "late", items: []});
    await new Promise(resolve => setTimeout(resolve, 0));
    expect(view.lastLookup.result.trace_id).toBe("fresh");
    expect(view.streamAssistantWithContinuation).toHaveBeenCalledOnce();
  });
});

it("distinguishes a previously supplied report from a fresh selection or a fabricated ID", async () => {
  const {view, fetchContext} = harness();
  const previous = {role: "assistant", content: "", isStreaming: true};
  const question = "노트 전체의 주제를 정리해줘";
  view.messages = [{role: "user", content: question}, previous];
  const pack = {ok: true, route: "global", items: ["REP-12345678", "SYN-abcdef12", "REP-33333333"].map(
    record_id => ({kind: "community_report", record_id, detail: "FIRST_DETAIL"}))};
  fetchContext.mockResolvedValueOnce(pack as any);
  const ask = (q: string) => view.buildIncuratorProviderContext({}, q, [], true);
  await ask(question);
  previous.isStreaming = false;
  previous.content = "<thinking>REP-33333333</thinking> REP-12345678, SYN-abcdef123 and REP-88888888.";
  view.messages.push({role: "user", content: "그 근거는?"}, {role: "assistant", content: ""});
  fetchContext.mockResolvedValue({ok: true, items: []} as any);
  const followup = await ask("그 근거는?");
  expect(followup).toContain("previously_supplied_ids: REP-12345678");
  expect(followup).not.toMatch(/FIRST_DETAIL|33333333|88888888|abcdef12/);
  expect(await ask("새 이론은?")).not.toContain("previously_supplied_ids");
  view.contextWorkspacePath = () => "Other";
  expect(await ask("왜?")).not.toContain("previously_supplied_ids");
  view.contextWorkspacePath = () => "/vault/01_Workspaces/Lab";
  view.messages[1] = {...previous};
  expect(await ask("왜?")).not.toContain("previously_supplied_ids");
});

it("leaves note headings and aliases to Obsidian even when they look like PDF destinations", () => {
  const { view } = harness();
  view.app.metadataCache = {
    getFirstLinkpathDest: (path: string) => path === "노트" ? {extension: "md"} : null,
  };
  const anchor = (href: string, textContent: string) => ({
    getAttribute: (key: string) => key === "data-href" ? href : null,
    classList: { contains: (cls: string) => cls === "internal-link" },
    addClass: vi.fn(), addEventListener: vi.fn(), textContent, dataset: {},
  });
  const links = [
    anchor("노트#Heading", "Alias §19.2–19.4"), anchor("노트", "Alias §44"),
    anchor("노트#P11. Heading", "P11"), anchor("노트#^abc", "Block"),
    anchor("paper.pdf#page=41", "p.41"), anchor("#section=12", "§12"),
  ];
  view.attachAssistantAnswerLinkNavigation({querySelectorAll: () => links});
  expect(links.map(link => link.addEventListener.mock.calls.length)).toEqual([0, 0, 0, 1, 1, 1]);
});
