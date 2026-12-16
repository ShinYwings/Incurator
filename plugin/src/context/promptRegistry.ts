/**
 * Shared, surface-aware prompt blocks (v0.19.0).
 *
 * Both the chat sidebar and the Quick Query popover assemble their prompts from
 * these composable blocks so that security-critical rules — MCP tool scope,
 * filesystem boundaries, and read-only constraints — can never silently diverge
 * between the two surfaces again. Every block is a pure function so the assembly
 * is fully unit-testable without instantiating either UI surface.
 *
 * This module has no runtime imports: it sits at the bottom of the dependency
 * graph so both the prompt builders (`systemPrompt.ts`, `quickQueryContext.ts`)
 * and the LLM client (`agent/llmClient.ts`) can consume it without cycles.
 */
import type { PointerKind } from "./chatContextPriority";

/**
 * Which tool families may be injected for a given call.
 *
 * - "auto"       => MCP tools and local tools (chat sidebar).
 * - "local-only" => NO MCP tools, but the plugin-executed local PDF reader is
 *                   allowed (Quick Query popover, v0.41.0). The zero-MCP
 *                   guarantee of v0.19.0 is unchanged; only the plugin's own
 *                   bounded, read-only page reader is added.
 * - "none"       => no tools of any family. Retained as the hard-off value.
 *
 * Consumers MUST handle this union exhaustively (a `never`-typed default), so
 * that adding a value is a compile error rather than a silent grant.
 */
export type ToolPolicy = "auto" | "none" | "local-only";

export interface SurfaceProfile {
  surface: "sidechat" | "popover";
  /**
   * "none" => no tools at all; "local-only" => local PDF reader only, still no
   * MCP tools and no filesystem or script access (used by ephemeral surfaces
   * such as the popover).
   */
  toolPolicy: ToolPolicy;
  /** Whether `ai-agent-edit` proposals are permitted on this surface. */
  allowEdits: boolean;
}

/** Main chat sidebar: full agent capabilities within the allowed roots. */
export const SIDECHAT_PROFILE: SurfaceProfile = {
  surface: "sidechat",
  toolPolicy: "auto",
  allowEdits: true,
};

/** Quick Query popover: ephemeral, read-only, zero side effects. */
export const POPOVER_PROFILE: SurfaceProfile = {
  surface: "popover",
  toolPolicy: "local-only",
  allowEdits: false,
};

/**
 * The single canonical filesystem / tool boundary rule. Both surfaces source
 * their boundary wording here, so a fix lands on both by construction.
 */
/**
 * What the surface can actually reach, for the provider in hand.
 *
 * `ToolPolicy` says what the plugin INTENDS to hand out. That is not the same as
 * what the model ends up holding, and until v0.77.0 the popover's prompt stated
 * the intent as though it were the fact — with two errors pointing the same way:
 *
 *  - It promised "you may fetch a page of that document by number". But
 *    `shouldInjectLocalTools` returns false whenever `useCli` is true, for every
 *    policy, and every provider except ollama/deepseek routes through a CLI. On
 *    the surface the bug was reported from, that tool was never there.
 *  - It claimed "NO MCP tools". True for API providers, where the plugin decides
 *    injection. False for `agy`, which reads its own registry — `syncAgyMcpConfig`
 *    runs unconditionally and the ephemeral flag only empties `--add-dir`.
 *
 * A model promised a page reader that is absent reaches for the nearest
 * substitute, and the nearest substitute is a URL tool that is not in the
 * allow-list. The request was auto-denied and the turn produced nothing, while
 * the answer sat in the paper's own last pages. Reported 2026-08-31.
 *
 * Required, not defaulted: a missed call site should be a compile error rather
 * than a prompt that quietly lies again.
 */
/**
 * The one place that decides which reality a provider is in.
 *
 * Mirrors `LLMClient.shouldUseCli`: everything except ollama and deepseek routes
 * through a CLI subprocess, and a CLI subprocess gets no injected tools and
 * loads its own MCP registry. Kept here, beside the wording it governs, so the
 * prompt and the routing cannot drift apart silently — which is exactly what
 * happened before v0.77.0.
 */
export function surfaceToolReality(provider: string): SurfaceToolReality {
  return provider === "ollama" || provider === "deepseek"
    ? "plugin-injected"
    : "cli-registry";
}

export type SurfaceToolReality =
  /** API providers: the plugin injects its own readers, and no MCP tools exist. */
  | "plugin-injected"
  /** CLI providers: nothing is injected; the CLI's own MCP registry is what it has. */
  | "cli-registry";

// State the boundary once at the end of the payload. The local reader
// exists only for API providers and only when a PDF is actually available.
export function boundaryConstraints(
  profile: SurfaceProfile,
  reality: SurfaceToolReality,
  pointers: PointerKind
): string {
  switch (profile.toolPolicy) {
    case "none":
      return "NO tools and NO filesystem access. Answer only from supplied material.";
    case "local-only": {
      const reach = reality === "plugin-injected" && pointers === "pdf"
        ? "Only use available readers for the PDF the user already has open. Fetch pages by number and use read_pdf_page_image for equations and figures as pictures."
        : "Use no tools.";
      return "NO filesystem access or MCP. Never list, browse, create, or execute files, scripts, or shell commands, and never invent folder, file, or directory names. " +
        reach + " Answer from the provided context first, then general knowledge if needed.";
    }
    case "auto":
      return "Limit tools, files and commands to allowed roots (the vault, configured Zotero folder and Zotero library), never run ad-hoc scripts. " +
        "The active file and page indicate location, not what they asked about. Stay on topic.";
    default: {
      const exhaustive: never = profile.toolPolicy;
      return exhaustive;
    }
  }
}

export interface RecencyAnchorOptions {
  hasPrimarySelection: boolean;
  reality: SurfaceToolReality;
  pointers: PointerKind;
  automaticKnowledge?: boolean;
}

/**
 * Keep the latest selection and tool scope after the question. In a long
 * session an older whole-document task must not replace the current focus.
 */
export function buildRecencyAnchor(
  profile: SurfaceProfile,
  opts: RecencyAnchorOptions
): string {
  const lines: string[] = ["<critical_invariants>"];
  if (opts.hasPrimarySelection) {
    lines.push("Answer ONLY about the <primary_focus_selection> or its target. Whole-document work requires an explicit request.");
    if (opts.pointers === "pdf") {
      lines.push("Follow <resolved_cross_references>. Answer about the cited work from its entry in <resolved_citations> or <bibliography_lookup>.");
      const image = opts.reality === "plugin-injected"
        ? "call `read_pdf_page_image` if available, otherwise "
        : "";
      lines.push(`For <unresolved_cross_references> ${image}use supplied evidence.`);
    }
    if (profile.surface === "sidechat" && opts.automaticKnowledge !== false) {
      lines.push("Credit the reader for <workspace_notes>.");
    }
  }
  if (!profile.allowEdits) {
    lines.push("This surface is read-only: do NOT output any ai-agent-edit blocks.");
  }
  lines.push(boundaryConstraints(profile, opts.reality, opts.pointers));
  lines.push("</critical_invariants>");
  return lines.join("\n");
}
