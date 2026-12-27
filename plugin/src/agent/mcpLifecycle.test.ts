import { EventEmitter } from "events";
import { afterEach, describe, expect, it, vi } from "vitest";

const processMocks = vi.hoisted(() => ({ spawn: vi.fn() }));

vi.mock("child_process", () => ({
  spawn: processMocks.spawn,
}));

vi.mock("obsidian", () => ({
  Notice: class Notice {
    constructor(_message: string) {}
  },
}));

import { MCPClient } from "./mcpClient";

class FakeMcpProcess extends EventEmitter {
  stdout = new EventEmitter();
  stderr = new EventEmitter();
  exitCode: number | null = null;
  killedSignals: string[] = [];
  respond = true;
  exitOnSignal: string | null = null;
  stdin = {
    writable: true,
    write: vi.fn((data: string) => {
      const message = JSON.parse(data.trim()) as {
        id?: number;
        method: string;
      };
      if (!this.respond || message.id === undefined) return true;
      const result = message.method === "tools/list"
        ? { tools: [] }
        : { serverInfo: { name: "fake", version: "1" } };
      queueMicrotask(() => {
        this.stdout.emit(
          "data",
          Buffer.from(`${JSON.stringify({ jsonrpc: "2.0", id: message.id, result })}\n`),
        );
      });
      return true;
    }),
  };
  kill = vi.fn((signal = "SIGTERM") => {
    this.killedSignals.push(signal);
    if (this.exitOnSignal === signal) {
      queueMicrotask(() => {
        this.exitCode = 0;
        this.emit("exit", 0);
      });
    }
    return true;
  });
}

afterEach(() => {
  vi.useRealTimers();
  vi.clearAllMocks();
});

function client(): MCPClient {
  return new MCPClient({
    name: "test-server",
    command: "fake-server",
    args: [],
    enabled: true,
  });
}

describe("MCP process lifecycle", () => {
  it("rejects every pending request before shutdown clears runtime state", async () => {
    vi.useFakeTimers();
    const child = new FakeMcpProcess();
    child.respond = false;
    child.exitOnSignal = "SIGTERM";
    const mcp = client();
    (mcp as any).process = child;
    (mcp as any)._ready = true;
    let rejected = false;
    const pending = (mcp as any).sendRequest("tools/list", {}).catch((error: Error) => {
      rejected = true;
      return error;
    });

    const shutdown = mcp.shutdown();
    await vi.advanceTimersByTimeAsync(10_000);
    await shutdown;

    expect(rejected).toBe(true);
    await expect(pending).resolves.toMatchObject({ message: expect.stringContaining("shutting down") });
  });

  it("forces a kill and waits for bounded completion when graceful exit hangs", async () => {
    vi.useFakeTimers();
    const child = new FakeMcpProcess();
    child.exitOnSignal = "SIGKILL";
    const mcp = client();
    (mcp as any).process = child;
    (mcp as any)._ready = true;

    const shutdown = mcp.shutdown();
    await vi.advanceTimersByTimeAsync(10_000);
    await shutdown;

    expect(child.killedSignals).toEqual(["SIGTERM", "SIGKILL"]);
    expect(mcp.ready).toBe(false);
  });

  it("settles startup once when shutdown begins before initialization", async () => {
    vi.useFakeTimers();
    const child = new FakeMcpProcess();
    child.respond = false;
    child.exitOnSignal = "SIGTERM";
    processMocks.spawn.mockReturnValue(child);
    const mcp = client();

    const starting = mcp.start().catch((error: Error) => error);
    const shutdown = mcp.shutdown();
    await vi.advanceTimersByTimeAsync(10_000);

    await expect(starting).resolves.toMatchObject({
      message: expect.stringContaining("shutting down"),
    });
    await expect(shutdown).resolves.toBeUndefined();
    expect(child.killedSignals).toEqual(["SIGTERM"]);
  });

  it("ignores a late exit from a process generation that has been replaced", async () => {
    vi.useFakeTimers();
    const oldProcess = new FakeMcpProcess();
    processMocks.spawn.mockReturnValue(oldProcess);
    const mcp = client();
    const started = mcp.start();
    await vi.advanceTimersByTimeAsync(500);
    await started;
    expect(mcp.ready).toBe(true);

    const replacement = new FakeMcpProcess();
    (mcp as any).process = replacement;
    (mcp as any)._ready = true;
    oldProcess.emit("exit", 1);

    expect((mcp as any).process).toBe(replacement);
    expect(mcp.ready).toBe(true);
  });

  it("ignores late stdout from an old process generation during restart", async () => {
    vi.useFakeTimers();
    const oldProcess = new FakeMcpProcess();
    const replacement = new FakeMcpProcess();
    processMocks.spawn
      .mockReturnValueOnce(oldProcess)
      .mockReturnValueOnce(replacement);
    const mcp = client();

    const firstStart = mcp.start();
    await vi.advanceTimersByTimeAsync(500);
    await firstStart;
    oldProcess.exitOnSignal = "SIGTERM";

    const restartOutcome = mcp.start().then(
      () => "started",
      () => "failed",
    );
    await vi.advanceTimersByTimeAsync(500);
    expect((mcp as any).process).toBe(replacement);

    oldProcess.stdout.emit("data", Buffer.from('{"jsonrpc":"2.0",'));
    await vi.advanceTimersByTimeAsync(31_000);

    await expect(restartOutcome).resolves.toBe("started");
    expect(mcp.ready).toBe(true);
  });
});

it("reads a Korean MCP tool response split into individual UTF-8 bytes", async () => {
  vi.useFakeTimers();
  const child = new FakeMcpProcess();
  processMocks.spawn.mockReturnValue(child);
  const mcp = client();
  const starting = mcp.start();
  await vi.advanceTimersByTimeAsync(500);
  await starting;
  child.respond = false;
  const request = mcp.callTool("lookup", {});
  const {id} = JSON.parse(child.stdin.write.mock.calls.at(-1)![0]);
  const result = {content: [{type: "text", text: "한글.md 𝛼"}]};
  for (const byte of Buffer.from(JSON.stringify({jsonrpc: "2.0", id, result}) + "\n")) {
    child.stdout.emit("data", Buffer.from([byte]));
  }
  await expect(request).resolves.toEqual(result);
});

it("binds chat metadata to its individual Incurator tool call only", async () => {
  const mcp = client() as any;
  const rpc = vi.fn(async () => ({serverInfo:{name:"incurator"}, content:[]}));
  mcp.sendRequest = rpc;
  mcp.sendNotification = vi.fn();
  await mcp.initialize();
  const a = {sessionId:"first", turnId:"turn-1"}, b = {sessionId:"second", turnId:"turn-2"};
  await Promise.all([mcp.callTool("query", {}, a), mcp.callTool("query", {}, b)]);
  await mcp.callTool("query", {});
  expect(rpc.mock.calls.slice(1)).toEqual([
    ["tools/call", {name:"query", arguments:{}, _meta:{"incurator/chat-diagnostics": a}}],
    ["tools/call", {name:"query", arguments:{}, _meta:{"incurator/chat-diagnostics": b}}],
    ["tools/call", {name:"query", arguments:{}}],
  ]);
  rpc.mockResolvedValueOnce({serverInfo:{name:"not-incurator"},content:[]});
  await mcp.initialize();
  await mcp.callTool("query", {}, b);
  expect(rpc).toHaveBeenLastCalledWith("tools/call", {name:"query", arguments:{}});
});

it("excludes launch metadata from a persistent MCP process", async () => {
  vi.useFakeTimers();
  const key = "INCURATOR_CHAT_DIAGNOSTIC_CONTEXT";
  vi.stubEnv(key, "inherited");
  try {
    processMocks.spawn.mockReturnValue(new FakeMcpProcess());
    const mcp = new MCPClient({name:"test", command:"wiki", args:["mcp"], enabled:true,
      env:{[key]:"stale",VAULT_ROOT:"/vault"}});
    const start = mcp.start();
    await vi.advanceTimersByTimeAsync(500);
    await start;
    const env = processMocks.spawn.mock.calls[0][2].env;
    expect(env[key]).toBeUndefined();
    expect(env.VAULT_ROOT).toBe("/vault");
  } finally { vi.unstubAllEnvs(); }
});
