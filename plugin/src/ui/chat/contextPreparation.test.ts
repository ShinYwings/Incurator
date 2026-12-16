import { describe, expect, it, vi } from "vitest";

vi.mock("obsidian", () => ({
  ItemView: class {}, WorkspaceLeaf: class {}, MarkdownView: class {},
  Modal: class {}, SuggestModal: class {}, FuzzySuggestModal: class {},
  TFile: class {}, FileSystemAdapter: class {}, Plugin: class {},
  PluginSettingTab: class {}, Component: class {}, MarkdownRenderChild: class {},
  Notice: class {}, Menu: class {}, Setting: class {},
  setIcon: vi.fn(), moment: (value: string) => ({ format: () => value }),
}));
vi.mock("../externalPdfView", () => ({
  ExternalPdfView: class {}, EXTERNAL_PDF_VIEW_TYPE: "external-pdf", EXTERNAL_PDF_CONTEXT_EVENT: "pdf-context",
}));
vi.mock("../diffViewer", () => ({ DiffViewer: class {} }));
vi.mock("../externalPdfRegistry", () => ({ registerExternalPdf: vi.fn() }));
vi.mock("../../context/pdfReferenceContext", () => ({ resolveSelectionReferencesBlockAsync: vi.fn(async () => "explicit reference") }));

import { ChatSidebarView } from "./ChatSidebarView";
import { DEFAULT_SETTINGS } from "../../types";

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

describe("sidechat preparation scheduling", () => {
  it("skips automatic knowledge when off but retains explicit PDF references", async () => {
    const { view, fetchContext } = harness([{ label: "paper", isActive: true, viewType: "pdf", pdfPage: { text: "visible", pageNum: 1 } }]);
    const text = await view.buildIncuratorProviderContext({}, "Explain equation 4", undefined, false);
    expect(fetchContext).not.toHaveBeenCalled();
    expect(view.workspaceNotesFor).not.toHaveBeenCalled();
    expect(text).toContain("explicit reference");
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
    expect(view.workspaceNotesFor).toHaveBeenCalledWith("Explain geometry", "01_Workspaces/Original");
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
    await expect(pending).resolves.toContain("explicit reference");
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
    expect(text).not.toMatch(/Hidden|DraftBody2|private-state|edit_review_loop|workspace_notes/);
    expect(text.length).toBeLessThan(3500);
    expect(view.messages[1].content).toContain("private-state");
    expect(fetchContext).not.toHaveBeenCalled();
  });

  it("omits interrupted reasoning without deleting literal tags from code examples", async () => {
    const {view, ctx} = turn("Show the example again");
    view.messages[1].content = "Example `<think>inline</think>`\n```xml\n<thinking>literal</thinking>\n```\n<think>interrupted";
    const text = JSON.stringify(await view.buildLLMMessages(ctx));
    expect(text).toContain("<think>inline</think>");
    expect(text).toContain("<thinking>literal</thinking>");
    expect(text).not.toContain("interrupted");
  });

  it("keeps the live Markdown as an edit target once for Korean edits", async () => {
    const {view, ctx} = turn("이 문장을 고쳐줘");
    const text = JSON.stringify(await view.buildLLMMessages(ctx));
    expect(text).toContain("<edit_review_loop>");
    expect(text).toContain("<open_markdown_edit_targets>");
    expect(text).toContain("<<<< SEARCH");
    expect(text.split("DraftBody1")).toHaveLength(2);
  });

  it.each(["Remove all links in this note", "Delete every image from this Markdown file",
    "Convert all Markdown image links to HTML.", "모든 이미지 링크를 상대 경로로 변환해줘",
    "노트의 모든 링크 지워줘", "Could you please delete these links?"])("keeps bulk edit instructions for %s", async (request) => {
    const {view, ctx} = turn(request);
    view.messages[2].contextRefs = [{type:"line-range", label:"Lines", filePath:"Lab/Writing.md", lineStart:1, lineEnd:1, content:"Link"}];
    const text = JSON.stringify(await view.buildLLMMessages(ctx));
    expect(text).toContain("<edit_review_loop>");
    expect(text).toContain("every match");
  });

  it.each(["Why does the Jacobian change sign?", "How does the algorithm fix this error?",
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
    const parts = view.buildActiveContextParts({ ...ctx, openTabs: [tab] }, true);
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
    const text = view.buildActiveContextParts({ ...ctx, openTabs: [tab] }, true)[0].text;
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
    const parts = view.buildActiveContextParts({ ...ctx, openTabs: [tab] }, false);
    expect(parts[0].text).toContain(selectedText);
    const pdf = { ...tab, viewType: "pdf", filePath: "Paper.pdf", pdfPage: { pageNum: 1, text: tab.content } };
    expect(view.buildActiveContextParts({ ...ctx, openTabs: [pdf] }, false)[0].text).toContain(selectedText);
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
});
