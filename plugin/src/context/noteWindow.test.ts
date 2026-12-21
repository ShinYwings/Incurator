import { describe, expect, it } from "vitest";
import { selectNoteWindow } from "./noteWindow";

/**
 * A long note is truncated to fit. WHERE it truncates decides whether the reader
 * gets an answer.
 *
 * The active note was cut at the first 6,000 characters. On a short note that is
 * the whole file and nothing is lost. On a research note the reader has been
 * adding to for a year, it means everything they wrote after the opening is
 * simply absent — and a question about the middle is answered from the top, or
 * not at all.
 *
 * Same defect shape as the book outline that showed page 1 to a reader on page
 * 400: truncation from the head is wrong whenever the reader is not at the head.
 */
const NOTE = [
  "# Radiance fields",
  "Opening notes on the general area.",
  "",
  "## NeRF",
  "Volume rendering through a coordinate MLP. Slow to train.",
  "",
  "## Gaussian Splatting",
  "Rasterises anisotropic Gaussians. The tile-based rasteriser is the reason it is fast.",
  "",
  "## Open questions",
  "Whether specular highlights need per-Gaussian view dependence.",
].join("\n");

const LONG = `${"filler line\n".repeat(2000)}\n## Buried section\nThe answer about tile-based rasterisation lives here.\n${"more filler\n".repeat(2000)}`;

describe("choosing which part of a long note to carry", () => {
  it("returns the whole note when it fits", () => {
    expect(selectNoteWindow(NOTE, { budget: 100_000 })).toBe(NOTE);
  });

  it("keeps the section the question is about, not just the opening", () => {
    const out = selectNoteWindow(LONG, {
      budget: 600,
      question: "what did I write about tile-based rasterisation?",
    });
    expect(out).toContain("tile-based rasterisation lives here");
  });

  it("keeps the section the reader selected from", () => {
    const out = selectNoteWindow(LONG, {
      budget: 600,
      selection: "The answer about tile-based rasterisation",
    });
    expect(out).toContain("Buried section");
  });

  it("centres an oversized unheaded note on the literal selection", () => {
    const note = "first ".repeat(4000) + "focus nearby" + " later".repeat(4000);
    const out = selectNoteWindow(note, { selection: "focus", budget: 500 });
    expect(out).toContain("focus nearby");
    expect(out).toContain("earlier in this section omitted");
    expect(out).toContain("rest of this section omitted");
  });

  it("does not move a unique selection to an earlier duplicate prefix", () => {
    const opening = "Repeated words. ".repeat(8);
    const note = opening + "old" + " ".repeat(2000) + opening + "new";
    expect(selectNoteWindow(note, { selection: opening + "new", budget: 500 })).toContain("new");
  });

  it.each(["", "\n## After\n" + "D".repeat(12000)])("keeps a fitting edit selection that straddles the first window %#", after => {
    const selection = "B".repeat(2600) + "TARGET_EXACT_SEARCH_LINE" + "C".repeat(800);
    const note = "# Intro\n" + "A".repeat(1900) + "\n## Body\n" + selection + after;
    expect(selectNoteWindow(note, { selection, budget: 4096 })).toContain(selection);
  });

  it("keeps the exact bulk-edit head when a long highlight reaches the file end", () => {
    const note = "A".repeat(500000) + "OMITTED_MIDDLE" + "B".repeat(99986);
    const out = selectNoteWindow(note, { selection: note.slice(150000), budget: 500000 });
    expect(out).toBe(note.slice(0, 500000) + "\n[...truncated]");
  });

  it.each([undefined, "# Contents"])("prefers a distant heading over links and code with selection %s", selection => {
    const note = "# Contents\n" + "- [Zephyr calibration](#zephyr-calibration)\n".repeat(12)
      + "\n```python\n# Zephyr calibration\nFAKE_RESULT\n```\n" + "ordinary text\n".repeat(10_000)
      + "## Zephyr calibration\nThe measurement is 82834.\n";
    const out = selectNoteWindow(note, { budget: 6000, question: "What is Zephyr calibration?", selection });
    expect(out).toContain("The measurement is 82834.");
    if (selection) expect(out).toContain(selection);
    expect(out.length).toBeLessThanOrEqual(6000);
  });

  it("finds a Korean section behind a repeated table of contents heading", () => {
    const note = "목차\n[방사휘도](#방사휘도)\n" + "다른 내용\n".repeat(20_000)
      + "\n## 방사휘도\n결론 98";
    expect(selectNoteWindow(note, { budget: 300, question: "방사휘도는?" })).toContain("결론 98");
  });

  it.each(["", "# Heading\n"])("finds a rare term in one long line with prefix %j", (prefix) => {
    const note = prefix + "common ".repeat(50_000) + "IrisBackprop gives 42";
    const out = selectNoteWindow(note, { budget: 400, question: "Common result for irisbackprop?" });
    expect(out).toContain("IrisBackprop gives 42");
    expect(out.length).toBeLessThanOrEqual(400);
  });

  it("keeps a short literal selection and a distant Korean question target in document order", () => {
    const selection = "    $$x = 3$$  ";
    const note = "첫 문단 ".repeat(400) + "손실 42 " + "중간 ".repeat(4000) + selection + "\n마지막.";
    const out = selectNoteWindow(note, { budget: 500, question: "손실은 얼마야?", selection });
    expect(out).toContain("손실 42");
    expect(out).toContain(selection);
    expect(out.indexOf("손실")).toBeLessThan(out.indexOf(selection));
    expect(out.length).toBeLessThanOrEqual(500);
  });

  it("searches inside Select All, preserving surrogate pairs at excerpt boundaries", () => {
    const note = "😀".repeat(4000) + "방사휘도 98" + "😀".repeat(4000);
    for (const budget of [301, 302, 303, 304]) {
      const out = selectNoteWindow(note, { budget, question: "방사휘도에 대한 결론은?", selection: note });
      expect(out).toContain("방사휘도 98");
      expect(out).not.toMatch(/[\uD800-\uDFFF]/u);
      expect(out.length).toBeLessThanOrEqual(budget);
    }
  });

  it("recognizes a short Korean noun whose last character resembles a particle", () => {
    const note = "중간 ".repeat(4000) + "결과 42";
    expect(selectNoteWindow(note, { budget: 300, question: "결과?" })).toContain("결과 42");
  });

  it("charges omission markers even with many tiny sections or very little space", () => {
    const note = "## A\nmiss\n## B\nhit\n".repeat(1000);
    for (const question of ["hit", ""]) {
      for (const budget of [0, 1, 10, 100, 600]) {
        const out = selectNoteWindow(note, { budget, question });
        expect(out.length).toBeLessThanOrEqual(budget);
      }
    }
  });

  it("says where it cut, so the model does not read a gap as the end", () => {
    const out = selectNoteWindow(LONG, { budget: 600, question: "rasterisation" });
    expect(out).toContain("omitted");
  });

  it.each([2, 4])("recovers a unique third-line quote for reading from L%i only", lineStart => {
    const note = "OPEN" + "a".repeat(1000) + "\n\n## Unique\nDETAIL";
    const opts = { selection: "Unique", lineStart, budget: 240 };
    const excerpt = selectNoteWindow(note, { ...opts, question: "이건?" });
    expect(excerpt).toContain("## Unique\nDETAIL");
    expect(excerpt.length).toBeLessThanOrEqual(opts.budget);
    expect(selectNoteWindow(note, opts)).not.toContain("DETAIL");
  });

  it("recovers a shifted last line when the original line is past the end", () => {
    const note = "a".repeat(1000) + "\nQuote DETAIL";
    expect(selectNoteWindow(note, {budget: 200, question: "", selection: "Quote", lineStart: 3})).toContain("DETAIL");
  });

  it.each([
    ["zzzz", "zzz", 2], ["Quote\nother Quote", "Quote", 2],
    ["Quote", "Quote", 1], ["Quote", "quote", 2], ["   ", "   ", 2],
    ["b".repeat(2049), "b".repeat(2049), 2],
  ] as const)("declines ambiguous, distant or ineligible references %#", (tail, selection, lineStart) => {
    const note = "a".repeat(10000) + "\n\nDETAIL " + tail;
    expect(selectNoteWindow(note, {budget: 4000, question: "", selection, lineStart})).not.toContain("DETAIL");
  });

  it("falls back to the head when nothing matches", () => {
    const out = selectNoteWindow(LONG, { budget: 400, question: "quantum chromodynamics" });
    expect(out.length).toBeGreaterThan(0);
    expect(out).toContain("filler");
  });

  it("keeps document order", () => {
    const out = selectNoteWindow(NOTE, {
      budget: 200,
      question: "open questions about Gaussian Splatting",
    });
    const gs = out.indexOf("Gaussian Splatting");
    const oq = out.indexOf("Open questions");
    if (gs !== -1 && oq !== -1) expect(gs).toBeLessThan(oq);
  });
});
