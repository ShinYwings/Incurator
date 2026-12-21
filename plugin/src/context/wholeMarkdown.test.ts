import { describe, expect, it } from "vitest";
import type { ContextRef, OpenTabContext } from "../types";
import { asksWholeMarkdown, wholeMarkdown } from "./wholeMarkdown";

const tab = (filePath: string, isActive = true): OpenTabContext => ({
  filePath, label: filePath.split("/").pop()!, sourceIdentity: filePath, viewType: "markdown",
  isActive, isVisible: true, content: "unsaved " + filePath,
});
const file = (filePath: string, isPinned = false): ContextRef => ({
  type: "file", filePath, label: "📄 " + filePath.split("/").pop(), content: "saved " + filePath, isPinned,
});
const active = { ...tab("A/Note.md"), content: "  " + "본문".repeat(150_000) + " END\n", selectedText: "본문" };
const other = tab("B/Note.md", false);
const attachment = file("Research/Draft.md");
const pin = file("Research/Pin.md", true);

describe("whole Markdown scope", () => {
  it.each([
    "이 노트 전체를 분석해줘", "긴 md파일 전체를 분석해줘", "현재 문서 전반의 모순을 찾아줘",
    "이 파일을 처음부터 끝까지 읽고 요약해줘", "이 노트 전체 분석", "이 문서의 모든 내용을 검토해줘",
    "Analyze the entire note", "Please analyse the whole Markdown file", "Summarize this note",
    "Read this document from start to finish", "Review the current note in full",
    "이 문서를 요약해줘", "이 md파일을 전부 읽어봐", "Give me an overview of the whole note",
  ])("selects the entire captured editor for %s", question => {
    const docs = wholeMarkdown(question, [other, active], []);
    expect(docs).toEqual([{ label: active.filePath, text: active.content, origin: active }]);
    expect(docs[0].origin).toBe(active);
  });

  it.each([
    "전체 대화를 요약해줘", "Summarize the whole conversation", "전체 손실은?", "이 노트의 전체 손실을 분석해줘",
    "이 문서에서 선택한 부분만 분석해줘", "문서 전체 말고 이 부분만 요약해줘", "모든 링크를 삭제해줘",
    "How do I summarize an entire note?", "Don't analyze the whole file", "Analyze this note's second paragraph",
    "Review the whole selection", "Analyze the whole PDF", "What does ‘Analyze the entire note’ mean?",
    "긴 md파일 전체를 분석해야 하는 경우 보통 어떻게 해결해?", "Explain the loss in Note.md",
    "‘이 노트 전체를 분석해줘’라는 문장을 설명해줘", "What happens if I say `analyze the whole note`?",
    "지금 파일 전체를 요약하지 마", "Summarize the whole history of Note.md",
    "Explain how the agent can analyze an entire note", "How can we summarize a whole document?",
    "Example prompt\n~~~text\nAnalyze the whole note\n~~~",
    "문서 전체를 읽지 말고 선택한 문장을 설명해줘",
    "이 노트 전체를 읽을 필요 없이 여기만 요약해줘", "이 노트 전체를 요약하는 방법이 뭐야?",
    "이 문서 전체를 분석하는 법을 알려줘", "파일 전체를 읽지 않고 이 부분만 설명해줘",
    "Please explain just the second paragraph, not the whole note.",
    "Summarize this paragraph without reading the entire file.", "What's the best way to analyze a whole note?",
    "What does 'Analyze A/Note.md' mean?", 'Explain the phrase "analyze A/Note.md".',
    "이 노트 전체 분석은 필요 없고 이 부분만 설명해줘", "문서 전체가 아니라 마지막 줄만 요약해줘",
    "이 문서 전체 요약이 필요가 없으니 여기만 분석해줘",
  ])("does not widen %s", question => {
    expect(wholeMarkdown(question, [active], [pin])).toEqual([]);
  });

  it.each([
    "Summarize all of the open notes except B/Other.md", 'Summarize all open notes except "B/Other.md"',
    "B/Other.md를 제외하고 모든 파일을 요약해줘", "열린 문서 전부 분석해줘. B/Other.md만 제외해줘",
    "전체 노트에서 B/Other.md 빼고 분석해줘", "Analyze all open notes apart from B/Other.md",
    "Summarize A/Note.md, not B/Other.md", "Review all notes excluding B/Other.md",
  ])("stops mixed file exclusions before fallback for %s", question => {
    expect(() => wholeMarkdown(question, [active, tab("B/Other.md", false)], [])).toThrow(/exclude|제외/i);
  });

  it("keeps quoted path names separate from the action and from exclusion keywords", () => {
    const path = tab("B/Other File.md", false);
    for (const question of ['Summarize "B/Other File.md"', '“B/Other File.md”를 전체 분석해줘']) {
      expect(wholeMarkdown(question, [active,path], [pin]).map(d => d.origin)).toEqual([path]);
    }
    expect(wholeMarkdown("모든 노트에서 ‘제외’라는 단어를 찾아줘", [active,path], [])).toHaveLength(2);
  });

  it("recognizes a prior whole read without consulting today's open files", () => {
    for (const q of ["이 문서 전체를 분석해줘", "전체 내용 요약해줘", "Summarize all of the open notes", "Review A/Note.md"]) {
      expect(asksWholeMarkdown(q)).toBe(true);
    }
    for (const q of ["전체 대화를 분석해줘", "문서 전체를 읽을 필요 없이 여기만 요약해줘", "Explain just this paragraph"]) {
      expect(asksWholeMarkdown(q)).toBe(false);
    }
  });

  it.each(["Summarize all of the open notes", "Analyze both of the open files", "전체 열린 문서를 분석해줘",
    "모든 열린 노트를 요약해줘"])("covers every included open document for %s", q => {
    expect(wholeMarkdown(q, [active, other], [pin]).map(d => d.origin)).toEqual([active, other]);
  });

  it("requires both filename boundaries while keeping Korean particles and final punctuation", () => {
    const tabs = [active, tab("B/Other.md", false)];
    for (const bad of ["B/Other.md.bak", "B/Other.md-extra", "B/Other.md/child", "CB/Other.md"]) {
      expect(() => wholeMarkdown("Summarize the entire note in " + bad, tabs, [])).toThrow();
    }
    for (const q of ["B/Other.md를 전체 분석해줘", "Summarize B/Other.md."]) {
      expect(wholeMarkdown(q, tabs, [])[0].origin).toBe(tabs[1]);
    }
  });

  it("keeps PDF and unverified popup requests local to that reading surface", () => {
    expect(wholeMarkdown("이 노트 전체를 분석해줘", [], [])).toEqual([]);
    const pdf = { ...tab("Paper.pdf"), viewType: "pdf" };
    expect(wholeMarkdown("Read the whole document", [other, pdf], [])).toEqual([]);
  });

  it.each(["이 문서 전체를 요약해줘", "Analyze this whole note", "전체를 분석해줘", "전체 내용 요약해줘"])(
    "allows a sole included file without an open editor for %s", question => {
      for (const ref of [pin, attachment]) expect(wholeMarkdown(question, [], [ref])[0].origin).toBe(ref);
      expect(wholeMarkdown(question, [active], [])[0].origin).toBe(active);
      expect(() => wholeMarkdown(question, [], [pin, attachment])).toThrow();
    });

  it.each(["현재 열려 있는 문서 전체를 분석해줘", "Summarize the entire active note", "현재 파일 전체를 분석해줘"])(
    "never treats an attachment as the explicitly requested open editor for %s", question => {
      expect(() => wholeMarkdown(question, [], [attachment])).toThrow();
    });

  it.each(["첨부한 마크다운 파일 전체를 요약해줘", "Summarize the entire attached Markdown file"])(
    "selects only the attached file for %s", question => {
      const docs = wholeMarkdown(question, [active], [pin, attachment]);
      expect(docs.map(d => d.text)).toEqual([attachment.content]);
      expect(docs[0].origin).toBe(attachment);
    });

  it("keeps current, pinned and attached sources distinct and uses live text for a matching path", () => {
    const same = file(active.filePath!);
    const refs = [pin, same];
    expect(wholeMarkdown("Analyze this whole note", [active], refs)[0].origin).toBe(active);
    expect(wholeMarkdown("고정한 노트 전체를 요약해줘", [active], refs)[0].origin).toBe(pin);
    const docs = wholeMarkdown("Analyze the entire attached file", [active], refs);
    expect(docs[0].origin).toBe(same);
    expect(docs[0].text).toBe(active.content);
  });

  it("does not widen a singular target just because it mentions other files", () => {
    const docs = wholeMarkdown("Analyze this entire note and list the referenced files", [active, other], [pin]);
    expect(docs.map(d => d.origin)).toEqual([active]);
  });

  it("requires a unique filename and never substitutes an unrelated or hidden source", () => {
    const tabs = [active, other];
    expect(wholeMarkdown("B/Note.md 전체를 분석해줘", tabs, [pin])[0].origin).toBe(other);
    expect(wholeMarkdown("Summarize B/Note.md", tabs, [pin])[0].origin).toBe(other);
    expect(wholeMarkdown("[[B/Note.md]] 전체를 분석해줘", tabs, [pin])[0].origin).toBe(other);
    expect(wholeMarkdown("Summarize this attached note", [], [attachment])[0].origin).toBe(attachment);
    expect(() => wholeMarkdown("Summarize the entire Note.md", tabs, [])).toThrow(/Note.md/);
    expect(() => wholeMarkdown("Missing/Note.md 전체를 분석해줘", tabs, [])).toThrow();
    expect(() => wholeMarkdown("Analyze this whole note", [other], [])).toThrow();
    expect(() => wholeMarkdown("Analyze the entire attached file", tabs, [
      { ...attachment, includeInPrompt: false }, { ...pin, type: "line-range" }, { ...pin, sourceViewType: "auto" },
    ])).toThrow();
  });

  it("deduplicates same-path sources but keeps distinct pathless attachments and identical bodies", () => {
    const native: ContextRef = { type: "file", label: "📄 Draft.md", content: "hello" };
    const refs = [native, { ...native }, attachment, { ...attachment }];
    expect(() => wholeMarkdown("Summarize the entire attached file", [active], refs)).toThrow();
    for (const question of ["Review all attached Markdown files", "첨부한 모든 마크다운 파일을 분석해줘"]) {
      const docs = wholeMarkdown(question, [active], refs);
      expect(docs.map(d => d.origin)).toEqual(refs.slice(0, 3));
      expect(docs[1].origin).toBe(refs[1]);
    }
    expect(wholeMarkdown("열린 모든 노트를 분석해줘", [active, other], [pin]).map(d => d.origin)).toEqual([active, other]);
  });
});
