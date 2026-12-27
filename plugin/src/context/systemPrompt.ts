import type { KnowledgeMode } from "../types";

/** Static sidebar instructions, before the caller appends the current context. */
export interface BaseSystemPromptOptions {
  /** True when an external 'incurator' MCP server is enabled for agent tools. */
  hasExternalIncuratorMcp: boolean;
  /** False disables automatic prior-knowledge lookup; explicit requests remain usable. */
  automaticKnowledge?: boolean;
  knowledgeMode?: KnowledgeMode;
}

// Use only the captured choice, never a mode inferred from retrieved prose.
// Neither a retrieved summary nor an absent match establishes novelty.
export function knowledgeGuidance(mode?: KnowledgeMode): string {
  if (!mode) return "";
  if (mode === "search") {
    return "Search mode uses literal source and section lookup. Answer directly from relevant evidence. " +
      "Avoid further lookup unless requested. A miss can reflect wording or language. " +
      "For insufficient evidence, identify the gap and suggest Research.";
  }
  // A verified external excerpt intentionally has no vault target. Resolving a
  // link for it can trigger repeated filesystem searches without checking a claim.
  const compare = "Separate each project observation, the paper's primary passage and your inference. " +
    "Compare conditions, measurements and conflicts. Read any Related condition with its cited passage before " +
    "claiming a difference. Prefer current methods. Summaries and graph descriptions are leads. Cite both sources or identify missing evidence. " +
    "A pdf_excerpt is primary evidence for only the displayed text. Cite reference_label and indexed_page_number " +
    "in plain text when no vault link is supplied. Use the supplied note path and line ranges when available. " +
    "Use sufficient excerpts directly and do not search for a missing link. For gaps, conflicts or explicit verification, " +
    "batch independent checks on the specific missing facts. Skip progress narration and repeated reads. ";
  if (mode === "research") return "Research mode. " + compare + "Stop when the comparison is supported.";
  // Having evidence for a mechanism does not establish that it is new.
  // Contrast predictions in the answer pass, with no extra generation
  // or forced alternatives when the user is checking an existing result.
  return "Discovery mode. " + compare +
    "Check what is already documented. If seeking a new hypothesis, compare different mechanisms before " +
    "choosing one. Look for a paper assumption that the implementation changes or a measurement that " +
    "could separate the causes. State what differs from the nearest recorded experiment or proposal. " +
    "Label the hypothesis. Give a matched control, vary only one factor, specify a metric, different predictions " +
    "for the competing explanation and a result that would reject the hypothesis. " +
    "If unsupported or already covered, report no new candidate. " +
    "Novelty is relative only to the checked material. Never promote a proposal to a finding.";
}

const READING_ROLE = "Read alongside the user in Obsidian, including distant pages and figures. ";

// Let the model judge the depth a direct question needs from the request
// and evidence. A short question can still require a proof or several sources.
const KNOWLEDGE_ROLE =
  "Recall their own notes when relevant and connect them to the current document. " +
  "Lead with the result. Add an implication, a tension, or a connection only when useful. ";
const DIRECT_QUESTION_GUIDANCE =
  "\nFor a direct question, show the key equation once when relevant. Explain why the result holds, " +
  "state essential assumptions and cite exact supporting links when available. Usually 2–4 sentences suffice. " +
  "Follow the requested depth and format. Give full detail as needed for proofs, conflicting evidence and complex cases. " +
  "Support labels check citations, not consistency. If sources conflict, compare primary equations with derived claims, " +
  "cite the discrepancy and flag unresolved uncertainty.";

// Reading questions need the write boundary, but only edit-likely turns need
// the full example. Keep a syntax hint for requests the heuristic misses.
const BASE_INSTRUCTIONS =
  "A manufactured insight is worse than none.\nUse Markdown. Put all math in $...$ inline or $$...$$ display, never backticks or backslash delimiters. " +
  "Limit file lookups to relevant notes and linked sources. Never search chat archives, settings, logs or private runtime files for evidence. " +
  "Cite exact supplied vault paths as [[vault/relative/path|label]]. Copy supplied vault_link_target values exactly. " +
  "Omit .md only, keep anchors (#^block before #heading). Never invent a vault path. Use plain text when uncertain.\n" +
  "Suggest edits or settings only on request. Never write files directly. Propose scoped edits in fenced " +
  'ai-agent-edit filepath="note.md" blocks with <<<< SEARCH, ==== REPLACE and >>>> on separate lines.';

const EXTERNAL_INCURATOR_MCP_ADDENDUM =
  "\nFor Incurator tasks start with curator_check_workspace. Pass <incurator_workspace> as workspace_path when available. " +
  "Use supplied evidence first. Fill gaps via curator_fetch_context or search_curator, curator_query only for explicit synthesis. " +
  "For PDF chapters use curator_get_pdf_toc then curator_get_pdf_context with page_num and radius=0.";

const KNOWLEDGE_OFF_ADDENDUM =
  "\nAutomatic prior-knowledge lookup is off. Follow document references and links. " +
  "Search the vault or use retrieval only when the user explicitly asks.";

export function buildBaseSystemPrompt(opts: BaseSystemPromptOptions): string {
  if (opts.automaticKnowledge === false) {
    return READING_ROLE + "Answer first, then add a real implication, a tension, or a connection. " +
      BASE_INSTRUCTIONS + KNOWLEDGE_OFF_ADDENDUM;
  }
  let text = READING_ROLE + KNOWLEDGE_ROLE + BASE_INSTRUCTIONS + DIRECT_QUESTION_GUIDANCE;
  if (opts.knowledgeMode) text += "\n" + knowledgeGuidance(opts.knowledgeMode);
  if (opts.hasExternalIncuratorMcp && opts.knowledgeMode !== "search") text += EXTERNAL_INCURATOR_MCP_ADDENDUM;
  return text;
}

/** Keep the language decision beside its request so history and notes cannot override it. */
export function wrapLatestUserMessageForLanguageBridge(content: string, inputLanguage?: string): string {
  const target = inputLanguage?.trim() || "the original input language";
  return (
    "<language_bridge>\n" +
    "Reason, search and prepare tool arguments internally in English. " +
    `Answer in ${target} unless explicitly requested otherwise in the latest request.\n` +
    "</language_bridge>\n\n<original_user_request>\n" + content + "\n</original_user_request>"
  );
}

/** Append last on edit-likely turns. The validator reads the exact line-leading markers. */
export function getEditLoopContract(): string {
  return (
    "Only when you propose edits, use these markers in order with explanations in the user's language:\n" +
    "[[PHASE:ANALYSED]] State intent and scope.\n" +
    "[[PHASE:REVIEWED]] Check risks and what to preserve.\n" +
    "[[PHASE:UPDATED]] Put all changes here, one block per file and location:\n" +
    '```ai-agent-edit filepath="path/to/file.md"\n' +
    "<<<< SEARCH\nExact existing lines\n==== REPLACE\nMinimal replacement\n>>>>\n```\n" +
    "[[PHASE:REVIEWED]] Check scope and correctness. Changes are PROPOSED, pending the user's review in Diff Viewer, not applied."
  );
}

export function editableSelectionInstruction(hasEditableSelection: boolean, hasOpenMarkdownEditTarget = false): string {
  if (!hasEditableSelection && !hasOpenMarkdownEditTarget) return "";
  const target = hasEditableSelection ? "selected Markdown lines" : "open Markdown file";
  const openFile = hasOpenMarkdownEditTarget
    ? " Use <open_markdown_edit_targets> for the file, a PDF selection as a clue. For global edits find every match."
    : "";
  return `For requested changes to the ${target}, use ai-agent-edit. Preserve HTML and Markdown syntax. Answer questions without edits.` + openFile;
}
