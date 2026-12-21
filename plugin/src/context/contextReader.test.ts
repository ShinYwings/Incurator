import { describe, expect, it, vi } from "vitest";
import type ObsidianAIAgent from "../../main";
import type { LLMMessage, StreamChunk } from "../types";
import { contextReader } from "./contextReader";

const messages: LLMMessage[] = [{ role: "user", content: "part" }];

function fixture(chunks: Partial<StreamChunk>[] = [], duringRead?: () => void) {
  const streamChat = vi.fn(async (_: LLMMessage[], emit: (chunk: StreamChunk) => void) => {
    for (const chunk of chunks) emit({ text: "", done: false, ...chunk });
    duringRead?.();
    emit({ text: "", done: true });
    return chunks.map(chunk => chunk.text).join("");
  });
  const plugin = { llmClient: { streamChat }, settings: { provider: "openai", model: "a" } };
  const controller = new AbortController();
  const status = vi.fn();
  const read = contextReader(plugin as unknown as ObsidianAIAgent, controller.signal, status);
  return { read, plugin, controller, status, streamChat };
}

describe("intermediate context reads", () => {
  it("shows only progress and keeps private reasoning out of subsequent calls", async () => {
    const { read, controller, status, streamChat } = fixture([
      { text: "<think>private</think>\n<thinking>status</thinking>\n" },
      { text: "answer<thought>unfinished" },
    ]);
    await expect(read(messages, "1/2")).resolves.toBe("answer");
    expect(status.mock.calls).toEqual([["1/2"]]);
    expect(streamChat).toHaveBeenCalledWith(messages, expect.any(Function), {
      signal: controller.signal, toolPolicy: "none", expectedLocalPdfDocumentId: null,
    });
  });

  it.each<Partial<StreamChunk>>([
    { truncated: true }, { finishReason: "length" }, { finishReason: "content_filter" },
    { finishReason: "error" }, { finishReason: "tool_calls" }, { tool_calls: [{ index: 0 }] },
    { eventType: "tool" }, { toolName: "read_page" },
  ])("rejects %o even if the provider adds a later done event", async chunk => {
    const { read } = fixture([{ text: "plausible partial answer" }, chunk]);
    await expect(read(messages, "2/3")).rejects.toThrow(/2\/3/);
  });

  it("rejects reasoning-only output", async () => {
    const { read } = fixture([{ text: "<think>hidden</think>" }]);
    await expect(read(messages, "1/2")).rejects.toThrow(/empty|no .*text/i);
  });

  it("identifies the failed range and preserves the provider's error", async () => {
    const { read, streamChat } = fixture();
    streamChat.mockRejectedValueOnce(new Error("Quota exceeded"));
    await expect(read(messages, "Reading context 2/5")).rejects.toThrow(/2\/5.*Quota exceeded/);
  });

  it("rejects cancellation even if the underlying stream returns partial text", async () => {
    const { read, controller, streamChat } = fixture([{ text: "partial" }], () => controller.abort());
    await expect(read(messages, "1/2")).rejects.toThrow();
    await expect(read(messages, "2/2")).rejects.toThrow();
    expect(streamChat).toHaveBeenCalledOnce();
  });

  it("refuses a new provider, model or client before launching another call", async () => {
    for (const key of ["model", "provider", "client"]) {
      const { read, plugin, streamChat } = fixture([{ text: "answer" }]);
      if (key === "client") plugin.llmClient = { streamChat };
      else if (key === "model") plugin.settings.model = "b";
      else plugin.settings.provider = "claude";
      await expect(read(messages, "1/2")).rejects.toThrow();
      expect(streamChat).not.toHaveBeenCalled();
    }
  });

  it("rejects a model change during the last call", async () => {
    const { read, plugin } = fixture([{ text: "answer" }], () => { plugin.settings.model = "b"; });
    await expect(read(messages, "1/1")).rejects.toThrow();
  });
});
