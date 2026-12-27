import {
  escapeAttribute,
  type prepareCuratorContextPack,
  formatOutline,
  formatPdfWindow,
  truncateForProviderContext,
} from "./providerContextFormat";
import { contextPriorityInstruction } from "./chatContextPriority";
import { KNOWLEDGE_UNAVAILABLE } from "./providerContextPolicy";
import { resolveSelectionReferences } from "./pdfReferenceContext";
import { buildResolvedReferencesBlock, quotedPagePrefixes } from "./crossReferenceResolver";
import { selectNoteWindow } from "./noteWindow";
import { buildRetrievalQuery, isReferentialFollowup, markdownFollowupQuestion } from "./questionContext";
import { fitTurnBudget } from "./turnBudget";
import {
  buildRecencyAnchor,
  POPOVER_PROFILE,
  surfaceToolReality,
} from "./promptRegistry";
import { knowledgeGuidance } from "./systemPrompt";
import type { ActiveContext, ContextRef, KnowledgeMode, LLMMessage, PdfWindowPage } from "../types";

export interface QuickQueryTurn {
  question: string;
  answer: string;
  filePath?: string;
}

export type VaultEvidenceBlock = string | ReturnType<typeof prepareCuratorContextPack>;

export interface QuickQueryMessageArgs {
  selectedText: string;
  question: string;
  knowledgeMode?: KnowledgeMode;
  /**
   * The provider this turn will actually run on.
   *
   * Decides whether the prompt may promise the local page reader, because that
   * reader is only injected on the API path. Omitted means CLI — the restrictive
   * wording — so a caller that forgets cannot resurrect the promise of a tool
   * that is not actually there.
   */
  provider?: string;
  activeContext?: ActiveContext;
  previousTurns?: QuickQueryTurn[];
  maxBackgroundLength?: number;
  /** Pre-resolved cross-references block (from async resolution with page fetch).
   *  When provided, skips the synchronous inline resolution so the async result is used. */
  resolvedReferencesBlock?: string;
  /** Source pages behind the asynchronous resolver's exact quotations. */
  quotedPages?: ReturnType<typeof quotedPagePrefixes>;
  /**
   * Notes the reader's own text links to, already followed and read.
   *
   * A note's `[[link]]` is a paper's `[12]`. Papers have had a citation resolver
   * since v0.56.0; notes had none, so a question about a linked note was answered
   * from its title. Resolved BEFORE the turn like every other pointer, because
   * the CLI path injects no tools and cannot go and get it mid-answer.
   */
  resolvedWikilinksBlock?: string;
  quotedSections?: string[];
  /** Pinned context refs from the sidechat (purple pins). Injected as read-only
   *  background so the popover can search/use them without changing tool policy. */
  pinnedContextRefs?: ContextRef[];
  /** Vault-wide evidence for the question, resolved BEFORE the turn (§4.2) and
   *  formatted by the same `prepareCuratorContextPack` the sidechat uses.
   *
   *  Duty 2 — "remind me what I wrote" — needs the reader's OTHER notes, and the
   *  popover had no vault retrieval on its path at all: it assembled from the
   *  selection, the current file's outline, pinned refs and citation resolution,
   *  and `IncuratorClient.curatorQuery` had zero callers anywhere. Measured live:
   *  asking "이 제약이 무슨 뜻이야? 내가 쓴 다른 노트 중 관련된 게 있어?" surfaced
   *  only sections of the SAME note, while the vault held 21 published sources
   *  matching the topic. Pre-resolved here rather than fetched by the model:
   *  §2 forbids giving the popover tools, and §4.2 forbids making it chase. */
  vaultEvidenceBlock?: VaultEvidenceBlock;
}

const DEFAULT_BACKGROUND_LIMIT = 12000;
/**
 * Characters one popover turn may spend on everything the reader did not type.
 *
 * Generous on purpose — the point is not frugality, it is that a ceiling exists
 * at all. Without one the per-block caps were additive and the selection had no
 * share of the result.
 */
const DEFAULT_TURN_BUDGET = 36000;
const FOLLOWUP_TURN_LIMIT = 3;
const FOLLOWUP_TEXT_LIMIT = 4000;

export function buildPrimarySelectionBlock(selectedText: string): string {
  return `<primary_focus_selection>\n${selectedText.trim()}\n</primary_focus_selection>`;
}

export function buildMarkdownOutline(markdown: string, budget = 4000): string {
  // An ATX heading can itself be longer than the whole provider allowance.
  // Bound both title size and total outline before appending the excerpt.
  const lines: string[] = [];
  for (const [, marks, raw] of markdown.matchAll(/^(#{1,6})[ \t]+([^\r\n]+)/gm)) {
    const title = raw.length > 160
      ? raw.slice(0, 159).replace(/[\uD800-\uDBFF]$/, "") + "…"
      : raw.replace(/\s+#*\s*$/, "").trim();
    if (!title) continue;
    const line = `${"  ".repeat(marks.length - 1)}- ${title}`;
    if (line.length > budget) break;
    lines.push(line);
    budget -= line.length + 1;
    if (lines.length === 80) break;
  }
  return lines.join("\n");
}

export function buildActiveBackgroundContext(
  activeCtx: ActiveContext | undefined,
  options: {
    selectedText?: string;
    question?: string;
    maxBackgroundLength?: number;
    quotedPages?: ReturnType<typeof quotedPagePrefixes>;
    quotedSections?: string[];
  } = {}
): string {
  if (!activeCtx) return "";
  const maxLength = options.maxBackgroundLength ?? DEFAULT_BACKGROUND_LIMIT;
  const sections: string[] = [];
  const label = activeCtx.displayName || activeCtx.filePath || "active view";

  if (activeCtx.viewType === "markdown" && activeCtx.fileContent?.trim()) {
    const outline = buildMarkdownOutline(activeCtx.fileContent, Math.min(4000, Math.floor(maxLength / 4)));
    if (outline) {
      sections.push(
        `<markdown_outline document="${escapeAttribute(label)}">\n${outline}\n</markdown_outline>`
      );
    }

    const path = activeCtx.filePath ? ` path="${escapeAttribute(activeCtx.filePath)}"` : "";
    // Find the reader's window before replacing any spans, so a reference
    // cannot shift the highlight or expand the original context budget.
    let excerpt = selectNoteWindow(activeCtx.fileContent, {
      budget: Math.floor(maxLength / 2),
      question: options.question,
      selection: options.selectedText,
    });
    const marker = "[Section quoted in resolved wikilinks]";
    for (const section of options.quotedSections ?? []) {
      const at = activeCtx.fileContent.indexOf(section);
      if (section.length > marker.length && at !== -1 && at === activeCtx.fileContent.lastIndexOf(section)) {
        excerpt = excerpt.replace(section, marker);
      }
    }
    sections.push(
      `<active_markdown document="${escapeAttribute(label)}"${path}>\n` +
        `<background_reference_only>\n` +
        `${excerpt}\n` +
        `</background_reference_only>\n` +
        `</active_markdown>`
    );
  }

  const pdf = activeCtx.pdfPage;
  if (activeCtx.viewType === "pdf" && pdf) {
    const doc = pdf.documentName || activeCtx.displayName || activeCtx.filePath || "active PDF";
    // A prepared backend page can disagree with the captured viewer. Match
    // the entire source first, then remove just the quoted range from the
    // already clipped window. Preserve the page heading and remaining tail.
    const project = (page: PdfWindowPage, excerpt: string) => {
      const quote = options.quotedPages?.get(page.pageNum);
      if (!quote || quote.text !== page.text || !excerpt.trimStart().startsWith(quote.prefix)) return excerpt;
      return "[Opening quoted in resolved references]\n" + excerpt.trimStart().slice(quote.prefix.length);
    };
    if (pdf.windowPages?.length) {
      sections.push(
        `<pdf_window document="${escapeAttribute(doc)}" current_page="${pdf.pageNum}">\n` +
          `${formatPdfWindow(pdf.windowPages, project)}\n` +
          `</pdf_window>`
      );
    } else if (pdf.text?.trim()) {
      sections.push(
        `<pdf_page document="${escapeAttribute(doc)}" page="${pdf.pageNum}">\n` +
          `<background_reference_only>\n` +
          `${project(pdf, truncateForProviderContext(pdf.text, Math.floor(maxLength / 2)))}\n` +
          `</background_reference_only>\n` +
          `</pdf_page>`
      );
    }
    if (pdf.outline?.length) {
      sections.push(
        `<document_outline document="${escapeAttribute(doc)}">\n${formatOutline(pdf.outline, pdf.pageNum)}\n</document_outline>`
      );
    }
  }

  return truncateForProviderContext(sections.join("\n\n"), maxLength);
}

export function buildEphemeralFollowupContext(
  turns: QuickQueryTurn[] | undefined,
  budget = FOLLOWUP_TEXT_LIMIT
): string {
  const relevant = (turns ?? []).slice(-FOLLOWUP_TURN_LIMIT);
  if (relevant.length === 0) return "";
  const open = "<quick_query_followups>\n";
  const close = "\n</quick_query_followups>";
  let room = Math.min(budget, FOLLOWUP_TEXT_LIMIT) - open.length - close.length;
  const kept: string[] = [];
  const clip = (s: string, limit: number) => s.length <= limit ? s : s.slice(0, limit - 1) + "…";
  // Reserve the most recent pair first. If a pair straddles the limit,
  // divide the remaining space in the same 800:1200 ratio and let a short
  // question or answer donate its spare space to the other half.
  for (let i = relevant.length - 1; i >= 0; --i) {
    const question = relevant[i].question.trim();
    const answer = relevant[i].answer.trim();
    const heading = `### Turn ${i + 1}\nUser: `;
    const separator = "\nAssistant: ";
    const available = room - heading.length - separator.length;
    if (available < 80) break;
    const qLimit = Math.min(800, Math.max(Math.floor(available * 0.4), available - answer.length));
    const q = clip(question, qLimit);
    const a = clip(answer, Math.min(1200, available - q.length));
    const pair = heading + q + separator + a;
    kept.unshift(pair);
    room -= pair.length + 2;
  }
  return kept.length ? open + kept.join("\n\n") + close : "";
}

const PINNED_SOURCE_LIMIT = 6000;

/**
 * Format sidechat pinned context refs as a background block for the popover.
 * Each pinned source is wrapped with its label so the LLM can cite it.
 */
export function buildPinnedSourcesBlock(refs: ContextRef[] | undefined, question?: string): string {
  const pinned = (refs ?? []).filter((r) => r.isPinned && r.includeInPrompt !== false && r.content?.trim());
  if (pinned.length === 0) return "";
  const entries = pinned.map((ref) => {
    const label = escapeAttribute(ref.label || ref.filePath || "pinned source");
    // The same distant passage must be reachable when a note is pinned.
    const budget = Math.floor(PINNED_SOURCE_LIMIT / pinned.length);
    const markdown = ref.type === "file" && (ref.sourceViewType === "markdown" || /\.md$/i.test(ref.filePath || ref.label));
    const content = markdown && question
      ? selectNoteWindow(ref.content, { budget, question })
      : truncateForProviderContext(ref.content.trim(), budget);
    return `<pinned_source label="${label}">\n${content}\n</pinned_source>`;
  });
  return `<pinned_sources>\n${entries.join("\n")}\n</pinned_sources>`;
}

/** Retrieval query for the popover's pre-turn vault fetch.
 *
 * The question alone is not enough, and shipping it that way made the fix look
 * like it had failed. A popover question is usually deictic — "이 제약이 무슨
 * 뜻이야?", "what does this mean?" — so it carries no topical term at all, and
 * the topic lives in the SELECTION. Measured against the live vault: the question
 * alone returned **0 evidence items from 0 sources**; the selection prepended to
 * it returned **35 items across 9 sources**.
 *
 * The selection is capped because a drag can span a page: retrieval needs the
 * subject, not the whole passage. */
export {
  RETRIEVAL_SELECTION_CHARS as QUICK_QUERY_RETRIEVAL_SELECTION_CHARS,
  buildRetrievalQuery as buildQuickQueryRetrievalQuery,
} from "./questionContext";

export function buildQuickQueryMessages(args: QuickQueryMessageArgs): LLMMessage[] {
  // Fail closed: no provider named means the restrictive wording. Promising a
  // page reader that is not injected is what sent the model looking for a URL
  // tool it was not allowed to use.
  const reality = surfaceToolReality(args.provider ?? "");
  const followups = buildEphemeralFollowupContext(args.previousTurns);

  const inline = args.resolvedReferencesBlock === undefined
    ? resolveSelectionReferences([args.selectedText, args.question].join("\n"), args.activeContext?.pdfPage)
    : undefined;
  const resolvedReferencesBlock = args.resolvedReferencesBlock ?? buildResolvedReferencesBlock(inline ?? []);

  // A pin can be another file. Only the current highlight can supply a
  // missing subject there. Keep the prior user topic on its original note.
  const pinQuestion = isReferentialFollowup(args.question)
    ? buildRetrievalQuery(args.selectedText, args.question) : args.question;
  const pinnedBlock = buildPinnedSourcesBlock(args.pinnedContextRefs, pinQuestion);

  // A pre-resolved reference can outlive its viewer. Select the instruction
  // from the captured material, and leave the tool boundary to the pinned end.
  const pointers = args.activeContext?.pdfPage || resolvedReferencesBlock
    ? "pdf"
    : args.activeContext?.viewType === "markdown" || args.resolvedWikilinksBlock
      ? "markdown"
      : "none";
  const selection = buildPrimarySelectionBlock(args.selectedText);
  const question = `Question: ${args.question}`;
  const anchor = buildRecencyAnchor(POPOVER_PROFILE, { hasPrimarySelection: true, pointers, reality });
  const evidence = args.vaultEvidenceBlock;
  // Keep a failure notice even if independent results cannot fit. A plain
  // string has no trusted item boundaries, so it can only be kept whole.
  const prepared = typeof evidence === "object" ? evidence : undefined;
  const lookupStatus = evidence === KNOWLEDGE_UNAVAILABLE ? evidence : prepared?.status ?? "";
  const vaultEvidenceBlock = typeof evidence === "string" && !lookupStatus ? evidence : prepared?.text ?? "";
  // References are the first optional block. Never point to them if the
  // pinned material could make the fitter drop or clip their text.
  const afterReferences = DEFAULT_TURN_BUDGET - selection.length - question.length - anchor.length
    - resolvedReferencesBlock.length - lookupStatus.length;
  const background = buildActiveBackgroundContext(args.activeContext, {
    selectedText: args.selectedText,
    question: markdownFollowupQuestion(
      args.question, args.activeContext?.filePath, args.previousTurns?.[args.previousTurns.length - 1]
    ),
    maxBackgroundLength: args.maxBackgroundLength,
    quotedPages: afterReferences >= 0
      ? inline ? quotedPagePrefixes(inline, args.activeContext?.pdfPage?.windowPages) : args.quotedPages
      : undefined,
    quotedSections: args.resolvedWikilinksBlock && args.resolvedWikilinksBlock.length <= afterReferences
      ? args.quotedSections : undefined,
  });
  // Fitted against ONE budget, in priority order. Every block used to carry its
  // own independent cap and know about no other, so stacking them near their
  // limits put a measured 102-character selection inside a 53,000-character turn
  // — 0.19%, outweighed by the vault evidence alone by about 206x. A popover
  // question is usually deictic, so the selection IS the subject and is short by
  // construction; nothing shrank the supporting material to match.
  //
  // Priority is by how directly the reader asked for the thing: what they
  // highlighted, then what they pointed at, then the document around it, then
  // what the vault volunteered without being asked.
  const blocks = fitTurnBudget(
    [
      {
        text: selection,
        priority: 0,
        pinned: true,
        label: "selection",
      },
      { text: resolvedReferencesBlock, priority: 1, label: "resolved references" },
      { text: args.resolvedWikilinksBlock ?? "", priority: 1, label: "linked notes" },
      {
        text: background
          ? `<quick_query_background>\n${background}\n</quick_query_background>`
          : "",
        priority: 2,
        label: "the open document",
      },
      { text: pinnedBlock, priority: 3, label: "pinned sources" },
      { text: lookupStatus, priority: 0, pinned: Boolean(lookupStatus), label: "lookup status" },
      {
        text: vaultEvidenceBlock, priority: 4, label: "vault evidence",
        fit: prepared?.fit ?? (() => ""),
      },
      {
        text: followups,
        priority: 1,
        label: "earlier turns",
        fit: room => buildEphemeralFollowupContext(args.previousTurns, room),
      },
      {
        text: question,
        priority: 0,
        pinned: true,
        label: "question",
      },
      {
        text: anchor,
        priority: 0,
        pinned: true,
        label: "invariants",
      },
    ],
    DEFAULT_TURN_BUDGET
  );

  // Inspect only plugin-generated block prefixes, including clipped blocks.
  // A note containing a tag in its body cannot insert a policy instruction.
  const systemText = [
    "Read-only Obsidian assistant. Answer briefly in the question's language, focusing on the primary selected passage.",
    knowledgeGuidance(args.knowledgeMode),
    "Positions (위쪽, below) refer to content WITHIN the current document.",
    blocks.some(block => block.startsWith("<pinned_sources>")) && "Use relevant <pinned_sources>.",
    blocks.some(block => block.startsWith("<quick_query_followups>")) && "Follow-ups belong to the same popover.",
    blocks.some(block => block.startsWith("<incurator_evidence_pack")) && "Use relevant <incurator_evidence_pack> from the reader's own vault and name the note.",
    // Quick Query can carry a vault pack, never the sidebar workspace-note block.
    `<context_priority>\n${contextPriorityInstruction(true, pointers, reality, false)}\n</context_priority>`,
  ].filter(Boolean).join("\n");

  return [
    { role: "system", content: systemText },
    { role: "user", content: blocks.join("\n\n") },
  ];
}
