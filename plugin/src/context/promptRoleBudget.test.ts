import { buildWikilinksBlock } from "./wikilinkResolver";
import { buildCitationsBlock } from "./citationContext";
import { buildWorkspaceNotesBlock } from "./workspaceNotes";
import { buildResolvedReferencesBlock } from "./crossReferenceResolver";
import { buildBaseSystemPrompt, wrapLatestUserMessageForLanguageBridge } from "./systemPrompt";
import { contextPriorityInstruction, type PointerKind } from "./chatContextPriority";
import { buildRecencyAnchor, SIDECHAT_PROFILE } from "./promptRegistry";
import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";
import { join } from "node:path";

/**
 * The prompt must describe the assistant's ROLE, and must stay small.
 *
 * Measured audit (2026-08-09) that motivated this gate. Sentences in the prompt
 * stack, classified by which of the user's three stated duties they serve:
 *
 *   duty                          enabling  limiting
 *   1 read/explain the document      32        13
 *   2 remind me of my own notes       6         3
 *   3 find new value                  4         0
 *
 * Duty 3's four hits were MCP *tool descriptions* — no sentence anywhere said
 * that finding new value is the job. And both sentences mentioning the user's
 * notes cancelled themselves in the same breath ("…connect it to the user's
 * existing notes, **but avoid**…"), while three unhedged prohibitions elsewhere
 * said answer ONLY about the selection. The model complied with the
 * prohibitions, which is exactly what the user complained about.
 *
 * These assertions are budgets and floors, not exact matches, so ordinary
 * wording changes pass and only a drift back toward "wall of prohibitions"
 * fails.
 */

const CONTEXT_DIR = __dirname;
const PROMPT_FILES = [
  "systemPrompt.ts",
  "chatContextPriority.ts",
  "promptRegistry.ts",
  "crossReferenceResolver.ts",
  // v0.56.0: `<resolved_citations>` carries an instructional note of the same
  // shape as crossReferenceResolver's UNRESOLVED_NOTE, which this gate already
  // measures. Leaving it out would have let instruction text grow in a file the
  // ceiling does not see — the gate would keep passing while the assembled
  // prompt grew.
  "citationContext.ts",
] as const;

/** Prompt prose only: long string literals, not identifiers or short fragments. */
/**
 * Strip comments before scanning for string literals.
 *
 * Without this the gate measured the wrong thing in both directions. A quoted
 * phrase inside a JSDoc comment desynced quote-parity for the rest of the file,
 * so `crossReferenceResolver`'s 630-char UNRESOLVED_NOTE — the one load-bearing
 * prohibition in it — vanished from the count entirely, while ~2,600 chars of
 * commentary were attributed to prompt prose in its place. The ceiling then read
 * as 46 chars of headroom when the real figure was nearer 2,000, and a release
 * spent that budget trimming wording to satisfy a number that was measuring
 * comments.
 */
function stripComments(src: string): string {
  return src.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:])\/\/[^\n]*/g, "$1");
}

function promptProse(): string {
  return PROMPT_FILES.map((f) => {
    const src = stripComments(readFileSync(join(CONTEXT_DIR, f), "utf-8"));
    const lits = src.match(/"(?:[^"\\]|\\.)*"/g) ?? [];
    return lits.filter((l) => l.length > 60).map((l) => l.slice(1, -1)).join("");
  }).join("\n");
}

const NEGATIVE =
  /\b(do not|do NOT|don't|never|must not|MUST NOT|avoid|only about|ONLY about)\b/g;

describe("prompt budget", () => {
  it("keeps source labels brief without dropping the evidence", () => {
    const blocks = [
      buildWikilinksBlock([{ target: "Target", path: "Target.md", text: "EVIDENCE" }]),
      buildCitationsBlock([{ num: 1, label: "[1]", entry: "EVIDENCE" }]),
      buildWorkspaceNotesBlock([{ path: "Draft.md", score: 1, snippet: "EVIDENCE" }]),
      buildResolvedReferencesBlock([{
        query: { kind: "equation", label: "EVIDENCE", raw: "Eq. (3)", index: 0 },
        label: "EVIDENCE", confidence: 0, method: "unresolved",
      }]),
    ];
    for (const block of blocks) expect(block).toContain("EVIDENCE");
    const notes = blocks.map(block => block.match(/note="([^"]+)"/)?.[1]);
    expect(notes.every(Boolean)).toBe(true);
    expect(notes.join("").length).toBeLessThan(500);
  });

  it("stays under the size ceiling", () => {
    // Was 20,156 chars before the v0.54.0 re-pose; 15,292 after. The ceiling
    // leaves room for real capability text without room for another wall.
    expect(promptProse().length).toBeLessThanOrEqual(17_000);
  });

  it("stays under the prohibition ceiling", () => {
    // Instruction-following degrades as `do NOT` rules accumulate, and the
    // narration bug was a model complying perfectly with one of them. Was 24
    // before the v0.54.0 re-pose; 23 by this static count.
    //
    expect((promptProse().match(NEGATIVE) ?? []).length).toBeLessThanOrEqual(23);
  });
});

describe("the prompt states the assistant's role", () => {
  it("names reading alongside the user", () => {
    expect(promptProse()).toMatch(/read alongside|pages and figures they have not opened/i);
  });

  it("names reminding the user of their own notes", () => {
    const prose = promptProse();
    expect(prose).toMatch(/remind them what they have already written|their own notes/i);
    // The duty must not be handed back with the other hand in the same clause.
    expect(prose).not.toMatch(/existing notes[^.]{0,80}\bbut avoid\b/i);
    expect(prose).not.toMatch(/existing notes[^.]{0,80}\bbut you MUST NOT\b/i);
  });

  it("names finding new value — the duty that had no instruction at all", () => {
    expect(promptProse()).toMatch(
      /somewhere new|implication, a tension, or a connection/i,
    );
  });

  it("guards the insight from being manufactured", () => {
    // A role instruction to "find connections" without this reads as licence to
    // invent one every turn.
    expect(promptProse()).toMatch(/manufactured insight is worse than none/i);
  });
});

describe("no provenance narration is mandated", () => {
  it("does not order the model to label general knowledge", () => {
    const prose = promptProse();
    // The user quoted our own example sentence back at us:
    //   "The document does not cover this, but based on general knowledge…"
    expect(prose).not.toContain("comes from general knowledge");
    expect(prose).not.toContain("The document does not cover this");
    expect(prose).not.toMatch(/MUST explicitly state that the information/i);
  });
});

describe("rendered instructions with automatic knowledge off", () => {
  it.each(["none", "markdown", "pdf"] as PointerKind[])("only emits relevant %s instructions", (pointers) => {
    const reality = "cli-registry";
    const automaticKnowledge = false;
    const text = [
      buildBaseSystemPrompt({ hasExternalIncuratorMcp: true, automaticKnowledge }),
      contextPriorityInstruction(true, pointers, reality, automaticKnowledge),
      wrapLatestUserMessageForLanguageBridge("이건?", "Korean"),
      buildRecencyAnchor(SIDECHAT_PROFILE, { hasPrimarySelection: true, pointers, reality, automaticKnowledge }),
    ].join("");
    expect(text).not.toMatch(/workspace_notes|read_pdf_page_image|curator_check_workspace|PHASE:/);
    expect(text).toContain("이건?");
    expect(text).toContain("Answer in Korean");
    expect(text.includes("resolved_cross_references")).toBe(pointers === "pdf");
    expect(text.includes("resolved_wikilinks")).toBe(pointers === "markdown");
    expect(text.length).toBeLessThan(pointers === "pdf" ? 3000 : 2400);
  });
});
