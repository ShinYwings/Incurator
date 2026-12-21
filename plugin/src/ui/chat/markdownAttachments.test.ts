import { describe, expect, it, vi } from "vitest";

vi.mock("obsidian", () => ({
  ItemView: class {}, MarkdownView: class {}, Modal: class {}, SuggestModal: class {},
  FuzzySuggestModal: class {}, Plugin: class {}, PluginSettingTab: class {}, TFile: class {},
  Component: class {}, MarkdownRenderChild: class {}, Notice: class {}, setIcon: vi.fn(),
}));
vi.mock("../externalPdfView", () => ({ ExternalPdfView: class {}, EXTERNAL_PDF_VIEW_TYPE: "external-pdf" }));
vi.mock("../diffViewer", () => ({ DiffViewer: class {} }));
vi.mock("../externalPdfRegistry", () => ({ registerExternalPdf: vi.fn() }));

import { TFile } from "obsidian";
import { ChatSidebarView } from "./ChatSidebarView";
import { DEFAULT_SETTINGS } from "../../types";

const draft = "# Introduction\n" + "draft ".repeat(11000) + "\n## AuroraIndex\nUNSAVED_RESULT";

// Observe the body at every save, including the two before materialization.
// No provider or real vault writes are needed to exercise the Send boundary.
function composer(extension = "MD") {
  const file = Object.assign(new TFile(), {
    name: "Draft." + extension, path: "Lab/Draft." + extension, extension,
    type: "text/plain", text: async () => draft,
  });
  const saved: string[] = [];
  const view: any = Object.create(ChatSidebarView.prototype);
  Object.assign(view, {
    app: {
      workspace: { getLeavesOfType: () => [{ view: { file, editor: { getValue: () => draft } } }] },
      vault: { getAbstractFileByPath: () => file, read: async () => "STALE", cachedRead: async () => "STALE" },
    },
    plugin: {
      settings: { ...DEFAULT_SETTINGS, maxContextLength: 4096 }, getAvailableModels: () => ({}),
      assertActivePluginBundle: vi.fn(), refreshActiveContext: () => ({openTabs: []}),
    },
    messages: [], pendingContextRefs: [], inputEl: { value: "Explain AuroraIndex", style: {} },
    sendBtn: { setAttribute: vi.fn() }, renderMessages: vi.fn(), setPrepareStatus: vi.fn(),
    buildLLMMessages: vi.fn(), streamAssistantWithContinuation: vi.fn(), maybeAutoOpenDiff: vi.fn(),
    persistCurrentSession: () => saved.push(view.messages[0].contextRefs[0].content),
  });
  return {view, file, saved};
}

describe("Markdown attachment snapshots", () => {
  it.each(["attachNativeFile", "attachVaultFile"])("chooses a distant passage before the first save via %s", async method => {
    const {view, file, saved} = composer();
    await view[method](file);
    expect(view.pendingContextRefs[0].content.length).toBe(draft.length);
    await view.handleSend();
    expect(view.streamAssistantWithContinuation).toHaveBeenCalledOnce();
    expect(view.pendingContextRefs).toHaveLength(0);
    for (const body of saved) {
      expect(body.length).toBeLessThanOrEqual(50000);
      expect(body).toContain("UNSAVED_RESULT");
    }
  });

  it("refreshes an enabled hidden pin from the editor without changing the composer snapshot", async () => {
    const {view, file, saved} = composer();
    const pin = await view.createPinnedFileRef(file, "markdown");
    view.addContextRef(pin);
    // The open hidden editor changed while the pin was on the shelf.
    view.app.workspace.getLeavesOfType = () => [
      { view: { file, editor: { getValue: () => draft.replace("UNSAVED_RESULT", "REFRESHED_RESULT") } } },
    ];
    await view.handleSend();
    expect(view.streamAssistantWithContinuation).toHaveBeenCalledOnce();
    expect(pin.content).toBe(draft);
    expect(view.pendingContextRefs[0]).toBe(pin);
    expect(saved[0]).toContain("UNSAVED_RESULT");
    expect(saved.at(-1)).toContain("REFRESHED_RESULT");
    for (const body of saved) expect(body.length).toBeLessThanOrEqual(4096);
    const captured = [{viewType:"markdown", filePath:file.path, content:draft.replace("UNSAVED_RESULT", "AT_SEND")}];
    const [ref] = await view.materializeContextRefs([pin], captured);
    expect(ref.content).toContain("AT_SEND");
    expect(ref.content.length).toBeLessThanOrEqual(4096);
  });

  it("retains the existing prefix cap on other file types", async () => {
    const {view, file} = composer("txt");
    await view.attachNativeFile(file);
    expect(view.pendingContextRefs[0].content).toBe(draft.slice(0, 50000));
  });
});
