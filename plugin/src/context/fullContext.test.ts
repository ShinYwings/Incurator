import {describe, expect, it, vi} from "vitest";
import type {LLMMessage} from "../types";
import {inputBudget, prepareFullContext} from "./fullContext";

const user = (content: string): LLMMessage => ({ role: "user", content });
const assistant = (content: string): LLMMessage => ({ role: "assistant", content });
const system: LLMMessage = { role: "system", content: "Keep the original language." };
const question = "전체 내용을 분석해줘";
const budget = 4096;
const defaults = {question, budget, documents: [], read: vi.fn()};
const text = (messages: LLMMessage[]) => messages.map(m => m.content).join("\n");

describe("whole notes and over-window conversations", () => {
  it("reserves answer room and caps only Claude's single argument", () => {
    expect(inputBudget(32768, "claude")).toBe(24576);
    expect(inputBudget(272000, "openai")).toBe(204000);
    expect(inputBudget(272000, "claude")).toBe(96000);
  });

  it("leaves fitting replay intact, or prepends complete requested bodies in one call", async () => {
    const messages = [system, user("old"), assistant("answer"), user(question)];
    expect(await prepareFullContext(messages, defaults)).toBe(messages);
    const documents = [{label: "A/note.md", text: "  ABC\n "}, {label: "B/note.md", text: "XYZ"}];
    const direct = await prepareFullContext(messages, {...defaults, documents});
    expect(text(direct)).toContain("  ABC\n ");
    expect(text(direct)).toContain("B/note.md");
    expect(text(direct)).toMatch(/XYZ[\s\S]*전체 내용을 분석해줘$/);
    expect(defaults.read).not.toHaveBeenCalled();
    expect(messages.at(-1)).toEqual(user(question));
  });

  it("reads every UTF-8 range, keeps corrections and reduces only bounded groups", async () => {
    const body = "FIRST\r\n" + "가🪐".repeat(4500) + "\n\nMIDDLE\n" + "x".repeat(10000) + "LAST";
    const messages = [system, user("early decision"), assistant("old " + "a".repeat(12000)),
      user("correction"), assistant("new value"), user(question)];
    const original = JSON.stringify(messages);
    const pieces: string[] = [];
    const requests: string[] = [];
    const read = vi.fn(async (input: LLMMessage[], progress: string) => {
      expect(Buffer.byteLength(text(input)) + 48).toBeLessThanOrEqual(budget);
      expect(text(input)).toContain(question);
      expect(progress).toBeTruthy();
      const prompt = text(input);
      requests.push(prompt);
      for (const match of prompt.matchAll(/A\/note\.md \[(\d+),(\d+)\)\n/g)) {
        const start = Number(match[1]), end = Number(match[2]);
        const piece = Buffer.from(prompt.slice(match.index! + match[0].length)).subarray(0, end - start).toString();
        expect(start).toBe(Buffer.byteLength(pieces.join("")));
        expect(piece).not.toContain("�");
        pieces.push(piece);
      }
      return ["FIRST", "MIDDLE", "LAST"].filter(marker => prompt.includes(marker)).join(" ") + "z".repeat(350);
    });
    const result = await prepareFullContext(messages, {
      ...defaults, documents: [{label: "A/note.md", text: body}], read,
    });
    expect(pieces.join("")).toBe(body);
    expect(requests.join("\n")).toContain("early decision");
    expect(requests.join("\n")).toContain("assistant");
    expect(requests[0]).toMatch(/goals.*constraints.*unresolved/);
    expect(read.mock.calls.every(([, step]) => /cost/i.test(step))).toBe(true);
    expect(requests.length).toBeGreaterThan(pieces.length + 4);
    expect(text(result)).toMatch(/FIRST[\s\S]*MIDDLE[\s\S]*LAST/);
    expect(text(result)).toContain("correction");
    expect(text(result)).toContain("new value");
    expect(text(result)).toContain("OLDER");
    expect(text(result)).toContain("A/note.md");
    expect(text(result)).toMatch(/Findings 1\/\d+/);
    expect(text(result)).toMatch(/전체 내용을 분석해줘$/);
    expect(Buffer.byteLength(text(result)) + 24 * result.length).toBeLessThanOrEqual(budget);
    expect(JSON.stringify(messages)).toBe(original);
  });

  it("handles a single giant past turn with an image retained for the final provider", async () => {
    const image = {type: "image" as const, data: "IMAGE", mimeType: "image/png"};
    const history: LLMMessage[] = [{role: "user", content: [image]}, assistant("x".repeat(9000)), user(question)];
    const read = vi.fn(async (_input: LLMMessage[]) => "evidence");
    const result = await prepareFullContext(history, {...defaults, read});
    expect(read.mock.calls.length).toBeGreaterThan(1);
    expect(JSON.stringify(read.mock.calls)).not.toContain("IMAGE");
    expect(result[0]).toEqual(history[0]);
    expect(text(result)).toContain("evidence");
  });

  it("keeps a literal continuation seam and submits every earlier byte of the answer", async () => {
    const answer = "prefix " + "바".repeat(4000) + "literal end";
    const messages = [system, user(question), assistant(answer), user("continue")];
    const read = vi.fn(async (_input: LLMMessage[]) => "covered prefix");
    const result = await prepareFullContext(messages, {...defaults, continuation: true, read});
    expect(text(read.mock.calls[0][0])).toContain("prefix");
    expect(result.at(-1)).toEqual(user("continue"));
    expect(result.at(-2)?.content).toMatch(/literal end$/);
    expect(result.at(-3)?.content).toContain(question);
    expect(messages[2].content).toEqual(answer);
  });

  it("refuses oversized fixed inputs before sending any read", async () => {
    const read = vi.fn();
    await expect(prepareFullContext([system, user("가".repeat(2000))], {...defaults, read})).rejects.toThrow();
    expect(read).not.toHaveBeenCalled();
  });

  it("stops on the first failed range without submitting later ranges", async () => {
    const read = vi.fn().mockResolvedValueOnce("first").mockRejectedValueOnce(new Error("cancelled"));
    await expect(prepareFullContext([system, user(question)], {
      ...defaults, documents: [{label: "note.md", text: "x".repeat(50000)}], read,
    })).rejects.toThrow("cancelled");
    expect(read).toHaveBeenCalledTimes(2);
  });

  it("refuses reductions that only save a byte per group", async () => {
    const read = vi.fn(async (messages: LLMMessage[]) => {
      const raw = String(messages[1].content).split(/\[\d+,\d+\)\n/).at(-1)!;
      return raw.slice(0, -3);
    });
    await expect(prepareFullContext([system, user(question)], {
      ...defaults, documents: [{label: "large.md", text: "a".repeat(7000)}], read,
    })).rejects.toThrow(/shrink/);
    expect(read.mock.calls.length).toBeLessThan(4);
  });

  it.each(["", " ".repeat(50), "x".repeat(3400)])("stops on empty or nonshrinking findings %#", async response => {
    const read = vi.fn(async () => response);
    await expect(prepareFullContext([system, user(question)], {
      ...defaults, documents: [{label: "large.md", text: "a".repeat(10000)}], read,
    })).rejects.toThrow();
    expect(read.mock.calls.length).toBeLessThan(8);
  });
});
