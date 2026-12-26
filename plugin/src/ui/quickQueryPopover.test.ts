import { readFileSync } from "fs";
import { join } from "path";
import { fileURLToPath } from "url";
import { describe, it, expect, vi } from "vitest";
import type { LLMMessage, StreamChunk } from "../types";
import {
  buildQuickQueryMessages,
  QuickQueryPopover,
  computeFloatingPosition,
  stripThinkingForDisplay,
} from "./quickQueryPopover";
import { buildQuickQueryMessages as buildTurn } from "../context/quickQueryContext";
import { POPOVER_PROFILE } from "../context/promptRegistry";
import {
  isEphemeralToolPolicy,
  shouldInjectMcpTools,
} from "../agent/llm/messageUtils";

const dir = fileURLToPath(new URL(".", import.meta.url));
const source = readFileSync(join(dir, "quickQueryPopover.ts"), "utf8");

describe("quick query: explicit whole Markdown", () => {
  function setup(text: string, onRead?: () => void) {
    const calls: Array<{messages: LLMMessage[]; policy: string; signal: AbortSignal}> = [];
    const streamChat = vi.fn(async (messages: LLMMessage[], emit: (chunk: StreamChunk) => void,
      options: {toolPolicy: string; signal: AbortSignal}) => {
      calls.push({messages, policy: options.toolPolicy, signal: options.signal});
      const answer = options.toolPolicy === "none" ? "UNIT_FINDING" : "Final answer";
      if (options.toolPolicy === "none") onRead?.();
      emit({ text: answer, done: true });
      return answer;
    });
    const plugin = {
      settings: { provider: "openai", model: "test", ollamaHost: "host-A", maxContextLength: 900000,
        streamingEnabled: true, sidechatKnowledgeEnabled: false },
      getAvailableModels: () => ({openai: [{id: "test", contextWindow: 32768}]}),
      refreshActiveContext: () => ({viewType: "markdown", filePath: "B/Note.md", fileContent: "OTHER_FILE"}),
      createActivePdfReader: vi.fn(), getPinnedContextRefs: () => [], readVaultNote: vi.fn(),
      llmClient: { streamChat, complete: vi.fn(async () => "Final answer") },
    };
    const popup = Object.assign(Object.create(QuickQueryPopover.prototype), {
      capturedSelection: "FOCUS", turns: [], plugin, popoverEl: { remove: vi.fn() },
      startThinkingTimer: vi.fn(), stopThinkingTimer: vi.fn(),
    });
    popup.captureSource({viewType: "markdown", filePath: "A/Note.md", fileContent: text});
    const answer = {empty: vi.fn(), createSpan: vi.fn(() => ({setText: vi.fn()})), createEl: vi.fn()};
    const ask = () => popup.runQuery("이 노트 전체를 분석해줘", answer, {show: vi.fn()}, {});
    return {calls, plugin, popup, ask, answer};
  }

  const largeNote = "FOCUS FIRST_MARK" + "전".repeat(30000) + "MIDDLE_MARK" + "후".repeat(30000) + "LAST_MARK";

  it("reads the verified original note through its tail, then streams only the answer", async () => {
    const {calls, popup, ask} = setup(largeNote);
    await ask();
    expect(calls.length).toBeGreaterThan(2);
    const serialized = calls.slice(0, -1).map(call => JSON.stringify(call.messages)).join("");
    expect(serialized).toMatch(/FIRST_MARK.*MIDDLE_MARK.*LAST_MARK/);
    expect(serialized).not.toContain("OTHER_FILE");
    expect(calls.slice(0, -1).every(call => call.policy === "none" && call.signal === calls[0].signal)).toBe(true);
    const final = calls[calls.length - 1];
    expect(final.policy).toBe(POPOVER_PROFILE.toolPolicy);
    expect(JSON.stringify(final.messages)).toContain("UNIT_FINDING");
    expect(JSON.stringify(final.messages)).toContain("FOCUS");
    expect(JSON.stringify(final.messages)).not.toContain("OTHER_FILE");
    expect(popup.turns).toEqual([{question: "이 노트 전체를 분석해줘", answer: "Final answer", filePath: "A/Note.md"}]);
    expect(popup.startThinkingTimer).toHaveBeenCalledWith(expect.anything(), expect.stringMatching(/Reading context 1\//));
  });

  it("sends a fitting whole document once even when final streaming is off", async () => {
    const text = "FOCUS\n" + "a".repeat(16000) + "TAIL";
    const {calls, plugin, ask} = setup(text);
    plugin.settings.streamingEnabled = false;
    await ask();
    expect(calls).toHaveLength(0);
    expect(plugin.llmClient.complete).toHaveBeenCalledOnce();
    expect(JSON.stringify(plugin.llmClient.complete.mock.calls)).toContain("TAIL");
  });

  it("does not send a prepared answer request to another Ollama host", async () => {
    const {calls, plugin, ask} = setup("FOCUS small note");
    plugin.settings.provider = "ollama";
    const pending = ask();
    plugin.settings.ollamaHost = "host-B";
    await pending;
    expect(calls).toHaveLength(0);
  });

  it("stops all later reads and the answer when closed during a read", async () => {
    const {calls, popup, ask} = setup(largeNote, () => popup.removePopover());
    await ask();
    expect(calls.map(call => call.policy)).toEqual(["none"]);
    expect(calls[0].signal.aborted).toBe(true);
    expect(popup.turns).toHaveLength(0);
  });

  it("cannot promote an unverified selection to the currently active note", async () => {
    const {calls, popup, ask} = setup(largeNote);
    popup.source = {activeContext: {viewType: "other"}};
    await ask();
    expect(calls.map(call => call.policy)).toEqual([POPOVER_PROFILE.toolPolicy]);
    expect(JSON.stringify(calls[0].messages)).toContain("FOCUS");
    expect(JSON.stringify(calls[0].messages)).not.toMatch(/OTHER_FILE|LAST_MARK/);
  });
});

describe("quick query: message building", () => {
  it("keeps the popup's original document and workspace when focus changes before the question", async () => {
    const note = (folder: string) => ({viewType: "markdown", filePath: "01_Workspaces/" + folder + "/Same.md",
      fileContent: "# Method\nDETAIL_" + folder + "\nFocus [[#Method]]"});
    let active = note("First");
    const streamChat = vi.fn(async () => "");
    const fetchContext = vi.fn(async () => ({ok: true, items: [{detail: "RECOVERED"}]}))
      .mockRejectedValueOnce(new Error("PRIVATE Backend error"));
    const popup = Object.assign(Object.create(QuickQueryPopover.prototype), {
      capturedSelection: "Focus [[#Method]]", turns: [], popoverEl: null,
      startThinkingTimer: vi.fn(), stopThinkingTimer: vi.fn(),
      plugin: {
        app: {vault: {adapter: {getBasePath: () => "/vault"}}, workspace: {getActiveFile: () => ({path: active.filePath})}},
        refreshActiveContext: () => active, createActivePdfReader: vi.fn(), getActivePdfDocumentId: vi.fn(),
        getPinnedContextRefs: () => [], readVaultNote: vi.fn(), incuratorClient: {available: true, fetchContext},
        settings: {provider: "openai", streamingEnabled: true}, llmClient: {streamChat},
      },
    });
    popup.captureSource();
    active = note("Second");
    const ask = (q: string) => popup.runQuery(q, {empty: vi.fn(), createSpan: vi.fn()}, {}, {});
    await ask("이게 뭐야?");
    expect(fetchContext).toHaveBeenCalledWith(expect.any(String), expect.objectContaining({workspacePath: "/vault/01_Workspaces/First"}));
    expect(JSON.stringify(streamChat.mock.calls[0])).toContain("DETAIL_First");
    expect(JSON.stringify(streamChat.mock.calls[0])).toContain("<incurator_lookup_status>");
    expect(JSON.stringify(streamChat.mock.calls[0])).not.toMatch(/DETAIL_Second|PRIVATE Backend error/);
    active = {...note("First"), fileContent: "# Method\nFRESH_DETAIL\nFocus [[#Method]]"};
    await ask("그럼 근거는?");
    expect(JSON.stringify(streamChat.mock.calls[1])).toContain("FRESH_DETAIL");
    expect(JSON.stringify(streamChat.mock.calls[1])).toContain("RECOVERED");
    expect(fetchContext).toHaveBeenCalledTimes(2);
    expect(fetchContext).toHaveBeenLastCalledWith(expect.stringContaining("그럼 근거는?"),
      expect.objectContaining({workspacePath: "/vault/01_Workspaces/First"}));
  });

  // Drive the actual pre-turn vault reader. Inspecting just the prompt misses
  // a speculative note read whose result is discarded later by the budget.
  async function markdownQuery(fileContent: string, capturedSelection: string, question: string) {
    const readVaultNote = vi.fn(async (name: string) => ({ path: name + ".md", text: "body of " + name }));
    const streamChat = vi.fn(async (_messages: unknown) => undefined);
    const popup = Object.assign(Object.create(QuickQueryPopover.prototype), {
      capturedSelection, turns: [], popoverEl: null, vaultEvidenceFor: async () => "",
      startThinkingTimer: vi.fn(), stopThinkingTimer: vi.fn(),
      plugin: {
        refreshActiveContext: () => ({ viewType: "markdown", filePath: "M.md", fileContent }),
        createActivePdfReader: vi.fn(), getActivePdfDocumentId: vi.fn(),
        getPinnedContextRefs: () => [], readVaultNote,
        settings: { provider: "openai", streamingEnabled: true }, llmClient: { streamChat },
      },
    });
    await popup.runQuery(question, { empty: vi.fn(), createSpan: vi.fn() }, {}, {});
    return { reads: readVaultNote.mock.calls.map(([target]) => target), prompt: JSON.stringify(streamChat.mock.calls[0]) };
  }

  it("prioritizes explicit links, preserves distant self links and reads only local suggestions", async () => {
    const note = "# Elsewhere\n[[Unrelated]]\n## Here\n[[Nearby]]\nFocus [[Chosen]]\n## Remote\nDistant body";
    const result = await markdownQuery(note, "Focus [[Chosen]]", "Explain [[Typed]] and [[#Remote]]");
    expect(result.reads).toEqual(["Typed", "Chosen", "Nearby"]);
    expect(result.prompt).toContain("Distant body");
    expect(result.prompt).toContain("#Remote");
    const saturated = await markdownQuery(note, "[[Chosen]] [[B]] [[C]] [[D]]", "[[Typed]]");
    expect(saturated.reads).toEqual(["Typed", "Chosen", "B", "C"]);
  });

  it("does not guess a section for missing or ambiguous selections", async () => {
    const note = "# First\nFocus [[A]]\n# Next\nFocus [[B]]";
    for (const selection of ["Focus", "Other"]) {
      expect((await markdownQuery(note, selection, "[[Typed]]")).reads).toEqual(["Typed"]);
    }
  });

  it("shares exact same-note sections while preserving the explicit target", async () => {
    const note = "# First\nFocus\n## Remote\nDistant body " + "source ".repeat(80);
    const { prompt } = await markdownQuery(note, "Focus", "Explain [[#Remote]]");
    expect(prompt.match(/Distant body/g)).toHaveLength(1);
    expect(prompt).toContain("#Remote");
  });

  it("never joins a partial wikilink in one source to the next", async () => {
    const result = await markdownQuery("end]]", "end]]", "Explain [[start");
    expect(result.reads).toEqual([]);
  });

  it("scopes unheaded discovery to the selected paragraph and nearby text", async () => {
    const note = "[[A]]\n\nFocus [[B]]" + "x".repeat(10_000) + "[[C]]";
    expect((await markdownQuery(note, "Focus", "Explain")).reads).toEqual(["B"]);
  });

  it("includes the selected passage and question as separate roles", () => {
    const messages = buildQuickQueryMessages("E = mc^2", "What does this mean?");
    expect(messages).toHaveLength(2);
    expect(messages[0].role).toBe("system");
    expect(messages[1].role).toBe("user");
    expect(messages[1].content).toContain("E = mc^2");
    expect(messages[1].content).toContain("What does this mean?");
    expect(messages[1].content).toContain("<primary_focus_selection>");
  });

  it("treats the selection as primary context without chat-sidebar history", () => {
    const messages = buildQuickQueryMessages("Eq. (3)", "summarize");
    expect(String(messages[0].content)).toMatch(/primary selected passage/i);
    // Only the system + user temp query — no sidebar turns are appended.
    expect(messages.every((m) => m.role === "system" || m.role === "user")).toBe(
      true
    );
    expect(String(messages[1].content)).not.toContain("<quick_query_followups>");
  });

  it("sources its tool policy from POPOVER_PROFILE rather than a literal (v0.19.0, v0.41.0)", () => {
    // Source-level guard: the popover's calls MUST opt out of MCP tool
    // injection so it can never run scripts or traverse the filesystem. Since
    // v0.41.0 the policy comes from POPOVER_PROFILE so the profile and the wire
    // call can never disagree — a hardcoded literal here silently shipped an
    // inert local PDF reader while the system prompt advertised it.
    const callStart = source.indexOf("this.plugin.llmClient.streamChat(");
    expect(callStart).toBeGreaterThanOrEqual(0);
    const callBody = source.slice(callStart, source.indexOf("} else {", callStart));
    expect(callBody).toContain("toolPolicy: POPOVER_PROFILE.toolPolicy");
    expect(callBody).toContain("signal: requestController.signal");
    // The non-streaming path must agree with the streaming one.
    const completeStart = source.indexOf("this.plugin.llmClient.complete(");
    expect(completeStart).toBeGreaterThanOrEqual(0);
    const completeBody = source.slice(completeStart, completeStart + 400);
    expect(completeBody).toContain("toolPolicy: POPOVER_PROFILE.toolPolicy");
    // No literal tool policy may remain on either path.
    expect(source).not.toContain('toolPolicy: "none"');
  });

  it("keeps the popover profile on a policy that refuses MCP tools", () => {
    // Behavioral counterpart to the source guard above: whatever the profile
    // says, MCP injection must be refused for the popover under every input.
    for (const hasManager of [true, false]) {
      for (const useCli of [true, false]) {
        expect(shouldInjectMcpTools(POPOVER_PROFILE.toolPolicy, hasManager, useCli)).toBe(false);
      }
    }
    // ...and the CLI sandbox must still treat that policy as ephemeral.
    expect(isEphemeralToolPolicy(POPOVER_PROFILE.toolPolicy)).toBe(true);
  });
});

describe("quick query: floating position (item 5)", () => {
  const viewport = { width: 1000, height: 800 };
  const size = { width: 380, height: 320 };

  it("places the element below the selection when there is room", () => {
    const pos = computeFloatingPosition(
      { top: 100, bottom: 120, left: 200 },
      size,
      viewport
    );
    expect(pos.top).toBe(126); // bottom + gap
    expect(pos.left).toBe(200);
  });

  it("flips above the selection when it would overflow the bottom", () => {
    const pos = computeFloatingPosition(
      { top: 700, bottom: 720, left: 200 },
      size,
      viewport
    );
    // 720 + 6 + 320 = 1046 > 792 -> flip above: 700 - 6 - 320 = 374
    expect(pos.top).toBe(374);
  });

  it("clamps horizontally so the element stays inside the viewport", () => {
    const pos = computeFloatingPosition(
      { top: 100, bottom: 120, left: 950 },
      size,
      viewport
    );
    // 950 + 380 > 1000 -> 1000 - 380 - 8 = 612
    expect(pos.left).toBe(612);
  });

  it("never positions above the top margin", () => {
    const pos = computeFloatingPosition(
      { top: 5, bottom: 790, left: 10 },
      size,
      { width: 1000, height: 795 }
    );
    expect(pos.top).toBeGreaterThanOrEqual(8);
  });
});

describe("quick query: thinking strip", () => {
  it("removes closed thinking/think/thought blocks", () => {
    expect(
      stripThinkingForDisplay("<thinking>plan</thinking>Answer text")
    ).toBe("Answer text");
    expect(stripThinkingForDisplay("<think>x</think>Y")).toBe("Y");
    expect(stripThinkingForDisplay("<thought>z</thought>Done")).toBe("Done");
  });

  it("hides an unclosed thinking block still streaming in", () => {
    expect(stripThinkingForDisplay("<thinking>still planning")).toBe("");
    expect(stripThinkingForDisplay("Answer<think>mid")).toBe("Answer");
  });

  it("leaves plain answers untouched", () => {
    expect(stripThinkingForDisplay("Just a clean answer.")).toBe(
      "Just a clean answer."
    );
  });
});

describe("quick query: latex normalization (item 17)", () => {
  it("normalizes LaTeX delimiters before markdown rendering", async () => {
    expect(source).toContain("normalizeLatexDelimiters");
    expect(source).toContain("selectionToTextWithLatex");
    expect(source).toContain(
      "normalizeLatexDelimiters(stripThinkingForDisplay(raw))"
    );
  });

  it("captures the selection via the LaTeX-preserving extractor, not selection.toString()", async () => {
    // Both capture sites must read MathJax LaTeX, not the SVG-empty toString().
    expect(source).toContain("selectionToTextWithLatex(selection).trim()");
    expect(source).not.toContain("selection?.toString().trim()");
  });

  it("stamps rendered math source before installing the popover copy handler", async () => {
    expect(source).toContain("stampMathSourceData");
    const renderStart = source.indexOf("await MarkdownRenderer.render(");
    const display = source.indexOf("const display = escapeTableWikilinkAliases(finalText)");
    const stamp = source.indexOf("stampMathSourceData(answerEl, display)", renderStart);
    expect(display).toBeGreaterThanOrEqual(0);
    expect(display).toBeLessThan(renderStart);
    expect(source.slice(renderStart, stamp)).toMatch(/this\.plugin\.app,\s+display,\s+answerEl,/);
    const attach = source.indexOf("attachLatexCopyHandler(answerEl, htmlToMarkdown)", renderStart);
    expect(renderStart).toBeGreaterThanOrEqual(0);
    expect(stamp).toBeGreaterThan(renderStart);
    expect(attach).toBeGreaterThan(stamp);
  });
});

describe("quick query: persistent popover lifecycle (v0.15.0)", () => {
  it.each(["mouse", "hotkey"])("keeps the range owner across a focus change before %s opens", trigger => {
    const note = (folder: string) => ({viewType: "markdown", filePath: folder + "/Note.md",
      fileContent: "Focus [[#Method]]\n## Method\nDETAIL_" + folder});
    let active = note("A");
    const node = {};
    const range = {commonAncestorContainer: node, cloneRange: () => range,
      cloneContents: () => ({querySelector: () => null}), getBoundingClientRect: () => ({width: 8})};
    const doc = {getSelection: () => ({rangeCount: 1, getRangeAt: () => range, toString: () => "Focus [[#Method]]"})};
    const owner = {file: {path: active.filePath}, getViewType: () => "markdown",
      editor: {getValue: () => note("A").fileContent}, containerEl: {contains: (n: unknown) => n === node}};
    const refresh = vi.fn(() => active);
    const plugin = {
      app: {workspace: {activeLeaf: {view: owner}}}, getActiveContext: () => active,
      refreshActiveContext: refresh, createActivePdfReader: vi.fn(), settings: {quickQueryEnabled: true},
    };
    vi.stubGlobal("document", doc);
    const open = vi.spyOn(QuickQueryPopover.prototype as any, "openSinglePopover").mockImplementation(() => {});
    try {
      const popup: any = Object.assign(new QuickQueryPopover(plugin as any), {
        showButton: vi.fn(), isInsideOwnUi: () => false,
      });
      if (trigger === "mouse") {
        popup.handleSelectionChange(doc);
        expect(refresh).not.toHaveBeenCalled();
        active = note("B");
        plugin.app.workspace.activeLeaf.view = {...owner, file: {path: active.filePath}};
        popup.openPopover({});
      } else {
        // The hotkey may be invoked from a different split or the chat UI.
        owner.containerEl.contains = () => false;
        popup.openForCurrentSelection(doc);
      }
      const session: any = open.mock.contexts[0];
      const context = session.captureSource().activeContext;
      if (trigger === "mouse") expect(context.fileContent).toContain("DETAIL_A");
      else expect(context.fileContent).toBeUndefined();
      expect(session.capturedSelection).toBe("Focus [[#Method]]");
    } finally {
      open.mockRestore();
      vi.unstubAllGlobals();
    }
  });

  it("keeps the verified PDF at trigger time and rejects a cached different document", () => {
    const paper = (id: string) => ({viewType: "pdf", pdfPage: {pageNum: 2, documentId: id}});
    let cached = paper("original");
    const refresh = vi.fn(() => paper("new"));
    const popup = Object.assign(Object.create(QuickQueryPopover.prototype), {plugin: {
      app: {workspace: {activeLeaf: {view: {
        getViewType: () => "ai-agent-external-pdf", getDocumentId: () => "original",
        containerEl: {contains: () => true},
      }}}},
      refreshActiveContext: refresh, getActiveContext: () => cached,
    }});
    const origin = popup.selectionSource({});
    expect(refresh).not.toHaveBeenCalled();
    cached = paper("new");
    expect(origin().pdfPage.documentId).toBe("original");
    expect(popup.selectionSource({})().viewType).toBe("other");
  });

  it("uses the selection alone for an unverified origin", async () => {
    const fetchContext = vi.fn(async () => ({ok: false}));
    const streamChat = vi.fn(async () => "");
    const popup = Object.assign(Object.create(QuickQueryPopover.prototype), {
      capturedSelection: "OWN_SELECTION", turns: [], popoverEl: null,
      startThinkingTimer: vi.fn(), stopThinkingTimer: vi.fn(),
      plugin: {
        app: {vault: {adapter: {getBasePath: () => "/vault"}}}, settings: {provider: "openai", streamingEnabled: true},
        refreshActiveContext: () => ({viewType: "markdown", filePath: "other.md", fileContent: "OTHER"}),
        createActivePdfReader: vi.fn(), incuratorClient: {available: true, fetchContext}, llmClient: {streamChat},
        getPinnedContextRefs: () => [{type: "file", label: "pin.md", content: "WRONG_PIN", isPinned: true}],
      },
    });
    popup.captureSource({viewType: "other"});
    await popup.runQuery("이게 뭐야?", {empty: vi.fn(), createSpan: vi.fn()}, {}, {});
    const text = JSON.stringify(streamChat.mock.calls[0]);
    expect(text).toContain("OWN_SELECTION");
    expect(text).not.toMatch(/OTHER|WRONG_PIN/);
    expect(fetchContext).not.toHaveBeenCalled();
  });

  it("keeps existing popovers when opening another current selection", () => {
    const body = source.slice(
      source.indexOf("openForCurrentSelection"),
      source.indexOf("private isInsideOwnUi")
    );

    expect(body.indexOf("this.removeButton();")).toBeGreaterThanOrEqual(0);
    expect(body.indexOf("this.removeButton();")).toBeLessThan(body.indexOf("this.activeDoc = ownerDoc"));
    expect(body).not.toContain("this.removePopover();");
  });

  it("spawns one independent popover session per selection", () => {
    expect(source).toContain("private childPopovers = new Set<QuickQueryPopover>();");
    const body = source.slice(
      source.indexOf("private openPopover"),
      source.indexOf("private openSinglePopover")
    );

    expect(body).toContain("new QuickQueryPopover(this.plugin)");
    expect(body).toContain("this.childPopovers.add(session)");
    expect(body).toContain("session.openSinglePopover(rect)");
    expect(body).toContain("this.childPopovers.delete(popover)");
  });

  it("dismisses only the request owned by that popover", () => {
    const body = source.slice(
      source.indexOf("private removePopover"),
      source.indexOf("handleDocumentClick"),
    );

    expect(body).toContain("this.requestAbortController?.abort()");
    expect(body).not.toContain("this.plugin.llmClient.abort()");
  });

  it("keeps open popovers immune to outside clicks and handles text-node targets", () => {
    const body = source.slice(
      source.indexOf("handleDocumentClick"),
      source.indexOf("\n}", source.indexOf("handleDocumentClick"))
    );

    expect(body).toContain("target instanceof Node");
    expect(body).toContain("node?.parentElement");
    expect(body).toContain("this.removeButton();");
    expect(body).not.toContain("this.removePopover()");
  });

  it("keeps scroll/resize tracking limited to the trigger button", () => {
    const body = source.slice(
      source.indexOf("private attachRepositionListeners"),
      source.indexOf("private detachRepositionListeners")
    );

    expect(body).toContain("if (!this.buttonEl)");
    expect(body).toContain("this.detachRepositionListeners();");
    expect(body).toContain("this.applyFloatingPosition(this.buttonEl, rect, BUTTON_SIZE)");
    expect(body).not.toContain("this.applyFloatingPosition(this.popoverEl");
  });

  it("always detaches trigger tracking when the trigger button is removed", () => {
    const body = source.slice(
      source.indexOf("private removeButton"),
      source.indexOf("// ── Popover")
    );

    expect(body).toContain("this.buttonEl = null;");
    expect(body).toContain("this.detachRepositionListeners();");
    expect(body).not.toContain("if (!this.popoverEl) this.detachRepositionListeners()");
  });

  it("only lets the capturing Escape handler close when focus is inside the popover", () => {
    const body = source.slice(
      source.indexOf("this.popoverKeyHandler ="),
      source.indexOf("doc.addEventListener(\"keydown\"")
    );

    expect(body).toContain("e.key !== \"Escape\"");
    expect(body).toContain("e.target instanceof Node");
    expect(body).toContain("this.popoverEl.contains(target)");
    expect(body.indexOf("this.popoverEl.contains(target)")).toBeLessThan(body.indexOf("e.stopPropagation()"));
  });

  it("captures title/minimize/drag state and updates the title on submit", () => {
    expect(source).toContain("private titleEl: HTMLElement | null = null;");
    expect(source).toContain("private isMinimized = false;");
    expect(source).toContain("private dragState:");
    expect(source).toContain("this.titleEl = header.createSpan");
    expect(source).toContain("this.titleEl.setText(question)");
    expect(source).toContain("toggleMinimized");
    expect(source).toContain("is-minimized");
    expect(source).toContain("startDrag");
    expect(source).toContain("detachDragListeners");
  });
});

describe("popup Knowledge switch", () => {
  async function lookup(warnings: string[] = []) {
    const popup = Object.create(QuickQueryPopover.prototype);
    const passage = "### inside the passage\n".padEnd(1200, "x");
    const display = "$$" + "a".repeat(896) + "$$";
    const fetchContext = vi.fn(async () => ({ok: true, warnings, items: [
      {summary: "Text", detail: passage}, {summary: "Display", detail: display},
    ]}));
    popup.plugin = {settings: {}, incuratorClient: {available: true, fetchContext}};
    popup.capturedSelection = "highlight";
    popup.vaultWorkspacePath = () => "/vault";
    const args = {selectedText: "highlight", question: "Related notes?"};
    const vaultEvidenceBlock = await popup.vaultEvidenceFor(args.question);
    const turn = (refs: string) => String(buildTurn({...args, vaultEvidenceBlock, resolvedReferencesBlock: refs})[1].content);
    return {args, turn, passage, display};
  }

  it("fits whole evidence items with 1,900 characters left over and reuses the full pack later", async () => {
    const {args, turn, passage, display} = await lookup();
    // The fitter charges four blocks before the pack, excluding their join separators.
    const base = String(buildTurn({...args, resolvedReferencesBlock: "R"})[1].content).length - 1 - 3 * 2;
    const user = turn("R".repeat(36000 - base - 1900));
    expect(user).toContain(passage);
    expect(user).not.toContain("$$");
    expect(user).not.toContain("### Display");
    expect(user).toContain("omitted_pack_items: 1\n</incurator_evidence_pack>");
    expect(user).toContain("vault evidence truncated");
    expect(turn("")).toContain(display);
  });

  it.each(["search unavailable", "vector_failed"])("pins a safe %s notice without leaking warnings", async failure => {
    const caution = "No exact indexed expression found. Other results are related evidence only.";
    const {turn, passage} = await lookup([failure + ": PRIVATE_FAILURE_PATH", caution]);
    const user = turn("");
    expect(user).not.toContain("PRIVATE");
    expect(user).toContain(caution);
    expect(user).toContain(passage);
    expect(user).toContain(failure === "vector_failed" ? "Vector search" : "Automatic Knowledge lookup");
    expect(turn("R".repeat(40000))).toContain("<incurator_lookup_status>");
  });

  it("does not fetch or reuse automatic evidence for edits of the captured selection", async () => {
    const popup = Object.create(QuickQueryPopover.prototype);
    const fetchContext = vi.fn(async () => ({ok: false}));
    popup.plugin = {settings: {}, incuratorClient: {available: true, fetchContext}};
    popup.capturedSelection = "highlight";
    popup.vaultWorkspacePath = () => "/vault";
    await popup.vaultEvidenceFor("이 부분 다시 써줘");
    expect(fetchContext).not.toHaveBeenCalled();
    popup.vaultEvidenceCache = {mode: "search", pending: Promise.resolve("previous")};
    expect(await popup.vaultEvidenceFor("Rewrite this")).toBeUndefined();
  });

  it("guards both automatic fetch and a cached follow-up before any wait", async () => {
    const popup = Object.create(QuickQueryPopover.prototype);
    const fetchContext = vi.fn(async () => ({ok: false}));
    const settings = {sidechatKnowledgeEnabled: false};
    popup.plugin = {settings, incuratorClient: {available: true, fetchContext}};
    popup.capturedSelection = "selected text";
    popup.vaultWorkspacePath = () => undefined;
    await expect(popup.vaultEvidenceFor("What is this?")).resolves.toBeUndefined();
    expect(fetchContext).not.toHaveBeenCalled();
    popup.vaultEvidenceCache = {mode: "search", pending: Promise.resolve("stored evidence")};
    settings.sidechatKnowledgeEnabled = true;
    await expect(popup.vaultEvidenceFor("What is this?")).resolves.toBe("stored evidence");
    settings.sidechatKnowledgeEnabled = false;
    await expect(popup.vaultEvidenceFor("What about this?")).resolves.toBeUndefined();
  });
});
