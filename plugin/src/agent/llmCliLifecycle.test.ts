import { EventEmitter } from "events";
import { appendFileSync, existsSync, mkdtempSync, rmSync, writeFileSync } from "fs";
import { tmpdir } from "os";
import { join } from "path";
import { afterEach, describe, expect, it, vi } from "vitest";

const processMocks = vi.hoisted(() => {
  // Node's promisified execFile exposes the child before its callback resolves.
  const execFile = vi.fn();
  const stdin = { end: vi.fn(), once: vi.fn() };
  Object.assign(execFile, {
    [Symbol.for("nodejs.util.promisify.custom")]: (...args: unknown[]) => Object.assign(
      new Promise((resolve, reject) => {
        execFile(...args, (error: Error | null, output: unknown) => error ? reject(error) : resolve(output));
      }),
      { child: { stdin } },
    ),
  });
  return { execFile, stdin, spawn: vi.fn() };
});

vi.mock("child_process", () => ({
  execFile: processMocks.execFile,
  spawn: processMocks.spawn,
}));

vi.mock("obsidian", () => ({
  Notice: class Notice {
    constructor(_message: string) {}
  },
  requestUrl: async () => ({ json: {} }),
}));

import { LLMClient } from "./llm/LLMClient";
import { DEFAULT_SETTINGS } from "../types";

class FakeCliProcess extends EventEmitter {
  stdout = new EventEmitter();
  stderr = new EventEmitter();
  stdin = Object.assign(new EventEmitter(), { end: vi.fn() });
  kill = vi.fn(() => true);
}

const testRoots: string[] = [];
const agyResult = (response: string) => JSON.stringify({ event: "result", result: { status: "SUCCESS", response } });

afterEach(() => {
  vi.clearAllMocks();
  for (const root of testRoots.splice(0)) {
    rmSync(root, { recursive: true, force: true });
  }
});

function cliClient(): LLMClient {
  const root = mkdtempSync(join(tmpdir(), "incurator-cli-lifecycle-"));
  testRoots.push(root);
  const client = new LLMClient(
    {
      ...DEFAULT_SETTINGS,
      provider: "antigravity",
      model: "configured-model",
      incuratorRepoPath: root,
    },
    {} as never,
  );
  (client as any).getCliCwd = () => root;
  (client as any).cliTempDir = () => join(root, "tmp");
  (client as any).syncAgyMcpConfig = () => undefined;
  (client as any).wrapWithOsSandbox = (command: unknown) => command;
  return client;
}

describe("CLI usage per invocation", () => {
  const step = (step_index: number, usage: object) => ({
    event: "step_update", step_update: { step_index, step_type: "agent_response", usage },
  });
  const result = (usage?: object) => ({
    event: "result", result: { status: "SUCCESS", response: "OK", usage },
  });

  it.each(["stream", "complete"])("counts the agy 1.5.31 final snapshot once on %s", async mode => {
    // A real single-turn response reported the same numbers in both envelopes.
    const usage = { input_tokens: 10705, output_tokens: 40, thinking_tokens: 38, cache_read_tokens: 0, total_tokens: 10745 };
    const stdout = [step(1, usage), result(usage)].map(event => JSON.stringify(event)).join("\n");
    const client = cliClient();
    const counters: Record<string, unknown> = {};
    (client as any).settings.providerUsage = counters;
    if (mode === "stream") {
      const child = new FakeCliProcess();
      processMocks.spawn.mockReturnValue(child);
      const pending = client.streamChat([{ role: "user", content: "hi" }], vi.fn());
      await vi.waitFor(() => expect(child.stdin.end).toHaveBeenCalledOnce());
      child.stdout.emit("data", Buffer.from(stdout.slice(0, -8)));
      child.stdout.emit("data", Buffer.from(stdout.slice(-8)));
      child.emit("close", 0);
      await expect(pending).resolves.toBe("OK");
    } else {
      processMocks.execFile.mockImplementation((_cmd, _args, _opts, cb) => cb(null, { stdout, stderr: "" }));
      await expect(client.complete([{ role: "user", content: "hi" }])).resolves.toBe("OK");
    }
    expect(counters.antigravity).toMatchObject({
      requests: 1, inputTokens: 10705, outputTokens: 40, reasoningOutputTokens: 38, cachedInputTokens: 0,
    });
  });

  it("keeps the latest step values for missing totals while preserving explicit zero", () => {
    const client = cliClient() as any;
    const usage = { input_tokens: "10", output_tokens: 7, cache_read_tokens: 4, thinking_tokens: 3 };
    const steps = [step(0, { input_tokens: 2 }), step(0, usage), step(2, usage)];
    const read = (final: object) => client.extractUsageFromJsonLines(
      ["null", "not JSON", ...steps.map(event => JSON.stringify(event)), JSON.stringify(final)].join("\n"),
      "antigravity",
    );
    expect(read(result())).toEqual({ inputTokens: 20, outputTokens: 14, cachedInputTokens: 8, reasoningOutputTokens: 6 });
    expect(read(result({ input_tokens: 18, output_tokens: " ", cache_read_tokens: "0", thinking_tokens: "invalid" })))
      .toEqual({ inputTokens: 18, outputTokens: 14, cachedInputTokens: 0, reasoningOutputTokens: 6 });
    expect(read(result({ input_tokens: 0 }))).toMatchObject({ inputTokens: 0 });
    expect(client.extractUsageFromJsonLines(JSON.stringify(result()), "antigravity")).toBeUndefined();
  });

  it("uses one unindexed progress snapshot only for otherwise unreported counts", () => {
    const client = cliClient() as any;
    const usage = { input_tokens: 10, output_tokens: 4 };
    const stdout = [{ usage }, { usage }, step(1, { output_tokens: 3 }), result({ input_tokens: -1 })]
      .map(event => JSON.stringify(event)).join("\n");
    expect(client.extractUsageFromJsonLines(stdout, "antigravity")).toEqual({ inputTokens: 10, outputTokens: 3 });
  });

  it("keeps Claude accounting additive and independent of agy aliases", () => {
    const client = cliClient() as any;
    const usage = { input_tokens: 10, output_tokens: 4, cache_read_tokens: 2, thinking_tokens: 3 };
    const stdout = [{ usage }, { usage: { ...usage, cache_read_input_tokens: 8 } }]
      .map(event => JSON.stringify(event)).join("\n");
    expect(client.extractUsageFromJsonLines(stdout, "claude")).toEqual({
      inputTokens: 20, outputTokens: 8, cachedInputTokens: 8,
    });
  });

  it("uses Codex turn totals before replacing event JSON with the last answer", async () => {
    const client = cliClient();
    const counters: Record<string, unknown> = {};
    (client as any).settings.providerUsage = counters;
    (client as any).settings.provider = "openai";
    (client as any).syncCodexMcpConfig = () => undefined;
    const child = new FakeCliProcess();
    processMocks.spawn.mockReturnValue(child);
    const pending = client.streamChat([{ role: "user", content: "hi" }], vi.fn());
    await vi.waitFor(() => expect(child.stdin.end).toHaveBeenCalledOnce());
    const args = processMocks.spawn.mock.calls[0][1];
    writeFileSync(args[args.indexOf("--output-last-message") + 1], "OK");
    const progress = { type: "event", msg: { usage_info: { input_tokens: 30, output_tokens: 1 } } };
    const completed = { type: "turn.completed", usage: {
      input_tokens: 12960, cached_input_tokens: 11392, output_tokens: 5, reasoning_output_tokens: 0,
    } };
    const stdout = [progress, completed, completed].map(event => JSON.stringify(event)).join("\n");
    child.stdout.emit("data", Buffer.from(stdout));
    child.emit("close", 0);
    await expect(pending).resolves.toBe("OK");
    expect(counters.openai).toMatchObject({
      requests: 1, inputTokens: 12960, cachedInputTokens: 11392, outputTokens: 5, reasoningOutputTokens: 0,
    });
  });
});

describe("CLI request ownership", () => {
  it("does not spawn a streaming CLI for an already-aborted request", async () => {
    const client = cliClient();
    (client as any).buildCliCommand = () => ({ command: "agy", args: [], env: {} });
    const owner = new AbortController();
    owner.abort();

    await expect(client.streamChat(
      [{ role: "user", content: "cancelled" }],
      vi.fn(),
      { signal: owner.signal },
    )).resolves.toBe("");
    expect(processMocks.spawn).not.toHaveBeenCalled();
  });

  it("binds each overlapping CLI child to its caller-owned signal", async () => {
    const children = [new FakeCliProcess(), new FakeCliProcess()];
    processMocks.spawn
      .mockReturnValueOnce(children[0])
      .mockReturnValueOnce(children[1]);
    const client = cliClient();
    (client as any).buildCliCommand = () => ({ command: "agy", args: [], env: {} });
    const firstOwner = new AbortController();
    const secondOwner = new AbortController();

    const first = client.streamChat([{ role: "user", content: "first" }], vi.fn(), {
      signal: firstOwner.signal,
    });
    const second = client.streamChat([{ role: "user", content: "second" }], vi.fn(), {
      signal: secondOwner.signal,
    });
    await vi.waitFor(() => expect(processMocks.spawn).toHaveBeenCalledTimes(2));

    firstOwner.abort();
    children[0].stdout.emit("data", Buffer.from(agyResult("first answer")));
    children[1].stdout.emit("data", Buffer.from(agyResult("second answer")));
    children[0].emit("close", 0);
    children[1].emit("close", 0);
    await Promise.all([first, second]);

    expect(children[0].kill).toHaveBeenCalledOnce();
    expect(children[1].kill).not.toHaveBeenCalled();
  });

  it("passes the per-call model and augmented GUI environment to non-streaming CLI", async () => {
    let capturedArgs: string[] = [];
    let capturedEnv: NodeJS.ProcessEnv | undefined;
    processMocks.execFile.mockImplementation(
      (_command: string, args: string[], options: { env?: NodeJS.ProcessEnv }, callback: Function) => {
        capturedArgs = args;
        capturedEnv = options.env;
        callback(null, { stdout: agyResult("answer"), stderr: "" });
      },
    );
    const client = cliClient();

    await client.complete([{ role: "user", content: "hi" }], {
      model: "per-call-model",
      toolPolicy: "none",
    });

    expect(capturedArgs).toContain("per-call-model");
    expect(capturedArgs).not.toContain("-p");
    expect(capturedArgs).not.toContain("--add-dir");
    expect(capturedArgs).not.toContain("--effort");
    expect(capturedArgs[capturedArgs.indexOf("--input-format") + 1]).toBe("stream-json");
    expect(processMocks.stdin.end).toHaveBeenCalledOnce();
    const prompt = JSON.parse(processMocks.stdin.end.mock.calls[0][0]).message.content;
    expect(prompt).toContain("No shell");
    expect(prompt).toContain("Only supplied context");
    expect(prompt).not.toContain("ai-agent-edit");
    expect(prompt).toContain("hi");
    expect(capturedEnv?.PATH).not.toBe(process.env.PATH);
    expect(capturedEnv?.PATH).toContain(process.env.PATH || "");
    expect(capturedEnv?.TMPDIR).toMatch(/incurator-cli-lifecycle-.*\/tmp$/);
  });

  it("sends the full agy sidebar turn as one JSON line and EOF, outside argv", async () => {
    const client = cliClient();
    const child = new FakeCliProcess();
    processMocks.spawn.mockReturnValue(child);
    const content = '그대로 "인용"\n'.repeat(20000) + "END_OF_NOTE";
    const pending = client.streamChat([{ role: "user", content }], vi.fn());
    await vi.waitFor(() => expect(child.stdin.end).toHaveBeenCalledOnce());
    const args: string[] = processMocks.spawn.mock.calls[0][1];
    expect(args).not.toContain("-p");
    expect(args.join(" ")).not.toContain("END_OF_NOTE");
    expect(args).toContain("--disable-slash-commands");
    for (const flag of ["--input-format", "--output-format"]) {
      expect(args[args.indexOf(flag) + 1]).toBe("stream-json");
    }
    const line = child.stdin.end.mock.calls[0][0];
    expect(line.split("\n")).toHaveLength(2);
    expect(line.endsWith("\n")).toBe(true);
    const event = JSON.parse(line);
    expect(event.event).toBe("user");
    expect(event.message.content).toContain(content);
    expect(event.message.content).toContain("requested files");
    expect(event.message.content).toContain("No shell");
    child.stdout.emit("data", Buffer.from(agyResult("answer")));
    child.emit("close", 0);
    await expect(pending).resolves.toBe("answer");
  });

  it("preserves a native agy refusal on early stdin close", async () => {
    const child = new FakeCliProcess();
    processMocks.spawn.mockReturnValue(child);
    const pending = cliClient().streamChat([{ role: "user", content: "hi" }], vi.fn());
    const rejected = expect(pending).rejects.toThrow("invalid model selection");
    await vi.waitFor(() => expect(child.stdin.end).toHaveBeenCalledOnce());
    child.stdin.emit("error", Object.assign(new Error("broken pipe"), { code: "EPIPE" }));
    child.stdout.emit("data", Buffer.from(JSON.stringify({
      event: "result", result: { status: "ERROR", error: "invalid model selection" },
    })));
    child.emit("close", 1);
    await rejected;
  });

  it("does not execute a non-streaming CLI for an already-aborted request", async () => {
    const client = cliClient();
    const owner = new AbortController();
    owner.abort();

    await expect(client.complete(
      [{ role: "user", content: "cancelled" }],
      { signal: owner.signal },
    )).rejects.toMatchObject({ name: "AbortError" });
    expect(processMocks.execFile).not.toHaveBeenCalled();
  });

  it("keeps a long non-streaming Codex request out of argv", async () => {
    const client = cliClient();
    (client as any).settings.provider = "openai";
    (client as any).syncCodexMcpConfig = () => undefined;
    const prompt = "질문".repeat(40000);
    processMocks.execFile.mockImplementation((_cmd, args, _options, cb) => {
      writeFileSync(args[args.indexOf("--output-last-message") + 1], "reply");
      cb(null, { stdout: "", stderr: "" });
    });
    await expect(client.complete([{role: "user", content: prompt}], {toolPolicy:"local-only"}))
      .resolves.toBe("reply");
    expect(processMocks.execFile.mock.calls[0][1].at(-1) === "-").toBe(true);
    expect(processMocks.stdin.end).toHaveBeenCalledWith("User:\n" + prompt);
  });

  it("preserves an intact Codex final edit across independent items and EOF", async () => {
    const client = cliClient();
    (client as any).settings.provider = "openai";
    let outputFile = "";
    (client as any).buildCliCommand = (_prompt: string, output: string) => {
      outputFile = output;
      return { command: "codex", args: [], env: {} };
    };
    const child = new FakeCliProcess();
    processMocks.spawn.mockReturnValue(child);
    const chunks: string[] = [];
    const pending = client.streamChat([{ role: "user", content: "edit" }], chunk => chunks.push(chunk.text));
    await vi.waitFor(() => expect(processMocks.spawn).toHaveBeenCalledOnce());
    const progress = "I will inspect and edit the note. ".repeat(10);
    const edit = '```ai-agent-edit filepath="note.md"\n<<<< SEARCH\nold\n==== REPLACE\nnew\n>>>>\n```';
    child.stdout.emit("data", Buffer.from(JSON.stringify({ type: "item.completed", item: { id: "one", type: "agent_message", text: progress } }) + "\n"));
    const final = JSON.stringify({ type: "item.completed", item: { id: "two", type: "agent_message", text: edit } });
    child.stdout.emit("data", Buffer.from(final.slice(0, 25)));
    child.stdout.emit("data", Buffer.from(final.slice(25)));
    writeFileSync(outputFile, edit);
    child.emit("close", 0);
    await expect(pending).resolves.toBe(`${progress}\n\n${edit}`);
    expect(chunks.join("").split(edit)).toHaveLength(2);
  });

  it("delivers agy response before process close and preserves partial output on timeout", async () => {
    const client = cliClient();
    (client as any).buildCliCommand = () => ({ command: "agy", args: [], env: {} });
    const child = new FakeCliProcess();
    processMocks.spawn.mockReturnValue(child);
    const chunks: string[] = [];
    const pending = client.streamChat([{ role: "user", content: "explain" }], chunk => chunks.push(chunk.text));
    const rejected = expect(pending).rejects.toThrow("timed out");
    await vi.waitFor(() => expect(processMocks.spawn).toHaveBeenCalledOnce());
    const line = JSON.stringify({ event: "step_update", step_update: { step_index: 1, step_type: "agent_response", text_delta: "The equation is" } });
    child.stdout.emit("data", Buffer.from(line + "\n"));
    expect(chunks.join("")).toContain("The equation is");
    child.stderr.emit("data", Buffer.from("[agy] print timeout after 5m0s with turn in progress; returning partial output"));
    child.emit("close", 0);
    await rejected;
    expect(chunks.join("")).not.toContain('"step_update"');
  });

  it("rejects timed-out non-streaming agy output instead of accepting a partial edit", async () => {
    processMocks.execFile.mockImplementation((_command: string, _args: string[], _options: unknown, callback: Function) => {
      callback(null, { stdout: agyResult("unfinished replacement"), stderr: "[agy] print timeout after 5m0s; returning partial output" });
    });
    await expect(cliClient().complete([{ role: "user", content: "edit" }])).rejects.toThrow("timed out");
  });

  it("rejects an abnormal native CLI exit even after visible answer text", async () => {
    const client = cliClient();
    const child = new FakeCliProcess();
    processMocks.spawn.mockReturnValue(child);
    const pending = client.streamChat([{ role: "user", content: "explain" }], vi.fn());
    const rejected = expect(pending).rejects.toThrow("CLI failed");
    await vi.waitFor(() => expect(processMocks.spawn).toHaveBeenCalledOnce());
    child.stdout.emit("data", Buffer.from(JSON.stringify({ event: "step_update", step_update: { step_index: 1, step_type: "agent_response", text_delta: "An unfinished answer" } }) + "\n"));
    child.emit("close", 1);
    await rejected;
  });

  it("stops an exhausted streaming invocation from its own runtime log", async () => {
    const client = cliClient();
    const child = new FakeCliProcess();
    processMocks.spawn.mockReturnValue(child);
    const pending = client.streamChat([{ role: "user", content: "explain" }], vi.fn());
    const rejected = expect(pending).rejects.toThrow("Individual quota reached");
    await vi.waitFor(() => expect(processMocks.spawn).toHaveBeenCalledOnce());
    const args: string[] = processMocks.spawn.mock.calls[0][1];
    const log = args[args.indexOf("--log-file") + 1];
    expect(existsSync(log)).toBe(true);
    appendFileSync(log, "I0910 13:37:18.256298     327 run.go:387] Run: attempt 1 failed (RESOURCE_EXHAUSTED (code 429): Individual quota reached. Resets in 144h.), retrying in 4s\n");
    await rejected;
    expect(child.kill).toHaveBeenCalledOnce();
    child.emit("close", null);
    expect(existsSync(log)).toBe(false);
  });

  it("preserves native successful answers despite quota text in stderr or prose", async () => {
    const client = cliClient();
    const child = new FakeCliProcess();
    processMocks.spawn.mockReturnValue(child);
    const pending = client.streamChat([{ role: "user", content: "explain the error" }], vi.fn());
    const answer = 'The error says "Individual quota reached"; this does not measure account usage.';
    // Attach rejection handling before emitting events to avoid an unhandled
    // rejection in the broken implementation this regression characterizes.
    const observed = pending.then(value => ({ value }), error => ({ error }));
    await vi.waitFor(() => expect(processMocks.spawn).toHaveBeenCalledOnce());
    child.stderr.emit("data", Buffer.from('Diagnostic example: HTTP 429 Individual quota reached; returning partial output\n'));
    child.stdout.emit("data", Buffer.from(agyResult(answer)));
    child.emit("close", 0);
    expect(await observed).toEqual({ value: answer });
    expect(child.kill).not.toHaveBeenCalled();
  });

  it("does not treat quoted authentication instructions as native authentication failures", async () => {
    const client = cliClient();
    const child = new FakeCliProcess();
    processMocks.spawn.mockReturnValue(child);
    const pending = client.streamChat([{ role: "user", content: "explain this error" }], vi.fn());
    const observed = pending.then(value => ({ value }), error => ({ error }));
    await vi.waitFor(() => expect(processMocks.spawn).toHaveBeenCalledOnce());
    const answer = "The note says Session expired and suggests codex login.";
    child.stderr.emit("data", Buffer.from("Documentation example: codex login\n"));
    child.stdout.emit("data", Buffer.from(agyResult(answer)));
    child.emit("close", 0);
    expect(await observed).toEqual({ value: answer });
    expect(child.kill).not.toHaveBeenCalled();
  });

  it("does not reject a completed response because stderr quotes timeout prose", async () => {
    processMocks.execFile.mockImplementation((_command: string, _args: string[], _options: unknown, callback: Function) => {
      callback(null, { stdout: agyResult("complete answer"), stderr: "Documentation example: returning partial output" });
    });
    await expect(cliClient().complete([{ role: "user", content: "explain" }])).resolves.toBe("complete answer");
  });

  it("keeps cancellation ahead of a buffered provider refusal", async () => {
    const client = cliClient();
    const owner = new AbortController();
    const child = new FakeCliProcess();
    processMocks.spawn.mockReturnValue(child);
    const pending = client.streamChat([{ role: "user", content: "explain" }], vi.fn(), { signal: owner.signal });
    const observed = pending.then(value => ({ value }), error => ({ error }));
    await vi.waitFor(() => expect(processMocks.spawn).toHaveBeenCalledOnce());
    const args: string[] = processMocks.spawn.mock.calls[0][1];
    const log = args[args.indexOf("--log-file") + 1];
    appendFileSync(log, "I0910 13:37:18.256298     327 run.go:387] Run: attempt 1 failed (RESOURCE_EXHAUSTED (code 429): Individual quota reached.), retrying in 4s\n");
    owner.abort();
    child.emit("close", null);
    expect(await observed).toEqual({ value: "" });
    expect(existsSync(log)).toBe(false);
  });

  it("keeps completion cancellation ahead of an unread refusal and final callback", async () => {
    const owner = new AbortController();
    let log = "";
    processMocks.execFile.mockImplementation((_command: string, args: string[], _options: unknown, callback: Function) => {
      log = args[args.indexOf("--log-file") + 1];
      appendFileSync(log, "I0910 13:37:18.256298     327 run.go:387] Run: attempt 1 failed (RESOURCE_EXHAUSTED (code 429): Individual quota reached.), retrying in 4s\n");
      owner.abort();
      callback(null, { stdout: agyResult("answer after cancellation"), stderr: "" });
    });
    await expect(cliClient().complete([{ role: "user", content: "explain" }], { signal: owner.signal })).rejects.toMatchObject({ name: "AbortError" });
    expect(existsSync(log)).toBe(false);
  });

  it("rejects missing final results for both streamed and non-streamed agy answers", async () => {
    const partial = JSON.stringify({ event: "step_update", step_update: { step_index: 1, step_type: "agent_response", text_delta: "Incomplete edit" } }) + "\n{broken final";
    const client = cliClient();
    const child = new FakeCliProcess();
    processMocks.spawn.mockReturnValue(child);
    const chunks: string[] = [];
    const pending = client.streamChat([{ role: "user", content: "edit" }], chunk => chunks.push(chunk.text));
    const rejected = expect(pending).rejects.toThrow("final result");
    await vi.waitFor(() => expect(processMocks.spawn).toHaveBeenCalledOnce());
    child.stdout.emit("data", Buffer.from(partial));
    child.emit("close", 0);
    await rejected;
    expect(chunks.join("")).toContain("Incomplete edit");
    processMocks.execFile.mockImplementation((_command: string, _args: string[], _options: unknown, callback: Function) => {
      callback(null, { stdout: partial, stderr: "" });
    });
    await expect(client.complete([{ role: "user", content: "edit" }])).rejects.toThrow("final result");
  });

  it("aborts an exhausted completion promptly and disposes its log", async () => {
    let log = "";
    processMocks.execFile.mockImplementation((_cmd: string, args: string[], options: { signal: AbortSignal }, callback: Function) => {
      log = args[args.indexOf("--log-file") + 1];
      options.signal.addEventListener("abort", () => callback(new DOMException("aborted", "AbortError")));
      appendFileSync(log, "I0910 13:37:18.256298     327 run.go:387] Run: attempt 1 failed (RESOURCE_EXHAUSTED (code 429): Individual quota reached. Resets in 144h.), retrying in 4s\n");
    });
    await expect(cliClient().complete([{ role: "user", content: "explain" }])).rejects.toThrow("Individual quota reached");
    expect(existsSync(log)).toBe(false);
  });
});

it("decodes Korean MCP server names across byte boundaries during connection tests", async () => {
  const client = cliClient();
  const child = new FakeCliProcess();
  Object.assign(child.stdin, {write: vi.fn()});
  processMocks.spawn.mockReturnValue(child);
  (client as any).settings.mcpServers = [{name: "test", command: "mock", args: []}];
  const pending = client.testMcpConnection("test");
  const serverInfo = {name: "한글 도구", version: "1"};
  for (const byte of Buffer.from(JSON.stringify({jsonrpc: "2.0", id: 1, result: {serverInfo}}) + "\n")) {
    child.stdout.emit("data", Buffer.from([byte]));
  }
  await expect(pending).resolves.toEqual(serverInfo);
});
