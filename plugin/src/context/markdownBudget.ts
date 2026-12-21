import type { LLMMessage } from "../types";
import { selectNoteWindow } from "./noteWindow";

/** The part already holds the file label. Only the provider copy is filled in. */
export interface MarkdownPassage {
  part: { type: "text"; text: string };
  source: string;
  key: string;
  kind: "live" | "primary" | "pin";
  selection?: string;
  reference?: { content: string; lineStart?: number };
  current?: boolean;
  /** Optional local topic for an unambiguous same-note follow-up. */
  question?: string;
}

const focus = (text: string) => `<primary_focus_selection>\n${text}\n</primary_focus_selection>`;
const background = (text: string) => `<background_reference_only>\n${text}\n</background_reference_only>`;

// An excerpt can have a different script from the document as a whole.
// UTF-8 needs at most three bytes per UTF-16 unit, including surrogate pairs.
// Try the requested width first to keep short highlights and ASCII intact.
function excerpt(source: string, bytes: number, question: string, selection?: string, lineStart?: number): string {
  const atWidth = (budget: number) => selectNoteWindow(source, { budget, question, selection, lineStart });
  const text = atWidth(bytes);
  return Buffer.byteLength(text) <= bytes ? text : atWidth(Math.floor(bytes / 3));
}

function renderPassage(note: MarkdownPassage, bytes: number, question: string): string {
  const { source, selection, kind } = note;
  if (bytes < 80 && Buffer.byteLength(source) > bytes) {
    if (selection && Buffer.byteLength(selection) <= bytes) return focus(selection);
    return "[Markdown omitted for space]";
  }
  // A large highlight is itself the search domain. Never concatenate the
  // original selection again after fitting a window (especially Select All).
  if (selection && Buffer.byteLength(selection) > bytes) {
    return focus(excerpt(selection, bytes, question));
  }
  // A line reference already has a separate primary block. Use it to place
  // the live background without marking the same text as a second focus.
  const body = excerpt(source, bytes, question, selection ?? note.reference?.content, note.reference?.lineStart);
  if (kind === "primary") return focus(body);
  if (kind === "pin") return body;
  if (!selection) return background(body);
  if (body.includes(selection)) {
    return background(body.replace(selection, () => "\n" + focus(selection) + "\n"));
  }
  // A rendered highlight may differ from the raw source. Keep its literal
  // text even if the Markdown matcher cannot place it in the selected window.
  const room = bytes - Buffer.byteLength(selection);
  return focus(selection) + (room >= 80 ? "\n" + background(excerpt(source, room, question)) : "");
}

/** Allocate only after replay, non-Markdown evidence and the question are fixed. */
export function fitMarkdownPassages(
  messages: LLMMessage[], passages: MarkdownPassage[], question: string, contextLimit: number,
  budget = Math.floor(contextLimit * 0.75)
): void {
  if (!passages.length) return;

  // Treat a UTF-8 byte as a conservative token estimate. Reserve a quarter
  // for generation, tool instructions and provider overhead. Keep the
  // dialogue intact even when this estimate alone exhausts the allowance.
  let fixed = 0;
  for (const {content} of messages) {
    fixed += 24; // role and separators
    if (typeof content === "string") fixed += Buffer.byteLength(content);
    else for (const part of content) {
      fixed += part.type === "text" ? Buffer.byteLength(part.text) + 2 : 2048;
    }
  }
  // Even a conversation that exceeds the conservative byte estimate may
  // fit the actual tokenizer. Leave one small shared excerpt in that case.
  let room = Math.max(1024, Math.min(96000, budget - fixed - 160 * passages.length));
  // The live parts are registered before explicit attachments. If the
  // identical source fits as one, charge it once. Otherwise the independent
  // pin still gets its own question window, even with a different highlight.
  const groups = new Map<MarkdownPassage, MarkdownPassage[]>();
  const live = new Map<string, MarkdownPassage>();
  for (const note of passages) {
    const tab = live.get(note.key);
    if (tab && tab.source === note.source && (!tab.selection || tab.source.includes(tab.selection))) {
      groups.get(tab)!.push(note);
      continue;
    }
    groups.set(note, [note]);
    if (note.kind === "live" && Buffer.byteLength(note.source) <= contextLimit) live.set(note.key, note);
  }
  // Current focus gets first claim on a small literal excerpt. Historical
  // selections are evidence for past turns and must not take this priority.
  const ranked = [...groups].map(([owner, copies]) => {
    const size = Buffer.byteLength(owner.source);
    const primary = copies.some(note => note.current && note.kind === "primary");
    // Current notes retain a small search window even with many old revisions.
    const current = owner.kind === "live" || copies.some(note => note.current);
    const reserve = current ? Math.max(320, primary ? size : Buffer.byteLength(owner.selection ?? "")) : 0;
    const priority = primary || owner.selection ? 0 : current ? 1 : 2;
    return {owner, copies, size, reserve, priority};
  }).sort((a, b) => a.priority - b.priority || a.size - b.size);

  let focused = ranked.filter(item => item.reserve).length;
  for (const [i, {owner, copies, size, reserve}] of ranked.entries()) {
    const share = Math.floor(room / (ranked.length - i));
    // A select-all must still leave room for the other documents. Hold
    // at most one short passage per highlight before applying fair shares.
    const bytes = Math.max(share, Math.min(reserve * copies.length, 2048, Math.floor(room / (focused + 1))));
    if (reserve) focused--;
    const separate = size > bytes;
    const width = separate ? Math.floor(bytes / copies.length) : bytes;
    for (const note of copies) {
      if (note !== owner && !separate) {
        const pointer = "[See live tab]";
        note.part.text += note.kind === "primary" ? focus(pointer) : pointer;
      } else {
        const limit = note.kind === "live" ? Math.min(contextLimit, width) : width;
        note.part.text += renderPassage(note, limit, note.question ?? question);
      }
    }
    room -= Math.min(bytes, size + Buffer.byteLength(owner.selection ?? ""));
  }
}
