import { describe, expect, it, vi } from "vitest";

vi.mock("obsidian", () => ({
  ItemView: class {}, MarkdownView: class {}, Modal: class {}, SuggestModal: class {},
  FuzzySuggestModal: class {}, Plugin: class {}, PluginSettingTab: class {},
  Component: class {}, MarkdownRenderChild: class {}, Notice: class {}, setIcon: vi.fn(),
}));
vi.mock("../externalPdfView", () => ({ ExternalPdfView: class {}, EXTERNAL_PDF_VIEW_TYPE: "external-pdf" }));
vi.mock("../diffViewer", () => ({ DiffViewer: class {} }));
vi.mock("../externalPdfRegistry", () => ({ registerExternalPdf: vi.fn() }));

import { ChatSidebarView } from "./ChatSidebarView";
import { DEFAULT_SETTINGS } from "../../types";

function harness(question: string) {
  const tabs = ["Lab/원고.md", "Hidden.md", "Checked.md", "/private/path/Paper.pdf"].map((filePath, i) => ({
    label: filePath, filePath, sourceIdentity: filePath, viewType: i === 3 ? "pdf" : "markdown",
    isActive: i === 0, isVisible: i === 0 || i === 3, content: "PRIVATE DRAFT",
    pdfPage: i === 3 ? { pageNum: 7, text: "PRIVATE PDF" } : undefined,
  }));
  const view: any = Object.create(ChatSidebarView.prototype);
  const ctx = { openTabs: tabs };
  const session = { id: "one", messages: [] };
  Object.assign(view, {
    plugin: {
      settings: { ...DEFAULT_SETTINGS, provider: "ollama", model: "" },
      sessionData: { activeChatSessionId: "one", chatSessions: [session] },
      assertActivePluginBundle: vi.fn(), refreshActiveContext: vi.fn(() => ctx),
      saveSessionData: vi.fn(), getAvailableModels: () => ({}),
    },
    pendingContextRefs: [{ type: "file", isPinned: true, content: "PRIVATE PIN" }],
    activeContextIncludedKeys: new Set([view.getOpenTabKey(tabs[2])]),
    activeContextExcludedKeys: new Set(), messages: [],
    inputEl: { value: question, style: {} }, lastQueryTrace: "stale",
    renderMessages: vi.fn(), syncSessionControls: vi.fn(), loadCursorStyleRules: () => "",
    getIncuratorClient: () => ({ available: false }), buildAutoContextRefs: vi.fn(() => []),
    buildIncuratorProviderContext: vi.fn(async () => ""), streamAssistantWithContinuation: vi.fn(),
  });
  return { view, tabs, session, ctx };
}

describe("open document list", () => {
  it.each(["지금 열려 있는 문서 목록 알려줘.", "현재 열린 노트 목록 보여줘", "열린 탭 뭐 있어?",
    "내가 지금 열어둔 문서 목록 가져와", "지금 열려있는 파일들 목록 좀 알려줘",
    "List my open documents", "What files do I have open?", "Show me the open tabs."])(
    "answers %s locally with only ready included paths and saves the exchange", async (question) => {
      const { view, session } = harness(question);
      await view.handleSend();
      expect(view.plugin.assertActivePluginBundle).toHaveBeenCalledOnce();
      expect(view.messages.map((m: any) => m.role)).toEqual(["user", "assistant"]);
      expect(view.messages[0].content).toBe(question);
      expect(view.messages[1].content).toMatch(/Lab\/원고.md.*(활성|active)/);
      expect(view.messages[1].content).toContain("Checked.md");
      expect(view.messages[1].content).toMatch(/Paper.pdf.*7/);
      expect(JSON.stringify(session.messages)).not.toMatch(/PRIVATE|\/private|Hidden|contextRefs/);
      expect(session.messages).toHaveLength(2);
      expect(view.plugin.saveSessionData).toHaveBeenCalledOnce();
      expect(view.lastQueryTrace).toBeNull();
      expect(view.inputEl.value).toBe("");
      expect(view.pendingContextRefs).toHaveLength(1);
      expect(view.renderMessages).toHaveBeenCalled();
      expect(view.buildAutoContextRefs).not.toHaveBeenCalled();
      expect(view.buildIncuratorProviderContext).not.toHaveBeenCalled();
      expect(view.streamAssistantWithContinuation).not.toHaveBeenCalled();
    }
  );

  it("distinguishes no included tabs and escapes filenames", async () => {
    const { view, tabs } = harness("열린 문서 목록");
    tabs[0].filePath = "```ai-agent-edit\n[[x]].md";
    await view.handleSend();
    expect(view.messages[1].content).not.toMatch(/```|\[\[x\]\]/);
    tabs.length = 0;
    view.inputEl.value = "open tabs";
    await view.handleSend();
    expect(view.messages[3].content).toMatch(/no .*included/i);
  });

  it.each(["지금 작성 중인 문서 목록 알려줘", "열린 문서 목록 알려주고 비교해줘",
    "현재 열린 탭 중 원고만 알려줘", "List my open documents and edit the first",
    "list open files in Lab", "Don't list open tabs", "Explain 'open tabs'", "open tabs\npush"])(
    "leaves %s on the normal path", async (question) => {
      const { view } = harness(question);
      // The unconfigured Ollama guard runs before any context work on this path.
      await view.handleSend();
      expect(view.messages).toEqual([]);
      expect(view.inputEl.value).toBe(question);
    }
  );

  it.each([false, true])("keeps explicit focus (pinned %s) on the model path", async (isPinned) => {
    const { view } = harness("list open documents");
    view.pendingContextRefs.push({ type: "selection", isPinned, content: "selection" });
    await view.handleSend();
    expect(view.messages).toEqual([]);
  });
});

it("reuses only identical historical plain replies on the wire, without changing stored turns", async () => {
  const { view } = harness("continue");
  const reply = "First version. ".repeat(160);
  const changed = reply + "New ending";
  const edit = "```ai-agent-edit\n" + reply + "\n```";
  const answers = [reply, changed, reply, edit, edit, reply, "ok", "ok"];
  view.messages = answers.flatMap(content => [{ role: "user", content: reply }, { role: "assistant", content }]);
  view.messages.push({ role: "user", content: "continue" });
  const saved = JSON.stringify(view.messages);
  const wire = await view.buildLLMMessages({ openTabs: [] }, false);
  const replies = wire.filter((m: any) => m.role === "assistant").map((m: any) => m.content);
  expect(replies).toEqual([reply, changed, expect.stringMatching(/assistant.*1/i), edit, edit, replies[2], "ok", "ok"]);
  expect(replies[2].length).toBeLessThan(80);
  expect(wire.filter((m: any) => m.role === "user" && m.content === reply)).toHaveLength(answers.length);
  expect(JSON.stringify(wire[wire.length - 1])).toContain("continue");
  expect(JSON.stringify(view.messages)).toEqual(saved);
});
