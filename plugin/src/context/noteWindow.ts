/**
 * Choosing which part of a long note to carry into a turn.
 *
 * The active markdown note was cut at its first N characters. On a short note
 * that is the whole file and nothing is lost — which is why the truncation
 * looked correct. On a research note the reader has been adding to for a year it
 * means everything after the opening is absent, and a question about the middle
 * is answered from the top or not at all.
 *
 * The same defect shape as the book outline that showed page 1 to a reader on
 * page 400: truncating from the head is wrong whenever the reader is not at the
 * head. The reader's actions — select a passage, ask a question — say where they
 * are, so the window follows them instead.
 *
 * Search the captured editor text locally. A single heading or a long line
 * can hide an entire paper, including changes that only exist in the editor.
 */

import { withoutKoreanParticle } from "./questionContext";

export interface NoteWindowOptions {
  /** Characters of note text this turn can carry. */
  budget: number;
  /** What the reader typed, when there is one. */
  question?: string;
  /** What the reader highlighted, when there is one. */
  selection?: string;
  /** Original 1-based line of an explicit sidebar range, if still present. */
  lineStart?: number;
  /** Optional output for citations. Capture half-open source offsets before rendering omissions. */
  sourceRanges?: Span[];
}

interface Section {
  heading: string;
  text: string;
}

/** Split on ATX headings; text before the first heading is section zero. */
function sections(markdown: string): Section[] {
  const lines = markdown.split("\n");
  const out: Section[] = [];
  let heading = "";
  let buf: string[] = [];
  const flush = () => {
    const text = buf.join("\n");
    if (text.trim() || heading) {
      out.push({ heading, text });
    }
  };
  for (const line of lines) {
    if (/^#{1,6}\s+/.test(line)) {
      flush();
      heading = line;
      buf = [line];
    } else {
      buf.push(line);
    }
  }
  flush();
  return out;
}

/** Incidental links need a unique location. Rendered selections can differ
 * from the Markdown source, and a repeated phrase cannot identify a section.
 * Explicit links in the selection and question are handled independently. */
export function localLinkContext(markdown: string, selection: string): string {
  const at = markdown.indexOf(selection);
  if (!selection || at < 0 || markdown.indexOf(selection, at + 1) !== -1) return "";
  const section = sections(markdown).find(s => s.text.includes(selection));
  if (!section) return "";
  const local = section.heading
    ? section.text
    : section.text.split(/\r?\n[ \t]*\r?\n/).find(p => p.includes(selection));
  if (!local) return "";
  // Even one section can span a whole paper. Keep up to 1,200 characters
  // either side of the highlight without cutting any explicit selected link.
  const start = local.indexOf(selection);
  return local.slice(Math.max(0, start - 1200), start + selection.length + 1200);
}

const STOP = new Set([
  "the", "and", "for", "was", "with", "that", "this", "what", "did", "how",
  "why", "about", "have", "has", "are", "were", "from", "into", "not", "but",
  "you", "your", "its", "it's", "write", "wrote", "said", "say",
  "to", "of", "do", "is", "it", "as", "at", "in", "an", "on", "or", "by",
]);

interface Span {
  start: number;
  end: number;
}

/** A contents link often mentions the subject before its actual section.
 * Scan heading and fence lines once, retaining one offset per repeated term.
 * A comment in a fenced code sample must not win over the section heading. */
function preferHeadings(markdown: string, repeated: Map<RegExp, Span>, offset: number): void {
  if (!repeated.size) return;
  let fence = "";
  for (const match of markdown.matchAll(/^ {0,3}(?:(`{3,}|~{3,})|#{1,6}[ \t]+)[^\r\n]*/gm)) {
    const [line, marker] = match;
    if (marker) {
      if (!fence) fence = marker;
      else if (marker.startsWith(fence) && line.trim() === marker) fence = "";
    } else if (!fence) {
      for (const [pattern, hit] of repeated) {
        const at = line.search(pattern);
        if (at < 0) continue;
        const start = offset + match.index! + at;
        hit.end = start + (hit.end - hit.start);
        hit.start = start;
        repeated.delete(pattern);
      }
      if (!repeated.size) break;
    }
  }
}

/** Search the entire draft without building a section index. Rank specific
 * terms ahead of repeated prose. Bound both the number of scans and retained
 * matches independently of the note size and of a pasted question. */
function questionTargets(markdown: string, question: string, offset: number): Span[] {
  const words = new Set<string>();
  for (const [token] of question.matchAll(/[\p{L}\p{N}]+/gu)) {
    // Korean particles attach to the subject, e.g. "손실은" asks about "손실".
    if (token.length > 80) continue;
    const word = withoutKoreanParticle(token.toLowerCase());
    if (word.length < 2 || STOP.has(word)) continue;
    words.add(word);
    if (words.size === 16) break;
  }

  const hits = [];
  const repeated = new Map<RegExp, Span>();
  for (const word of words) {
    // Words contain only letters and numbers. Match on the source itself so
    // Unicode lowercasing cannot move offsets relative to the editor.
    const pattern = new RegExp(word, "giu");
    const first = pattern.exec(markdown);
    if (!first) continue;
    let count = 1;
    while (count < 8 && pattern.exec(markdown)) count++;
    const start = offset + first.index;
    const hit = { start, end: start + first[0].length, count };
    hits.push(hit);
    if (count > 1) repeated.set(pattern, hit);
  }
  preferHeadings(markdown, repeated, offset);
  return hits.sort((a, b) => a.count - b.count || (b.end - b.start) - (a.end - a.start));
}

/** Shift unused room at the file edges to the other side. Keep source lines
 * verbatim and move any cut through a surrogate pair into the omitted gap. */
function around(text: string, focus: Span, size: number): Span {
  const centered = Math.floor((focus.start + focus.end - size) / 2);
  let start = Math.max(0, Math.min(text.length - size, centered));
  let end = start + size;
  if (/[\uDC00-\uDFFF]/.test(text[start])) start++;
  if (/[\uD800-\uDBFF]/.test(text[end - 1])) end--;
  return { start, end };
}

// Line references can outlive the editor selection. Never move a stale
// reference to another occurrence of the same words in an unrelated section.
function selectionOffset(text: string, selection: string, opts: NoteWindowOptions): number {
  if (!selection) return -1;
  const { lineStart } = opts;
  if (lineStart !== undefined) {
    let previous = 0;
    let start = 0;
    for (let line = 1; line < lineStart; line++) {
      previous = start;
      const newline = text.indexOf("\n", start);
      if (newline < 0) {
        // A deleted line can leave the reference one past the final line.
        if (line !== lineStart - 1) return -1;
        start = text.length;
        break;
      }
      start = newline + 1;
    }
    // Only the beginning of a multi-line selection must be on this line.
    const end = text.indexOf("\n", start);
    const at = text.slice(start, end < 0 ? text.length : end + selection.length).indexOf(selection);
    if (at >= 0) return start + at;

    // For background reading alone, accept a one-line shift. Limit the
    // extra full-buffer scans on repetitive text and reject even overlapping
    // duplicates. Never change the saved location or move an edit target.
    if (opts.question === undefined || selection.length > Math.min(opts.budget, 2048) || !selection.trim()) return -1;
    const first = text.indexOf(selection);
    const nextEnd = end < 0 ? -1 : text.indexOf("\n", end + 1);
    if (first < previous || (nextEnd >= 0 && first > nextEnd)) return -1;
    return text.indexOf(selection, first + 1) < 0 ? first : -1;
  }
  // A repeated prefix makes a forward scan of a large suffix costly.
  return text.endsWith(selection) ? text.length - selection.length : text.indexOf(selection);
}

/** Keep a literal highlight and the most specific question evidence. If they
 * are too far apart for one window, charge a gap and emit both in source order. */
export function selectNoteWindow(markdown: string, opts: NoteWindowOptions): string {
  const budget = Math.floor(opts.budget);
  if (budget <= 0) return "";
  if (markdown.length <= budget) {
    if (markdown.length) opts.sourceRanges?.push({ start: 0, end: markdown.length });
    return markdown;
  }
  const selection = opts.selection ?? "";
  const at = selectionOffset(markdown, selection, opts);

  // SEARCH keeps its full source allowance before adding omission cues.
  // Preserve the opening for bulk suffix edits, but move a window when an
  // ordinary selection straddles the cutoff even if it starts near the head.
  const editing = opts.question === undefined;
  const bulk = editing && at <= budget / 2 && (selection.length > budget ||
    (at + selection.length === markdown.length && !/^ {0,3}#{1,6}[ \t]/m.test(markdown)));
  if (editing && (at < 0 || at + selection.length <= budget || bulk)) {
    opts.sourceRanges?.push({ start: 0, end: budget });
    return `${markdown.slice(0, budget)}\n[...truncated]`;
  }

  const head = budget < 200 ? "…" : "[... earlier in this section omitted ...]\n";
  const tail = budget < 200 ? "…" : "\n[... rest of this section omitted ...]";
  const gap = "\n[... omitted ...]\n";
  const room = editing ? budget : budget - head.length - tail.length;
  if (room <= 0) return "…";

  // Select All is a search space, not a request to send the entire file again.
  const oversized = at >= 0 && selection.length > room;
  const targets = questionTargets(oversized ? selection : markdown, opts.question ?? "", oversized ? at : 0);
  const focus = at >= 0 && !oversized
    ? { start: at, end: at + selection.length }
    : targets[0] ?? { start: Math.max(0, at), end: Math.max(0, at) };
  const other = targets.find(t => t.end <= focus.start || t.start >= focus.end);
  let passage = around(markdown, focus, room);
  if (other) {
    const [a, b] = focus.start < other.start ? [focus, other] : [other, focus];
    const splitRoom = room - gap.length;
    if (b.end - a.start <= room) {
      passage = around(markdown, { start: a.start, end: b.end }, room);
    } else if (splitRoom >= (a.end - a.start) + (b.end - b.start)) {
      // Start with equal shares, then make room for a longer literal highlight.
      const maxLeft = splitRoom - (b.end - b.start);
      const leftSize = Math.max(a.end - a.start, Math.min(Math.floor(splitRoom / 2), maxLeft));
      const left = around(markdown, a, leftSize);
      const right = around(markdown, b, splitRoom - leftSize);
      opts.sourceRanges?.push(left, right);
      return (left.start ? head : "") + markdown.slice(left.start, left.end)
        + gap + markdown.slice(right.start, right.end) + (right.end < markdown.length ? tail : "");
    }
  }
  opts.sourceRanges?.push(passage);
  return (passage.start ? head : "") + markdown.slice(passage.start, passage.end)
    + (passage.end < markdown.length ? tail : "");
}
