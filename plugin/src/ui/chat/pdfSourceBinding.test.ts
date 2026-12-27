import { describe, expect, it, vi } from "vitest";

vi.mock("obsidian", () => ({
  ItemView: class {}, MarkdownView: class {}, Modal: class {}, SuggestModal: class {},
  FuzzySuggestModal: class {}, Plugin: class {}, PluginSettingTab: class {}, TFile: class {},
  Component: class {}, MarkdownRenderChild: class {}, Notice: class {}, setIcon: vi.fn(),
}));
vi.mock("../externalPdfView", () => ({ ExternalPdfView: class {}, EXTERNAL_PDF_VIEW_TYPE: "external-pdf" }));
vi.mock("../diffViewer", () => ({ DiffViewer: class {} }));
vi.mock("../externalPdfRegistry", () => ({ registerExternalPdf: vi.fn() }));

import { ChatSidebarView } from "./ChatSidebarView";
import { DEFAULT_SETTINGS } from "../../types";

const crop = {
  type: "pdf-page", label: "Paper (Crop)", filePath: "a/Paper.pdf", pageNum: 7,
  content: "See p. 17", isPinned: true,
};

function tab(id: string) {
  return {
    label: "Paper", filePath: id + "/Paper.pdf", viewType: "external-pdf",
    sourceIdentity: "document:" + id, isActive: true, isVisible: true, pageNum: 7,
    pdfPage: { documentId: id, pageNum: 7, pageCount: 23, text: "page seven" },
  };
}

// Exercise message assembly and the real cross-reference resolver. The backend
// and the viewer have deliberately different markers for the same page number.
function sidebar(question = "이 내용이 무슨 뜻이야?") {
  const getPdfContext = vi.fn(async (args: any) => ({
    totalPages: 23, outline: [],
    pages: [{ pageNum: args.pageNum, text: args.filePath === "/vault/a/Paper.pdf" ? "PAGE_A" : "FOREIGN" }],
  }));
  const client = { available: true, getPdfContext };
  const viewer = {
    getDocumentId: () => "b",
    fetchPage: vi.fn(async (pageNum: number) => ({ pageNum, text: "VIEWER_B" })),
  };
  const view: any = Object.create(ChatSidebarView.prototype);
  Object.assign(view, {
    app: {
      vault: { adapter: { basePath: "/vault" } },
      workspace: { getActiveViewOfType: () => viewer, getLeavesOfType: () => [{ view: viewer }] },
    },
    plugin: {
      settings: { ...DEFAULT_SETTINGS, sidechatKnowledgeEnabled: false }, getAvailableModels: () => ({}),
      fetchActivePdfPage: vi.fn(async () => "VIEWER_B"), readVaultNote: vi.fn(),
      sessionData: { chatSessions: [] }, assertActivePluginBundle: vi.fn(),
    },
    getIncuratorClient: () => client, incuratorStatusByPath: new Map(), loadCursorStyleRules: () => "",
    activeContextIncludedKeys: new Set(), activeContextExcludedKeys: new Set(), pendingContextRefs: [],
    messages: [{ role: "user", content: question }],
    contextWorkspacePath: () => "/vault", setPrepareStatus: vi.fn(), logContextTiming: vi.fn(),
  });
  return { view, client, viewer, getPdfContext };
}

describe("sidebar document-bound evidence", () => {
  it("keeps a pinned PDF keyboard selection as a primary snippet after a refresh", async () => {
    const { view } = sidebar();
    const active = tab("a");
    const ref = { ...crop, label: "Selected Text", openTabKey: view.getOpenTabKey(active) };
    const [saved] = await view.materializeContextRefs([ref], [active]);
    expect(saved.content).toBe("See p. 17");
    view.messages[0].contextRefs = [saved];
    const text = JSON.stringify(await view.buildLLMMessages({ ...active, openTabs: [active] }));
    expect(text).toContain("Primary user-selected context: Selected Text");
    expect(text).toContain("PAGE_A");
  });

  it("keeps old capture text without rereading it against an excluded active PDF", async () => {
    const { view, getPdfContext } = sidebar("다른 주제로 넘어가자. 한국어 문법을 알려줘.");
    const active = tab("b");
    view.activeContextExcludedKeys.add(view.getOpenTabKey(active));
    view.messages.unshift({ role: "user", content: "설명", contextRefs: [crop] }, { role: "assistant", content: "답" });
    const text = JSON.stringify(await view.buildLLMMessages({ ...active, openTabs: [active] }));
    expect(text).toContain("See p. 17");
    expect(text).not.toContain("VIEWER_B");
    expect(view.plugin.fetchActivePdfPage).not.toHaveBeenCalled();
    expect(getPdfContext).not.toHaveBeenCalled();
  });

  it("uses the current pinned crop's own native path, even after opening another PDF", async () => {
    const { view, getPdfContext } = sidebar("p. 17을 설명해줘");
    const active = tab("b");
    view.messages[0].contextRefs = [crop];
    const text = JSON.stringify(await view.buildLLMMessages({ ...active, openTabs: [active] }));
    expect(text).toContain("PAGE_A");
    expect(text).not.toMatch(/FOREIGN|VIEWER_B/);
    expect(getPdfContext.mock.calls.every(([args]) => args.filePath === "/vault/a/Paper.pdf")).toBe(true);
  });

  it("does not send an unrelated plain-text attachment to the PDF reader", async () => {
    const { view } = sidebar();
    view.messages[0].contextRefs = [{ type: "text", label: "paste", content: crop.content }];
    const text = JSON.stringify(await view.buildLLMMessages({ openTabs: [] }));
    expect(text).toContain("See p. 17");
    expect(view.plugin.fetchActivePdfPage).not.toHaveBeenCalled();
  });

  it("does not reopen a known replacement file through a crop's old path", async () => {
    const { view, getPdfContext } = sidebar();
    const active = tab("a");
    Object.assign(active.pdfPage, { fileHash: "new" });
    view.messages[0].contextRefs = [{ ...crop, fileHash: "old" }];
    const text = JSON.stringify(await view.buildLLMMessages({ ...active, openTabs: [active] }));
    expect(text).toContain("See p. 17");
    expect(text).not.toMatch(/PAGE_A|VIEWER_B/);
    expect(getPdfContext).not.toHaveBeenCalled();
  });

  it("refreshes native references beyond the rendered pages without caching a replaced file", async () => {
    const { view, getPdfContext } = sidebar("참고문헌 알려줘");
    const active = { ...tab("a"), viewType: "pdf", pdfPage: { pageNum: 7, pageCount: 7, text: "seven" } };
    let author = "FIRST_AUTHOR";
    getPdfContext.mockImplementation(async ({ pageNum }) => ({
      totalPages: 11, outline: [],
      pages: [{ pageNum, text: pageNum === 11 ? "References\n[1] " + author + ". Paper. 2026." : "body" }],
    }));
    const messages = () => view.buildLLMMessages({ ...active, openTabs: [active] });
    expect(JSON.stringify(await messages())).toContain("FIRST_AUTHOR");
    author = "REVISED_AUTHOR";
    expect(JSON.stringify(await messages())).toContain("REVISED_AUTHOR");
    expect(getPdfContext.mock.calls.every(([args]) => args.filePath === "/vault/a/Paper.pdf")).toBe(true);
  });

  it("reuses the registered external document's complete bibliography until reload", async () => {
    const { view, getPdfContext } = sidebar("참고문헌 알려줘");
    const active = tab("registered-paper");
    getPdfContext.mockImplementation(async ({ pageNum }) => ({
      totalPages: 23, outline: [],
      pages: [{ pageNum, text: pageNum === 23 ? "References\n[1] AUTHOR. Paper. 2026." : "body" }],
    }));
    const messages = () => view.buildLLMMessages({ ...active, openTabs: [active] });
    expect(JSON.stringify(await messages())).toContain("AUTHOR");
    getPdfContext.mockClear();
    expect(JSON.stringify(await messages())).toContain("AUTHOR");
    expect(getPdfContext).not.toHaveBeenCalled();
  });

  it("uses an included PDF selection as a locator without reading arbitrary pasted text", async () => {
    const { view } = sidebar();
    const active = { ...tab("a"), selectedText: "See p. 17" };
    const text = JSON.stringify(await view.buildLLMMessages({ ...active, openTabs: [active] }));
    expect(text).toContain("PAGE_A");
  });

  it.each(["a", "b", "changed"])("offline page fallback checks the captured viewer before and after fetch (%s)", async (live) => {
    const { view, client, viewer } = sidebar("See p. 17");
    client.available = false;
    const active = tab("a");
    let id = live === "changed" ? "a" : live;
    viewer.getDocumentId = () => id;
    viewer.fetchPage.mockImplementation(async pageNum => {
      if (live === "changed") id = "b";
      return { pageNum, text: id === "a" ? "VIEWER_A" : "VIEWER_B" };
    });
    const text = JSON.stringify(await view.buildLLMMessages({ ...active, openTabs: [active] }));
    expect(text).not.toContain("VIEWER_B");
    if (live === "a") expect(text).toContain("VIEWER_A");
    if (live === "b") expect(viewer.fetchPage).not.toHaveBeenCalled();
  });

  it.each([true, false])("binds all streaming rounds to the PDF included at Send (%s)", async included => {
    const { view } = sidebar();
    const active = tab("a");
    if (!included) view.activeContextExcludedKeys.add(view.getOpenTabKey(active));
    const streamChat = vi.fn(async (_messages: unknown, onChunk: any, _opts: any) => {
      onChunk({ text: "text", truncated: streamChat.mock.calls.length === 1 });
    });
    Object.assign(view.plugin, {
      refreshActiveContext: () => ({ ...active, openTabs: [active] }),
      llmClient: { streamChat },
    });
    Object.assign(view, {
      messages: [], inputEl: { value: "explain", style: {} }, sendBtn: { setAttribute: vi.fn() },
      renderMessages: vi.fn(), renderAssistantMessage: vi.fn(), persistCurrentSession: vi.fn(),
      maybeAutoOpenDiff: vi.fn(),
    });
    await view.handleSend();
    expect(streamChat).toHaveBeenCalledTimes(2);
    for (const [, , opts] of streamChat.mock.calls) {
      expect(opts?.expectedLocalPdfDocumentId).toBe(included ? "a" : null);
    }
  });

  it("cannot add a newly opened PDF when manually continuing an earlier answer", async () => {
    const { view, getPdfContext } = sidebar("See p. 17");
    const active = tab("b");
    const streamChat = vi.fn(async (..._args: unknown[]) => "");
    const assistant = { role: "assistant", content: "cut off", truncated: true };
    view.messages[0].contextRefs = [{ ...crop, sourceViewType: "auto", content: "" }];
    view.messages.push(assistant);
    Object.assign(view.plugin, {
      refreshActiveContext: () => ({ ...active, openTabs: [active] }), llmClient: { streamChat },
    });
    Object.assign(view, {
      sendBtn: { setAttribute: vi.fn() }, renderMessages: vi.fn(),
      maybeAutoOpenDiff: vi.fn(), persistCurrentSession: vi.fn(),
    });
    await view.continueTruncatedMessage(assistant);
    expect(getPdfContext).not.toHaveBeenCalled();
    expect(streamChat.mock.calls[0][2]).toMatchObject({ expectedLocalPdfDocumentId: null });
    expect(JSON.stringify(streamChat.mock.calls[0][0])).not.toContain("b/Paper.pdf");
  });
});
