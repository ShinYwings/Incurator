import { formatCuratorContextPack } from "./providerContextFormat";
import { describe, expect, it } from "vitest";
import {
  buildActiveBackgroundContext,
  buildEphemeralFollowupContext,
  buildPrimarySelectionBlock,
  buildQuickQueryMessages,
  buildQuickQueryRetrievalQuery,
  QUICK_QUERY_RETRIEVAL_SELECTION_CHARS,
} from "./quickQueryContext";
import { boundaryConstraints, POPOVER_PROFILE } from "./promptRegistry";
import { KNOWLEDGE_UNAVAILABLE } from "./providerContextPolicy";
import { resolveSelectionContextAsync } from "./pdfReferenceContext";
import type { ActiveContext } from "../types";

describe("quick query context builder", () => {
  it("allocates long follow-ups newest first but renders them chronologically", () => {
    const turns = [1, 2, 3].map(n => ({
      question: "Q" + n + "x".repeat(798),
      answer: "A" + n + "y".repeat(1198),
    }));
    const history = buildEphemeralFollowupContext(turns);
    expect(history.length).toBeLessThanOrEqual(4000);
    expect(history).toContain(turns[2].answer);
    expect(history).toContain("Q2");
    expect(history.indexOf("Q2")).toBeLessThan(history.indexOf("Q3"));
    expect(history).not.toContain("Q1");
    const user = String(buildQuickQueryMessages({
      selectedText: "X", question: "why?", previousTurns: turns,
      resolvedReferencesBlock: "R".repeat(34_000), vaultEvidenceBlock: "V".repeat(30_000),
    })[1].content);
    expect(user).toContain("Q3");
    expect(user).toContain("A3");
    expect(user).toContain("</quick_query_followups>");
    expect(user.endsWith("</critical_invariants>")).toBe(true);
  });

  it("keeps one copy of a repeated figure prefix and preserves the rest of the page", () => {
    const page = "Figure 4. UNIQUE\n" + "x".repeat(1900) + "TAIL" + "y".repeat(2000);
    const user = String(buildQuickQueryMessages({
      selectedText: "Figure 4", question: "Explain Figure 4",
      activeContext: { viewType: "pdf", pdfPage: {
        pageNum: 7, text: page, windowPages: [{ pageNum: 7, text: page }],
      } },
    })[1].content);
    expect(user.match(/UNIQUE/g)).toHaveLength(1);
    expect(user).toContain('target_page="7"');
    expect(user).toContain("### Page 7");
    expect(user).toContain("TAIL");
    expect(user).toContain("[...truncated]");
  });

  it("never replaces a different extraction or a different physical page with a pointer", async () => {
    const text = "Figure 4. EXACT\n" + "x".repeat(1900) + "SOURCE";
    const { block, quotedPages } = await resolveSelectionContextAsync("Figure 4", {
      pageNum: 7, windowPages: [{ pageNum: 7, text }],
    }, async () => "", undefined, "Figure 4");
    const revised = text.replace("SOURCE", "REVISED");
    const user = String(buildQuickQueryMessages({
      selectedText: "Figure 4", question: "Figure 4", resolvedReferencesBlock: block, quotedPages,
      activeContext: { viewType: "pdf", pdfPage: {
        pageNum: 7, text: revised, windowPages: [{ pageNum: 7, text: revised }, { pageNum: 8, text }],
      } },
    })[1].content);
    expect(user.match(/EXACT/g)).toHaveLength(3);
    expect(user).toContain("REVISED");
    expect(user).toContain("SOURCE");
  });

  it("keeps the short background intact when a large reference block cannot fit", () => {
    const text = "Figure 4. ORIGINAL";
    const base = { selectedText: "", question: "Why?", activeContext: {
      viewType: "pdf" as const, pdfPage: { pageNum: 4, text },
    } };
    // Leave enough room for this page but not a partial reference block.
    const empty = String(buildQuickQueryMessages(base)[1].content);
    const pinned = empty.length - empty.match(/<quick_query_background>[\s\S]*?<\/quick_query_background>/)![0].length;
    const user = String(buildQuickQueryMessages({
      ...base, selectedText: "x".repeat(36_000 - pinned - 500),
      resolvedReferencesBlock: "R".repeat(2000) + text,
      quotedPages: new Map([[4, { text, prefix: text }]]),
    })[1].content);
    expect(user).toContain("Omitted to fit this turn: resolved references");
    expect(user).toContain("ORIGINAL");
    expect(user).not.toContain("Opening quoted");
  });

  it("wraps selected text as the primary focus", () => {
    expect(buildPrimarySelectionBlock("Eq. (3)")).toBe(
      "<primary_focus_selection>\nEq. (3)\n</primary_focus_selection>"
    );
  });

  it("includes active Markdown content and heading outline as background", () => {
    const activeCtx: ActiveContext = {
      viewType: "markdown",
      filePath: "03_Notes/Vision/foo.md",
      displayName: "foo",
      fileContent: "# Chapter 1\nIntro\n## Section 4.2\nDetails",
    };

    const background = buildActiveBackgroundContext(activeCtx, {
      selectedText: "Section 4.2",
      maxBackgroundLength: 2000,
    });

    expect(background).toContain("<markdown_outline");
    expect(background).toContain("- Chapter 1");
    expect(background).toContain("  - Section 4.2");
    expect(background).toContain("<background_reference_only>");
    expect(background).toContain("03_Notes/Vision/foo.md");
  });

  it("keeps the Markdown excerpt and the selection behind very long headings", () => {
    const fileContent = "# " + "x".repeat(200_000) + "\nselection\n"
      + ("## " + "z".repeat(180) + "\n").repeat(100) + "방사휘도 결과 98";
    const background = buildActiveBackgroundContext(
      { viewType: "markdown", filePath: "Lab.md", fileContent },
      { selectedText: "selection", question: "방사휘도에 대한 결론은?", maxBackgroundLength: 2000 }
    );
    expect(background.length).toBeLessThanOrEqual(2000);
    expect(background).toContain("selection");
    expect(background).toContain("방사휘도 결과 98");
    expect(background).toContain("</active_markdown>");
  });

  it("looks up a follow-up in the original note while preserving the question and selection", () => {
    const question = "그럼 그 근거는?";
    const activeContext = {
      viewType: "markdown" as const, filePath: "A/Note.md",
      fileContent: "selection\n" + "x".repeat(300_000) + "\n## 방사휘도\nunique proof",
    };
    const send = (filePath: string, query = question) => String(buildQuickQueryMessages({
      selectedText: "selection", question: query, activeContext,
      previousTurns: [{ question: "방사휘도에 대한 결론은?", answer: "other answer", filePath }],
    })[1].content);
    expect(send(activeContext.filePath)).toContain("unique proof");
    expect(send(activeContext.filePath)).toContain("Question: " + question);
    expect(send(activeContext.filePath)).toContain("<primary_focus_selection>\nselection\n");
    expect(send("B/Note.md")).not.toContain("unique proof");
    expect(send(activeContext.filePath, "그럼 손실함수는?")).not.toContain("unique proof");
  });

  it("uses a selection to search current Markdown pins without losing a new explicit subject", () => {
    const send = (question: string) => String(buildQuickQueryMessages({
      selectedText: "방사휘도 " + Array.from({ length: 20 }, (_, i) => "token" + i).join(" "), question,
      pinnedContextRefs: [{
        type: "file", label: "Lab.md", isPinned: true,
        content: "x".repeat(9000) + "\n방사휘도 first proof\n" + "x".repeat(9000) + "\n손실함수 second proof",
      }],
    })[1].content);
    expect(send("이건 어떤 개념이야?")).toContain("first proof");
    expect(send("그럼 손실함수는?")).toContain("second proof");
  });

  it("uses the question to locate a distant passage in a Markdown pin", () => {
    const messages = buildQuickQueryMessages({
      selectedText: "local quote", question: "What does IrisBackprop do?",
      pinnedContextRefs: [{
        type: "file", label: "Lab.md", isPinned: true,
        content: "filler ".repeat(3000) + "IrisBackprop result 42",
      }],
    });
    expect(String(messages[1].content)).toContain("IrisBackprop result 42");
  });

  it("includes PDF window and outline as background", () => {
    const activeCtx: ActiveContext = {
      viewType: "pdf",
      displayName: "paper.pdf",
      pdfPage: {
        pageNum: 7,
        text: "current page text",
        windowPages: [
          { pageNum: 6, text: "previous page" },
          { pageNum: 7, text: "current page text" },
        ],
        outline: [{ title: "Projective Geometry", pageNum: 4, level: 0 }],
      },
    };

    const background = buildActiveBackgroundContext(activeCtx, {
      selectedText: "dual absolute quadric",
      maxBackgroundLength: 2000,
    });

    expect(background).toContain("<pdf_window");
    expect(background).toContain("### Page 6");
    expect(background).toContain("<document_outline");
    expect(background).toContain("Projective Geometry p.4");
  });

  it("injects a resolved-cross-references block when the selection is a pointer", () => {
    const activeCtx: ActiveContext = {
      viewType: "pdf",
      displayName: "HZ.pdf",
      pdfPage: {
        pageNum: 468,
        text: "current page on auto-calibration",
        windowPages: [
          { pageNum: 468, text: "current page on auto-calibration" },
        ],
        outline: [
          { title: "A4.2 Symmetric and skew-symmetric matrices", pageNum: 604, level: 1 },
        ],
      },
    };

    const messages = buildQuickQueryMessages({
      selectedText: "see section A4.2 (p580) for Jacobi's algorithm",
      question: "이거 설명해줘",
      activeContext: activeCtx,
    });

    const user = String(messages[1].content);
    expect(user).toContain("<resolved_cross_references>");
    expect(user).toContain("A4.2");
    // Resolved references rank above the generic background.
    expect(user.indexOf("<resolved_cross_references>")).toBeLessThan(
      user.indexOf("<quick_query_background>")
    );
    // The system prompt teaches pointer-following behavior.
    expect(String(messages[0].content)).toContain("POINTER");
  });

  it("uses PDF page labels to resolve printed-page pointer selections", () => {
    const pageLabels = Array.from({ length: 604 }, (_, index) => String(index + 1000));
    pageLabels[603] = "580";
    const activeCtx: ActiveContext = {
      viewType: "pdf",
      displayName: "HZ.pdf",
      pdfPage: {
        pageNum: 468,
        text: "current page on auto-calibration",
        pageLabels,
        windowPages: [
          { pageNum: 468, text: "current page on auto-calibration" },
          { pageNum: 604, text: "Jacobi's algorithm diagonalizes a symmetric matrix." },
        ],
      },
    };

    const messages = buildQuickQueryMessages({
      selectedText: "see p580 for Jacobi's algorithm",
      question: "이거 설명해줘",
      activeContext: activeCtx,
    });

    const user = String(messages[1].content);
    expect(user).toContain('target_page="604"');
    expect(user).toContain("Jacobi's algorithm");
  });

  it("does not inject a resolved block for ordinary (non-pointer) selections", () => {
    const messages = buildQuickQueryMessages({
      selectedText: "The fundamental matrix has rank 2.",
      question: "무슨 뜻이야?",
    });
    // The recency anchor mentions the tag name in prose, so assert the actual
    // resolved block (identified by its closing tag) is not injected.
    expect(String(messages[1].content)).not.toContain("</resolved_cross_references>");
  });

  it("teaches that positional words mean within-document and forbids filesystem listing (item 19)", () => {
    const messages = buildQuickQueryMessages({
      selectedText: "Result 19.4",
      question: "문서 위쪽을 찾아줘",
    });
    const system = String(messages[0].content);
    // Positional intent stays inside the document, not the folder tree.
    expect(system).toContain("위쪽");
    expect(system).toContain("WITHIN the current document");
    const user = String(messages[1].content);
    expect(user).toContain("NO filesystem access");
    expect(user).toContain("Never list, browse, create, or execute files");
    expect(user).toContain("never invent folder, file, or directory names");
  });

  it("keeps one canonical boundary after the question and defaults to CLI", () => {
    const messages = buildQuickQueryMessages({ selectedText: "anything", question: "what?" });
    const boundary = boundaryConstraints(POPOVER_PROFILE, "cli-registry", "none");
    expect(messages[0].content).toMatch(/read-only/i);
    expect(messages[0].content).not.toContain("NO filesystem access");
    expect(String(messages[1].content).split(boundary)).toHaveLength(2);
    expect(JSON.stringify(messages)).not.toContain("read_pdf_page_image");
  });

  it.each(["openai", "antigravity", "ollama", "deepseek"])(
    "keeps %s Markdown questions free of absent tools, evidence and unrelated context", (provider) => {
      const messages = buildQuickQueryMessages({
        selectedText: "Xi", question: "의미?", provider,
        activeContext: { viewType: "markdown" },
        pinnedContextRefs: [{ type: "file", label: "excluded", content: "SECRET", isPinned: true, includeInPrompt: false }],
      });
      const payload = messages.map(m => m.content).join("");
      expect(payload).toContain("Xi");
      expect(payload).toContain("의미?");
      expect(payload).not.toMatch(/SECRET|read_pdf_page_image|resolved_cross_references|workspace_notes|incurator_evidence_pack|pinned_sources|same popover/);
      expect(payload.length).toBeLessThan(1500); // 5637 before compression on CLI
    }
  );

  it.each(["openai", "antigravity", "ollama", "deepseek"])(
    "keeps %s PDF prompts scoped to the actual reader", (provider) => {
      const messages = buildQuickQueryMessages({
        selectedText: "Xi", question: "의미?", provider,
        activeContext: { viewType: "pdf", pdfPage: { pageNum: 7, text: "" } },
      });
      const payload = messages.map(m => m.content).join("");
      expect(payload).toContain("bibliography_lookup");
      expect(payload).toContain("unresolved_cross_references");
      expect(payload.includes("read_pdf_page_image")).toBe(provider === "ollama" || provider === "deepseek");
      expect(payload).not.toMatch(/workspace_notes|incurator_evidence_pack/);
      expect(payload.length).toBeLessThan(2400); // 7112 before compression on CLI
    }
  );

  it("appends a read-only recency anchor LAST so its invariants get strongest attention (v0.19.0)", () => {
    const messages = buildQuickQueryMessages({
      selectedText: "Result 19.4",
      question: "summarize",
    });
    const user = String(messages[1].content);
    expect(user).toContain("<critical_invariants>");
    expect(user).toContain("read-only: do NOT output any ai-agent-edit blocks");
    // The anchor sits after the question (recency position).
    expect(user.indexOf("<critical_invariants>")).toBeGreaterThan(user.indexOf("Question:"));
  });

  it("preserves the final boundary without instructions for dropped evidence", () => {
    const messages = buildQuickQueryMessages({
      selectedText: "X".repeat(36_000), question: "이건?",
      previousTurns: [{ question: "Q", answer: "A" }],
      pinnedContextRefs: [{ type: "file", label: "pinned", content: "Draft", isPinned: true }],
      vaultEvidenceBlock: "<incurator_evidence_pack>Notes</incurator_evidence_pack>",
    });
    expect(messages[0].content).not.toMatch(/incurator_evidence_pack|pinned_sources|same popover/);
    const user = String(messages[1].content);
    expect(user).toContain("Omitted to fit this turn");
    expect(user).toContain("X".repeat(36_000));
    expect(user).toContain("이건?");
    expect(user.endsWith("</critical_invariants>")).toBe(true);
  });

  it("adds ephemeral popover follow-up turns without chat-sidebar history", () => {
    const messages = buildQuickQueryMessages({
      selectedText: "H is Sim(3)",
      question: "그럼 Q는?",
      previousTurns: [
        { question: "H가 뭐야?", answer: "H is a similarity transform." },
      ],
    });

    expect(messages).toHaveLength(2);
    expect(String(messages[0].content)).toContain("same popover");
    expect(String(messages[1].content)).toContain("<quick_query_followups>");
    expect(String(messages[1].content)).toContain("H is a similarity transform.");
    expect(String(messages[1].content)).toContain("<primary_focus_selection>");
  });

  it("injects sidechat pinned context refs as background when provided (v0.53.2)", () => {
    const messages = buildQuickQueryMessages({
      selectedText: "camera projection matrix",
      question: "이 행렬의 수식은?",
      pinnedContextRefs: [
        {
          type: "file",
          label: "pinhole_camera.md",
          content: "# Pinhole Camera\nThe projection matrix P = K[R|t] maps 3D to 2D.",
          isPinned: true,
          filePath: "03_Notes/Vision/pinhole_camera.md",
        },
        {
          type: "pdf-page",
          label: "HZ.pdf p.154",
          content: "The camera matrix is a 3x4 matrix P = KR[I|-C].",
          isPinned: true,
          filePath: "04_Resources/References/HZ.pdf",
          pageNum: 154,
        },
      ],
    });

    const user = String(messages[1].content);
    // Pinned sources appear as background context in the user message.
    expect(user).toContain("<pinned_sources>");
    expect(user).toContain("pinhole_camera.md");
    expect(user).toContain("P = K[R|t]");
    expect(user).toContain("HZ.pdf p.154");
    expect(user).toContain("P = KR[I|-C]");
    expect(user).toContain("</pinned_sources>");
  });

  it("does not inject pinned sources block when none are provided", () => {
    const messages = buildQuickQueryMessages({
      selectedText: "some text",
      question: "explain",
    });

    const user = String(messages[1].content);
    expect(user).not.toContain("<pinned_sources>");
  });

  it("final boundary allows parametric fallback for popover (v0.53.2)", () => {
    const messages = buildQuickQueryMessages({
      selectedText: "camera projection",
      question: "수식 알려줘",
    });
    expect(messages[1].content).toContain("general knowledge");
  });
});

describe("duty 2 — the popover surfaces the reader's own notes (v0.62.3)", () => {
  it("carries vault evidence into the turn and names it in the system prompt", () => {
    // The popover had NO vault retrieval on its path: it assembled from the
    // selection, the current file's outline, pinned refs and citation
    // resolution, and `IncuratorClient.curatorQuery` had zero callers anywhere.
    // Measured live, asking "내가 쓴 다른 노트 중 관련된 게 있어?" about a selected
    // passage returned only sections of the SAME note, while the vault held 21
    // published sources matching the topic.
    const block = formatCuratorContextPack({
      ok: true,
      items: [{ kind: "source_span", record_id: "SPAN-1", summary: "03_Notes/Vision/Silhouette Based Reconstruction.md — Plücker line coords" }],
    }, "Plücker");
    const messages = buildQuickQueryMessages({
      selectedText: "Dual Quadric Q*와 Plücker Line 사이의 대수적 손실",
      question: "내가 쓴 다른 노트 중 관련된 게 있어?",
      vaultEvidenceBlock: block,
    });
    const user = messages.find((m) => m.role === "user")!.content;
    const system = messages.find((m) => m.role === "system")!.content;

    expect(user).toContain("Silhouette Based Reconstruction.md");
    expect(user).toContain("<incurator_evidence_pack");
    // The block must not be silently present-but-unexplained: the model is told
    // what it is and to name the note, which is what duty 2 asks for.
    expect(system).toContain("<incurator_evidence_pack>");
    expect(system).toMatch(/own vault/i);
    expect(system).toMatch(/name the note/i);
  });

  it("omits the block entirely when there is no vault evidence", () => {
    const messages = buildQuickQueryMessages({
      selectedText: "some text",
      question: "what is this?",
    });
    expect(messages.find((m) => m.role === "user")!.content).not.toContain("<incurator_evidence_pack");
  });

  it("keeps lookup status distinct from evidence even under budget pressure", () => {
    const messages = buildQuickQueryMessages({
      selectedText: "passage", question: "Related notes?",
      resolvedReferencesBlock: "text ".repeat(12000), vaultEvidenceBlock: KNOWLEDGE_UNAVAILABLE,
    });
    expect(messages[1].content).toContain("<incurator_lookup_status>");
    expect(messages[0].content).not.toContain("<incurator_evidence_pack>");
  });
});

describe("the popover's retrieval query (v0.62.4)", () => {
  it("prepends the selection, because the question is usually deictic", () => {
    // Shipped in v0.62.3 as the question alone, and it looked like the whole fix
    // had failed. Measured against the live vault: the question alone returned
    // 0 evidence items from 0 sources; selection + question returned 35 items
    // across 9 sources. "이 제약이 무슨 뜻이야?" has no topical term at all —
    // the topic is in the passage the reader selected.
    const q = buildQuickQueryRetrievalQuery(
      "Plücker Line - Quadric 제약: Dual Quadric Q*와 Plücker Line 사이의 손실",
      "이 제약이 무슨 뜻이야?"
    );
    expect(q).toContain("Plücker");
    expect(q).toContain("Quadric");
    expect(q).toContain("이 제약이 무슨 뜻이야?");
  });

  it("caps the selection so a page-long drag does not become the query", () => {
    const q = buildQuickQueryRetrievalQuery("A".repeat(5000), "what is this?");
    expect(q.length).toBeLessThan(QUICK_QUERY_RETRIEVAL_SELECTION_CHARS + 200);
    expect(q).toContain("what is this?");
  });

  it("still produces a usable query when there is no selection", () => {
    expect(buildQuickQueryRetrievalQuery("", "what is a Plücker line?")).toBe(
      "what is a Plücker line?"
    );
  });
});

it("keeps optional mode instructions inside the read-only popup surface", () => {
  const request = { selectedText: "selection", question: "compare" };
  const [base] = buildQuickQueryMessages(request);
  for (const knowledgeMode of ["search", "research", "discovery"] as const) {
    const [system] = buildQuickQueryMessages({ ...request, knowledgeMode });
    expect(system.content).toContain("Read-only");
    expect(system.content).toContain(knowledgeMode === "search" ? "Search mode"
      : knowledgeMode === "research" ? "Research mode" : "Discovery mode");
    expect(system.content).not.toMatch(/curator_query|curator_fetch_context|<workspace_notes/);
  }
  expect(base.content).not.toContain("Discovery mode");
});
