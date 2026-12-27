import { validateEditLoop } from "./editLoopContract";
import { describe, it, expect } from "vitest";
import { buildBaseSystemPrompt, editableSelectionInstruction, getEditLoopContract, wrapLatestUserMessageForLanguageBridge } from "./systemPrompt";

describe("buildBaseSystemPrompt", () => {
  it.each([false, true])("keeps direct Knowledge answers concise without capping detail (MCP %s)", (hasExternalIncuratorMcp) => {
    const text = buildBaseSystemPrompt({ hasExternalIncuratorMcp, automaticKnowledge: true });
    expect(text).toContain("Lead with the result");
    expect(text).toContain("primary equations");
    expect(text).toContain("consistency");
    expect(text).toContain("For a direct question");
    expect(text).toContain("key equation once when relevant");
    expect(text).toContain("essential assumptions");
    expect(text).toContain("exact supporting links when available");
    expect(text).toContain("Usually 2–4 sentences suffice");
    expect(text).toContain("requested depth and format");
    expect(text).toMatch(/full detail.*proofs.*conflicting evidence.*complex/i);
    expect(text).toContain("a connection only when useful");
    expect(text).toContain("A manufactured insight is worse than none");
    expect(text.includes("curator_fetch_context")).toBe(hasExternalIncuratorMcp);
  });

  it("always includes the base Obsidian assistant instructions and edit-block format", () => {
    const text = buildBaseSystemPrompt({ hasExternalIncuratorMcp: false });
    expect(text).toContain("Obsidian");
    expect(text).toContain("ai-agent-edit");
    expect(text).toContain("Never write files directly");
    expect(text).toContain("only on request");
    expect(text).toContain("<<<< SEARCH");
    expect(text).not.toContain("```ai-agent-edit");
    expect(text).not.toContain("PHASE:");
    expect(text).not.toContain("language");
    expect(text).toContain("[[vault/relative/path|label]]");
    expect(text).toContain("Copy supplied vault_link_target values exactly");
    expect(text).toContain("Never invent a vault path");
    expect(text).toContain("plain text");
    expect(text).toContain("$...$ inline");
    expect(text).toContain("$$...$$ display");
    expect(text).toContain("never backticks");
    expect(text).not.toContain("`$x = 2$`");
    expect(text).not.toContain("curator_check_workspace");
    expect(text).not.toContain("Plan mode is enabled");
  });

  it("adds the external incurator-MCP addendum only when enabled", () => {
    const on = buildBaseSystemPrompt({ hasExternalIncuratorMcp: true });
    expect(on).toContain("curator_check_workspace");
    expect(on).toContain("workspace_path");
    expect(on).toContain("curator_fetch_context");
    expect(on).toContain("curator_query only for explicit");
    expect(on).toContain("curator_get_pdf_context");
    expect(on).toContain("radius=0");
    expect(on).toContain("Use supplied evidence first");
  });

  it("ignores legacy Plan options and preserves normal edit instructions", () => {
    const legacy = { hasExternalIncuratorMcp: false, planMode: true };
    const text = buildBaseSystemPrompt(legacy);
    expect(text).not.toContain("Plan mode is enabled");
    expect(text).toContain("ai-agent-edit");
  });

  it("does not request automatic curator calls when knowledge is off", () => {
    const text = buildBaseSystemPrompt({ hasExternalIncuratorMcp: true, automaticKnowledge: false });
    expect(text).not.toContain("curator_check_workspace");
    expect(text).toContain("Automatic prior-knowledge lookup is off");
    expect(text).not.toContain("Recall their own notes");
    expect(text).toContain("Answer first, then add a real implication");
    expect(text).not.toMatch(/For a direct question|2–4 sentences/);
    expect(buildBaseSystemPrompt({ hasExternalIncuratorMcp: false })).toContain("Recall their own notes");
    expect(text).toContain("explicitly asks");
  });

  it("wraps the latest user message with an explicit detected-language bridge", () => {
    const text = wrapLatestUserMessageForLanguageBridge("이 논문의 핵심이 뭐야?", "Korean");
    expect(text).toContain("Answer in Korean");
    expect(text).toContain("internally in English");
    expect(text).toContain("unless explicitly requested otherwise");
    expect(text).toContain("latest request");
    expect(text).toContain("<original_user_request>");
    expect(text).toContain("이 논문의 핵심이 뭐야?");
  });

  it("falls back to generic original-language wording when no language is given", () => {
    const text = wrapLatestUserMessageForLanguageBridge("What is this?");
    expect(text).toContain("original input language");
    expect(text).toContain("<original_user_request>");
    expect(text).toContain("What is this?");
  });

  it("adds an edit intent instruction only for editable selections", () => {
    expect(editableSelectionInstruction(false)).toBe("");
    const text = editableSelectionInstruction(true);
    expect(text).toContain("selected Markdown lines");
    expect(text).toContain("ai-agent-edit");
    expect(text).not.toContain("<open_markdown_edit_targets>");
    expect(text).toContain("Answer questions without edits");
  });

  it("adds edit instructions for open Markdown targets even without a Markdown line selection", () => {
    const text = editableSelectionInstruction(false, true);
    expect(text).toContain("<open_markdown_edit_targets>");
    expect(text).toContain("every match");
    expect(text).toContain("HTML");
    expect(text).toContain("PDF");
    expect(text).toContain("ai-agent-edit");
  });
});

describe("getEditLoopContract", () => {
  it("instructs the agent to emit the four canonical phase markers in order", () => {
    const text = getEditLoopContract();
    expect(text).toContain("[[PHASE:ANALYSED]]");
    expect(text).toContain("[[PHASE:REVIEWED]]");
    expect(text).toContain("[[PHASE:UPDATED]]");
    // The example must be a valid template for the parser used by the sidebar.
    expect(validateEditLoop(text)).toEqual({ ok: true, hasEdits: true, missing: [] });
    expect(text).toContain('```ai-agent-edit filepath="');
    expect(text).toMatch(/<<<< SEARCH\n[^\n]+\n==== REPLACE\n[^\n]+\n>>>>\n```/);
  });

  it("places the first REVIEWED before UPDATED and a second REVIEWED after it", () => {
    const text = getEditLoopContract();
    const firstReviewed = text.indexOf("[[PHASE:REVIEWED]]");
    const updated = text.indexOf("[[PHASE:UPDATED]]");
    const lastReviewed = text.lastIndexOf("[[PHASE:REVIEWED]]");
    expect(firstReviewed).toBeGreaterThanOrEqual(0);
    expect(firstReviewed).toBeLessThan(updated);
    expect(updated).toBeLessThan(lastReviewed);
  });

  it("does not require the loop for pure question answering", () => {
    const text = getEditLoopContract();
    expect(text.toLowerCase()).toContain("only when you propose");
  });

  it("instructs the agent that edits are proposed, not applied (Bug 4 framing)", () => {
    const text = getEditLoopContract();
    expect(text).toContain("PROPOSED");
    expect(text.toLowerCase()).toContain("pending the user's review");
    expect(text).toContain("not applied");
  });
});

describe("captured Knowledge guidance", () => {
  const prompt = (knowledgeMode: "search" | "research" | "discovery", automaticKnowledge = true) =>
    buildBaseSystemPrompt({ hasExternalIncuratorMcp: true, knowledgeMode, automaticKnowledge });

  it("keeps Search lightweight and does not request automatic secondary MCP queries", () => {
    const text = prompt("search");
    expect(text).toContain("Search mode");
    expect(text).toContain("literal");
    expect(text).not.toMatch(/curator_check_workspace|curator_query|hypothesis/i);
  });

  it("requires primary evidence, comparable conditions and honest gaps in both deep modes", () => {
    for (const mode of ["research", "discovery"] as const) {
      const text = prompt(mode);
      expect(text).toContain("project observation");
      expect(text).toContain("primary passage");
      expect(text).toContain("missing");
      expect(text).toContain("conditions");
      expect(text).toContain("curator_fetch_context");
    }
    expect(prompt("research")).not.toContain("Discovery mode");
  });

  it("uses sufficient evidence directly while comparing exceptions before any claim of difference", () => {
    for (const mode of ["research", "discovery"] as const) {
      expect(prompt(mode)).toContain("Related condition");
      expect(prompt(mode)).toContain("independent checks");
      expect(prompt(mode)).toContain("explicit verification");
    }
    expect(prompt("search")).not.toContain("Related condition");
    expect(prompt("research", false)).not.toContain("Related condition");
  });

  it("keeps direct source checks separate from conversation archives in every mode", () => {
    for (const text of [prompt("research", false), prompt("search"), prompt("research"), prompt("discovery")]) {
      expect(text).toContain("Never search chat archives");
      expect(text).toContain("linked sources");
      expect(text).not.toContain("hidden directories");
    }
  });

  it.each(["research", "discovery"] as const)("cites existing passage locators before further checks in %s", (mode) => {
    const text = prompt(mode);
    expect(text).toMatch(/pdf_excerpt.*reference_label.*indexed_page_number/);
    expect(text).toContain("only the displayed text");
    expect(text).toContain("path and line ranges when available");
    expect(text).toContain("do not search for a missing link");
    expect(text).toContain("conflicts");
    expect(prompt(mode, false)).not.toContain("pdf_excerpt");
    expect(prompt("search")).not.toContain("pdf_excerpt");
  });

  it("compares competing mechanisms before choosing a candidate only in Discovery", () => {
    const d = prompt("discovery");
    expect(d).toContain("nearest recorded experiment or proposal");
    expect(d).toContain("different mechanisms");
    expect(d).toContain("vary only one factor");
    expect(d).toContain("different predictions");
    expect(d).not.toContain("stop when supported");
    for (const other of [prompt("research"), prompt("search"), prompt("discovery", false)]) {
      expect(other).not.toContain("different mechanisms");
    }
  });

  it("checks prior work and allows a negative discovery result without promotion", () => {
    const text = prompt("discovery");
    expect(text).toMatch(/already documented/);
    expect(text).toMatch(/matched control.*metric.*reject/);
    expect(text).toContain("no new candidate");
    expect(text).toContain("Never promote");
    expect(prompt("discovery", false)).toBe(buildBaseSystemPrompt({
      automaticKnowledge: false, hasExternalIncuratorMcp: true,
    }));
  });
});
