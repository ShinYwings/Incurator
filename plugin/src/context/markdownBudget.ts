import type { LLMMessage } from "../types";
import { selectNoteWindow } from "./noteWindow";

/** The part already holds the file label. Only the provider copy is filled in. */
export interface MarkdownPassage {
  part: { type: "text"; text: string };
  source: string;
  key: string;
  kind: "live" | "primary" | "pin";
  selection?: string;
}

const focus = (text: string) => `<primary_focus_selection>\n${text}\n</primary_focus_selection>`;
const background = (text: string) => `<background_reference_only>\n${text}\n</background_reference_only>`;

// An excerpt can have a different script from the document as a whole.
// UTF-8 needs at most three bytes per UTF-16 unit, including surrogate pairs.
// Try the requested width first to keep short highlights and ASCII intact.
function excerpt(source: string, bytes: number, question: string, selection?: string): string {
  const atWidth = (budget: number) => selectNoteWindow(source, { budget, question, selection });
  const text = atWidth(bytes);
  return Buffer.byteLength(text) <= bytes ? text : atWidth(Math.floor(bytes / 3));
}

function renderPassage(note: MarkdownPassage, bytes: number, question: string): string {
  const { source, selection, kind } = note;
  if (bytes < 80 && Buffer.byteLength(source) > bytes) return "[Markdown omitted for space]";
  // A large highlight is itself the search domain. Never concatenate the
  // original selection again after fitting a window (especially Select All).
  if (selection && Buffer.byteLength(selection) > bytes) {
    return focus(excerpt(selection, bytes, question));
  }
  const body = excerpt(source, bytes, question, selection);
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
  messages: LLMMessage[], passages: MarkdownPassage[], question: string, contextLimit: number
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
  let room = Math.max(1024, Math.min(96000, Math.floor(contextLimit * 0.75) - fixed - 160 * passages.length));
  const sizes = passages.map(note => ({ note, size: Buffer.byteLength(note.source) }));
  // Fill short notes first, then split the remainder across long sources.
  // Only a complete editor body can replace an independent explicit pin.
  const complete = new Map<string, string>();
  sizes.sort((a, b) => a.size - b.size);
  for (const [i, {note, size}] of sizes.entries()) {
    if (note.kind === "pin" && complete.get(note.key) === note.source) {
      note.part.text += "[See live tab]";
      continue;
    }
    const share = Math.floor(room / (sizes.length - i));
    const bytes = note.kind === "live" ? Math.min(contextLimit, share) : share;
    const rendered = renderPassage(note, bytes, question);
    note.part.text += rendered;
    if (note.kind === "live" && size <= bytes && (!note.selection || note.source.includes(note.selection))) {
      complete.set(note.key, note.source);
    }
    room -= Math.min(share, Buffer.byteLength(rendered));
  }
}
