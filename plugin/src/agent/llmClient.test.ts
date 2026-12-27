import { afterEach, describe, expect, it } from "vitest";
import { vi } from "vitest";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "fs";
import { tmpdir } from "os";
import { join } from "path";
import { fileURLToPath } from "url";
import {
  formatMcpToolResultForDisplay,
  formatQuotaErrorMessage,
  extractAntigravityAnswerFromStderr,
  isAntigravityStatusLine,
  isQuotaErrorMessage,
  isUnambiguousQuotaError,
  quotaEvidenceFor,
  userVisibleAnswer,
  sanitizeOpenAIMessages,
  normalizeOpenAIContent,
  isEphemeralToolPolicy,
  shouldInjectMcpTools,
  shouldInjectLocalTools,
  mapOpenAIFinishReason,
} from "./llm/messageUtils";
import { POPOVER_PROFILE, type ToolPolicy } from "../context/promptRegistry";
import {
  ADAPTERS,
  buildMcpToolExposure,
  FETCH_MCP_SERVER_SCRIPT,
  LLMClient,
  syncAgyHeadlessReadPermission,
} from "./llm/LLMClient";
import { DEFAULT_SETTINGS } from "../types";
import type { LLMMessage, PluginSettings } from "../types";

const obsidianMocks = vi.hoisted(() => ({
  requestUrl: vi.fn(async () => ({ json: {} })),
}));

vi.mock("obsidian", () => ({
  Notice: class Notice {
    constructor(_message: string) {}
  },
  requestUrl: obsidianMocks.requestUrl,
}));

afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

describe("LLM request lifecycle hardening", () => {
  const messages: LLMMessage[] = [{ role: "user", content: "hi" }];

  function httpClient(auth: { resolveCredential: () => Promise<{ type: "bearer"; token: string }> }): LLMClient {
    const client = new LLMClient(
      { ...DEFAULT_SETTINGS, provider: "openai", model: "test-model" },
      auth as never,
    );
    (client as any).shouldUseCli = () => false;
    return client;
  }

  function emptyStreamingResponse(): Response {
    return {
      ok: true,
      body: {
        getReader: () => ({ read: async () => ({ done: true, value: undefined }) }),
      },
    } as unknown as Response;
  }

  it("runs the active-bundle guard before authentication or provider startup", async () => {
    const resolveCredential = vi.fn();
    const client = new LLMClient(
      { ...DEFAULT_SETTINGS, provider: "openai", model: "test-model" },
      { resolveCredential } as never,
      "",
      undefined,
      undefined,
      () => {
        throw new Error("reload required");
      }
    );
    (client as any).shouldUseCli = () => false;

    await expect(client.streamChat(messages, vi.fn())).rejects.toThrow(
      "reload required"
    );
    expect(resolveCredential).not.toHaveBeenCalled();
  });

  it.each(["stream", "complete"])("pins the recipient of a %s while the bundle is checked", async mode => {
    const resolveCredential = vi.fn(async () => ({ type: "bearer" as const, token: "token" }));
    const client = httpClient({resolveCredential});
    const fetchMock = vi.fn(async () => emptyStreamingResponse());
    vi.stubGlobal("fetch", fetchMock);
    // The plugin mutates the settings object in place on model selection.
    (client as any).beforeProviderLaunch = async () => { (client as any).settings.model = "other"; };
    const request = mode === "stream" ? client.streamChat(messages, vi.fn()) : client.complete(messages);
    await expect(request).rejects.toThrow(/provider or model changed/i);
    expect(resolveCredential).not.toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();
    expect(obsidianMocks.requestUrl).not.toHaveBeenCalled();
  });

  it("pins the Ollama host while the bundle is checked", async () => {
    const client = httpClient({resolveCredential: vi.fn()});
    const settings = { ...DEFAULT_SETTINGS, provider: "ollama" as const, model: "local", ollamaHost: "host-A" };
    client.updateSettings(settings);
    (client as any).beforeProviderLaunch = async () => client.updateSettings({ ...settings, ollamaHost: "host-B" });
    const fetchMock = vi.fn(async () => emptyStreamingResponse());
    vi.stubGlobal("fetch", fetchMock);
    await expect(client.streamChat(messages, vi.fn())).rejects.toThrow(/Ollama host changed/i);
    expect(fetchMock).not.toHaveBeenCalled();
    expect(obsidianMocks.requestUrl).not.toHaveBeenCalled();
  });

  it("rechecks the recipient after authentication", async () => {
    const client = httpClient({resolveCredential: async () => {
      (client as any).settings.model = "other";
      return {type:"bearer", token:"token"};
    }});
    const fetchMock = vi.fn(async () => emptyStreamingResponse());
    vi.stubGlobal("fetch", fetchMock);
    await expect(client.streamChat(messages, vi.fn())).rejects.toThrow(/provider or model changed/i);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("does not launch a provider after cancellation during the async launch guard", async () => {
    let releaseGuard!: () => void;
    const guard = new Promise<void>((resolve) => {
      releaseGuard = resolve;
    });
    const client = new LLMClient(
      { ...DEFAULT_SETTINGS, provider: "openai", model: "test-model" },
      { resolveCredential: vi.fn(async () => ({ type: "bearer", token: "token" })) } as never,
      "",
      undefined,
      undefined,
      () => guard,
    );
    (client as any).shouldUseCli = () => false;
    const fetchMock = vi.fn();
    vi.stubGlobal("fetch", fetchMock);
    const owner = new AbortController();

    const request = client.streamChat(messages, vi.fn(), { signal: owner.signal });
    owner.abort();
    releaseGuard();

    await expect(request).resolves.toBe("");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("keeps the current request controller usable if abort runs during async authentication", async () => {
    let resolveCredential!: (value: { type: "bearer"; token: string }) => void;
    const credential = new Promise<{ type: "bearer"; token: string }>((resolve) => {
      resolveCredential = resolve;
    });
    const client = httpClient({ resolveCredential: () => credential });
    const fetchMock = vi.fn(async (_url: string, init: RequestInit) => {
      expect((init.signal as AbortSignal).aborted).toBe(true);
      throw new DOMException("aborted", "AbortError");
    });
    vi.stubGlobal("fetch", fetchMock);

    const request = (client as any)._streamChatSingleTurn(messages, vi.fn());
    client.abort();
    resolveCredential({ type: "bearer", token: "token" });

    await expect(request).resolves.toMatchObject({ text: "" });
    expect(fetchMock).toHaveBeenCalledOnce();
  });

  it("does not let an older request clear a newer request controller", async () => {
    const client = httpClient({
      resolveCredential: async () => ({ type: "bearer", token: "token" }),
    });
    const pending: Array<(response: Response) => void> = [];
    const signals: AbortSignal[] = [];
    vi.stubGlobal("fetch", vi.fn((_url: string, init: RequestInit) => {
      signals.push(init.signal as AbortSignal);
      return new Promise<Response>((resolve) => pending.push(resolve));
    }));

    const first = (client as any)._streamChatSingleTurn(messages, vi.fn());
    await vi.waitFor(() => expect(pending).toHaveLength(1));
    const second = (client as any)._streamChatSingleTurn(messages, vi.fn());
    await vi.waitFor(() => expect(pending).toHaveLength(2));

    pending[0](emptyStreamingResponse());
    await first;
    client.abort();

    expect(signals[1].aborted).toBe(true);
    pending[1](emptyStreamingResponse());
    await second;
  });

  it("keeps caller-owned overlapping requests independently cancelable", async () => {
    const client = httpClient({
      resolveCredential: async () => ({ type: "bearer", token: "token" }),
    });
    const pending: Array<(response: Response) => void> = [];
    const signals: AbortSignal[] = [];
    vi.stubGlobal("fetch", vi.fn((_url: string, init: RequestInit) => {
      signals.push(init.signal as AbortSignal);
      return new Promise<Response>((resolve) => pending.push(resolve));
    }));
    const firstOwner = new AbortController();
    const secondOwner = new AbortController();

    const first = client.streamChat(messages, vi.fn(), { signal: firstOwner.signal });
    await vi.waitFor(() => expect(pending).toHaveLength(1));
    const second = client.streamChat(messages, vi.fn(), { signal: secondOwner.signal });
    await vi.waitFor(() => expect(pending).toHaveLength(2));

    firstOwner.abort();
    expect(signals[0].aborted).toBe(true);
    expect(signals[1].aborted).toBe(false);

    pending[0](emptyStreamingResponse());
    pending[1](emptyStreamingResponse());
    await Promise.all([first, second]);
  });

  it("keeps caller-owned work out of the sidebar foreground abort target", async () => {
    const client = httpClient({
      resolveCredential: async () => ({ type: "bearer", token: "token" }),
    });
    const pending: Array<(response: Response) => void> = [];
    const signals: AbortSignal[] = [];
    vi.stubGlobal("fetch", vi.fn((_url: string, init: RequestInit) => {
      signals.push(init.signal as AbortSignal);
      return new Promise<Response>((resolve) => pending.push(resolve));
    }));
    const quickQueryOwner = new AbortController();

    const sidebar = client.streamChat(messages, vi.fn());
    await vi.waitFor(() => expect(pending).toHaveLength(1));
    const quickQuery = client.streamChat(messages, vi.fn(), {
      signal: quickQueryOwner.signal,
    });
    await vi.waitFor(() => expect(pending).toHaveLength(2));

    client.abort();

    expect(signals[0].aborted).toBe(true);
    expect(signals[1].aborted).toBe(false);
    pending[0](emptyStreamingResponse());
    await sidebar;

    client.abort();
    expect(signals[1].aborted).toBe(false);
    pending[1](emptyStreamingResponse());
    await quickQuery;
  });

  it("does not construct requestUrl for an already-aborted completion", async () => {
    const client = new LLMClient(
      {
        ...DEFAULT_SETTINGS,
        provider: "deepseek",
        model: "test-model",
        deepseekApiKey: "test-key",
      },
      {} as never,
    );
    const owner = new AbortController();
    owner.abort();

    await expect(client.complete(messages, { signal: owner.signal })).rejects.toMatchObject({
      name: "AbortError",
    });
    expect(obsidianMocks.requestUrl).not.toHaveBeenCalled();
  });

  it("sends the selected DeepSeek effort and a Flash image on single-response calls", async () => {
    const client = new LLMClient({
      ...DEFAULT_SETTINGS, provider: "deepseek", model: "deepseek-flash",
      agentEffort: "max", deepseekApiKey: "test-key",
    }, {} as never);
    const image: LLMMessage[] = [{ role: "user", content: [
      { type: "image", mimeType: "image/png", data: "aGk=" },
    ] }];

    await client.complete(image);
    const [request] = obsidianMocks.requestUrl.mock.calls[0] as unknown as [{ body: string }];
    expect(JSON.parse(request.body)).toMatchObject({
      model: "deepseek-flash", stream: false, reasoning_effort: "max",
      thinking: { type: "enabled" },
      messages: [{ content: [{ type: "image_url", image_url: { url: "data:image/png;base64,aGk=" } }] }],
    });
    await expect(client.complete(image, { model: "deepseek-v4-pro" })).rejects.toThrow(/image/i);
    expect(obsidianMocks.requestUrl).toHaveBeenCalledOnce();
  });

  it("replays DeepSeek reasoning once in its own field across streamed tool calls", async () => {
    const client = new LLMClient({
      ...DEFAULT_SETTINGS, provider: "deepseek", model: "deepseek-v4-pro",
      agentEffort: "low", deepseekApiKey: "test-key",
    }, {} as never, "", undefined, {
      getAllTools: () => [{ serverName: "notes", name: "list", description: "List", inputSchema: {} }],
      callTool: async () => ({ content: [{ type: "text", text: "one" }] }),
    } as never);
    const event = (delta: unknown) => `data: ${JSON.stringify({ choices: [{ delta }] })}`;
    const tool = { index: 0, id: "a", type: "function", function: { name: "notes__list", arguments: "{}" } };
    const fetchMock = vi.fn<typeof fetch>()
      .mockResolvedValueOnce(new Response([
        event({ reasoning_content: "part" }), event({ reasoning_content: " two" }),
        event({ content: "Checking" }), event({ tool_calls: [tool] }),
      ].join("\n")))
      .mockResolvedValueOnce(new Response(event({ content: "Answer" })));
    vi.stubGlobal("fetch", fetchMock);

    const onChunk = vi.fn();
    await expect(client.streamChat(messages, onChunk)).resolves.toContain("Answer");
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const body = JSON.parse(String(fetchMock.mock.calls[1][1]?.body));
    expect(body).toMatchObject({ stream: true, reasoning_effort: "low", thinking: { type: "enabled" } });
    expect(body.messages).toMatchObject([
      messages[0],
      { role: "assistant", content: "Checking", reasoning_content: "part two", tool_calls: [{ id: "a" }] },
      { role: "tool", tool_call_id: "a", content: "one" },
    ]);
    expect(messages).toHaveLength(1);
    expect(onChunk.mock.calls.some(([chunk]) => chunk.reasoning_content !== undefined)).toBe(false);
    fetchMock.mockResolvedValueOnce(new Response(event({ content: "New answer" })));
    await client.streamChat(messages, vi.fn(), { toolPolicy: "none" });
    expect(JSON.parse(String(fetchMock.mock.calls[2][1]?.body)).messages).toEqual(messages);
  });

  it("preserves streaming Ollama cancellation instead of reporting it offline", async () => {
    const client = new LLMClient(
      { ...DEFAULT_SETTINGS, provider: "ollama", model: "test-model" },
      {} as never,
    );
    const owner = new AbortController();
    const fetchMock = vi.fn((_url: string, init: RequestInit) =>
      new Promise<Response>((_resolve, reject) => {
        init.signal?.addEventListener("abort", () => {
          reject(new DOMException("aborted", "AbortError"));
        }, { once: true });
      })
    );
    vi.stubGlobal("fetch", fetchMock);

    const request = client.streamChat(messages, vi.fn(), { signal: owner.signal });
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledOnce());
    owner.abort();

    await expect(request).resolves.toBe("");
  });

  it("preserves non-streaming Ollama AbortError", async () => {
    const client = new LLMClient(
      { ...DEFAULT_SETTINGS, provider: "ollama", model: "test-model" },
      {} as never,
    );
    const owner = new AbortController();
    const fetchMock = vi.fn((_url: string, init: RequestInit) =>
      new Promise<Response>((_resolve, reject) => {
        init.signal?.addEventListener("abort", () => {
          reject(new DOMException("aborted", "AbortError"));
        }, { once: true });
      })
    );
    vi.stubGlobal("fetch", fetchMock);

    const request = client.complete(messages, { signal: owner.signal });
    await vi.waitFor(() => expect(fetchMock).toHaveBeenCalledOnce());
    owner.abort();

    await expect(request).rejects.toMatchObject({ name: "AbortError" });
  });

  it("restores an older active request as foreground after the newer request finishes", async () => {
    const client = httpClient({
      resolveCredential: async () => ({ type: "bearer", token: "token" }),
    });
    const pending: Array<(response: Response) => void> = [];
    const signals: AbortSignal[] = [];
    vi.stubGlobal("fetch", vi.fn((_url: string, init: RequestInit) => {
      signals.push(init.signal as AbortSignal);
      return new Promise<Response>((resolve) => pending.push(resolve));
    }));

    const first = client.streamChat(messages, vi.fn());
    await vi.waitFor(() => expect(pending).toHaveLength(1));
    const second = client.streamChat(messages, vi.fn());
    await vi.waitFor(() => expect(pending).toHaveLength(2));

    pending[1](emptyStreamingResponse());
    await second;
    client.abort();

    expect(signals[0].aborted).toBe(true);
    pending[0](emptyStreamingResponse());
    await first;
  });

  it("accepts MCP server definitions without an args array", () => {
    const client = httpClient({
      resolveCredential: async () => ({ type: "bearer", token: "token" }),
    });

    expect((client as any).processMcpServer({ command: "server", env: {} })).toEqual({
      command: "server",
      args: [],
      env: {},
    });
  });
});

describe("MCP model-facing tool exposure", () => {
  it("keeps sanitized collisions unique and dispatches through original names", async () => {
    const rawTools = [
      {
        serverName: "alpha.beta",
        name: "read__item",
        description: "first",
        inputSchema: { type: "object" },
      },
      {
        serverName: "alpha_beta",
        name: "read__item",
        description: "second",
        inputSchema: { type: "object" },
      },
    ];
    const exposure = buildMcpToolExposure(rawTools);
    const names = exposure.tools.map((tool) => tool.function.name);

    expect(new Set(names).size).toBe(2);
    expect(exposure.routes.get(names[0])).toEqual({
      serverName: "alpha.beta",
      toolName: "read__item",
    });

    const callTool = vi.fn(async () => ({ content: [{ type: "text", text: "ok" }] }));
    const client = new LLMClient(
      { ...DEFAULT_SETTINGS, provider: "ollama", model: "test-model" },
      {} as never,
      "",
      undefined,
      {
        getAllTools: () => rawTools,
        callTool,
      } as never,
    );
    let turn = 0;
    (client as any).shouldUseCli = () => false;
    (client as any)._streamChatSingleTurn = vi.fn(async () => {
      turn += 1;
      return turn === 1
        ? {
            text: "",
            tool_calls: [{
              id: "call-1",
              function: { name: names[0], arguments: "{}" },
            }],
          }
        : { text: "done" };
    });

    await client.streamChat([{ role: "user", content: "use tool" }], vi.fn());

    expect(callTool).toHaveBeenCalledWith("alpha.beta", "read__item", {});
  });
});

describe("Antigravity headless read permission sync", () => {
  const generatedPolicyHeader = "# Auto-generated by Incurator plugin — do not edit manually.";
  let testRoot = "";

  afterEach(() => {
    if (testRoot) rmSync(testRoot, { recursive: true, force: true });
    testRoot = "";
  });

  function freshGeminiDir(): string {
    testRoot = mkdtempSync(join(tmpdir(), "incurator-agy-settings-"));
    return join(testRoot, ".gemini");
  }

  it("creates the live Antigravity CLI settings with the read, command, and mcp rules", () => {
    const geminiDir = freshGeminiDir();

    syncAgyHeadlessReadPermission(geminiDir);

    // `mcp(*)` joined the set in v0.71.0. Calling any MCP tool needs its own
    // permission, and — like `read_file`, unlike `command` — only the wildcard
    // is honoured: measured against agy 1.1.22, `mcp(incurator_fetch)` and
    // `mcp(fetch_url)` were both auto-denied and `mcp(*)` let the call through.
    // Without it every MCP tool is denied in headless mode, which is why the
    // curator tool surface `command(wiki)` exists to spawn was never reachable.
    const settingsPath = join(geminiDir, "antigravity-cli", "settings.json");
    expect(JSON.parse(readFileSync(settingsPath, "utf-8"))).toEqual({
      permissions: { allow: ["read_file(*)", "command(wiki)", "mcp(*)"] },
    });
  });

  it("never writes a rule Antigravity would prune", () => {
    // THE REGRESSION THIS FILE MISSED FOR ~20 RELEASES. Antigravity validates
    // permissions.allow, silently drops entries it does not recognise, and then
    // removes an emptied `permissions` object entirely. The shipped rule was
    // `$read_file$()`, which is not a recognised form, so the grant survived
    // exactly zero CLI invocations and every tool call was auto-denied
    // ("jetski: no output produced"). The old assertions here passed the whole
    // time because they only proved we WROTE a string, never that it was valid.
    //
    // Measured against the real CLI:
    //   $read_file$()        -> permissions key deleted
    //   read_file()          -> survives
    //   command(wiki)        -> survives
    //   $command$()          -> pruned
    //   run_shell_command()  -> pruned
    //
    // v0.56.1: surviving is NOT granting, and this test could not tell the
    // difference — it asserted the rule persisted, which `read_file()` does
    // while authorizing nothing. Re-measured against agy 1.1.13 by writing each
    // rule and then asking the model to read a real PNG:
    //   read_file(*)                 -> the model read the file
    //   read_file(/tmp/exact.png)    -> auto-denied (an EXACT path is refused)
    //   read_file(/tmp/*)            -> auto-denied
    //   read_file()                  -> auto-denied
    // Only the wildcard is honoured for reads. `command(wiki)` DOES work
    // scoped, so the narrow command grant stays.
    const geminiDir = freshGeminiDir();
    syncAgyHeadlessReadPermission(geminiDir);

    const written = JSON.parse(
      readFileSync(join(geminiDir, "antigravity-cli", "settings.json"), "utf-8"),
    ) as { permissions: { allow: string[] } };

    for (const rule of written.permissions.allow) {
      expect(rule, `"${rule}" uses the $-wrapped form Antigravity prunes`)
        .not.toMatch(/^\$.*\$\(/);
      expect(rule).toMatch(/^[a-z_]+\([^)]*\)$/);
    }
  });

  it("scopes the command rule instead of granting a blanket bypass", () => {
    // v0.23.0 posture: NO blanket permission-skip. `command()` would allow the
    // model to run anything; `command(wiki)` allows only spawning the MCP
    // server the plugin itself configured.
    const geminiDir = freshGeminiDir();
    syncAgyHeadlessReadPermission(geminiDir);

    const { permissions } = JSON.parse(
      readFileSync(join(geminiDir, "antigravity-cli", "settings.json"), "utf-8"),
    ) as { permissions: { allow: string[] } };

    expect(permissions.allow).toContain("command(wiki)");
    expect(permissions.allow).not.toContain("command()");
  });

  it("preserves unknown settings and permission rules while deduplicating its own", () => {
    const geminiDir = freshGeminiDir();
    const cliDir = join(geminiDir, "antigravity-cli");
    mkdirSync(cliDir, { recursive: true });
    writeFileSync(join(cliDir, "settings.json"), JSON.stringify({
      model: "Gemini 3.6 Flash",
      custom: { future: true },
      permissions: {
        allow: ["command(git status)", "read_file()", "command(wiki)"],
        ask: ["write_file()"],
      },
    }));

    syncAgyHeadlessReadPermission(geminiDir);

    expect(JSON.parse(readFileSync(join(cliDir, "settings.json"), "utf-8"))).toEqual({
      model: "Gemini 3.6 Flash",
      custom: { future: true },
      permissions: {
        // `command(git status)` is the user's rule and survives untouched.
        // `read_file()` is OUR retired rule and is replaced, not kept beside
        // its successor — a dead grant next to a live one reads as configured
        // read access when it is not.
        allow: ["command(git status)", "command(wiki)", "read_file(*)", "mcp(*)"],
        ask: ["write_file()"],
      },
    });
  });

  it.each([
    ["malformed JSON", "{broken"],
    ["non-array permissions.allow", JSON.stringify({ permissions: { allow: "all" } })],
  ])("refuses to overwrite %s", (_label, original) => {
    const geminiDir = freshGeminiDir();
    const cliDir = join(geminiDir, "antigravity-cli");
    const settingsPath = join(cliDir, "settings.json");
    mkdirSync(cliDir, { recursive: true });
    writeFileSync(settingsPath, original);

    expect(() => syncAgyHeadlessReadPermission(geminiDir)).toThrow(/Antigravity CLI settings/);
    expect(readFileSync(settingsPath, "utf-8")).toBe(original);
  });

  it("removes only the obsolete policy generated by Incurator", () => {
    const geminiDir = freshGeminiDir();
    const policyDir = join(geminiDir, "policies");
    const policyPath = join(policyDir, "incurator-read.toml");
    mkdirSync(policyDir, { recursive: true });
    writeFileSync(policyPath, `${generatedPolicyHeader}\n[[rule]]\ntoolName = "read_file"\n`);

    syncAgyHeadlessReadPermission(geminiDir);

    expect(existsSync(policyPath)).toBe(false);
  });

  it("preserves a same-named user policy", () => {
    const geminiDir = freshGeminiDir();
    const policyDir = join(geminiDir, "policies");
    const policyPath = join(policyDir, "incurator-read.toml");
    mkdirSync(policyDir, { recursive: true });
    writeFileSync(policyPath, "# user policy\n[[rule]]\ntoolName = \"read_file\"\n");

    syncAgyHeadlessReadPermission(geminiDir);

    expect(readFileSync(policyPath, "utf-8")).toContain("# user policy");
  });

  it("leaves no temporary settings file after replacement", () => {
    const geminiDir = freshGeminiDir();

    syncAgyHeadlessReadPermission(geminiDir);

    const cliDir = join(geminiDir, "antigravity-cli");
    expect(readdirSync(cliDir).filter((name) => name.includes(".incurator-")).length).toBe(0);
  });
});

describe("LLM quota errors", () => {
  it("recognizes quota and capacity failures from CLI/API providers", () => {
    expect(isQuotaErrorMessage("RESOURCE_EXHAUSTED: quota exceeded")).toBe(true);
    expect(isQuotaErrorMessage("429 rate limit reached")).toBe(true);
    expect(isQuotaErrorMessage("No capacity available")).toBe(true);
    expect(isQuotaErrorMessage("plain auth error")).toBe(false);
  });

  it("formats a user-visible sidechat message", () => {
    const text = formatQuotaErrorMessage("antigravity", "Individual quota reached");
    expect(text).toContain("reported a quota, rate-limit, or capacity error");
    expect(text).not.toContain("Switch provider/model");
    expect(text).toContain("has not verified account usage");
  });

  it("never treats the model's own answer as quota evidence", () => {
    // The reported bug: quota was fine, but every answer failed with "antigravity
    // quota or capacity is currently unavailable". `isQuotaErrorMessage` is a
    // keyword matcher and the call site fed it `stderr + "\n" + stdout`, where
    // stdout IS the answer. "capacity", "quota", "429" and "rate limit" are
    // ordinary words in CUDA and computer-vision writing, so a complete,
    // already-paid-for answer was discarded for containing one.
    const answers = [
      "CUDA occupancy is limited by register capacity per SM.",
      "The model's capacity to represent the manifold is bounded.",
      "See line 429 of the derivation for the Plücker form.",
      "The rate limit of convergence is quadratic.",
    ];
    for (const answer of answers) {
      const evidence = quotaEvidenceFor("", answer, answer);
      expect(isQuotaErrorMessage(evidence)).toBe(false);
    }
  });

  it("still reads stderr as quota evidence when an answer came back", () => {
    const evidence = quotaEvidenceFor("RESOURCE_EXHAUSTED", "some answer", "some answer");
    expect(isQuotaErrorMessage(evidence)).toBe(true);
  });

  it("reads stdout as quota evidence only when there is no answer", () => {
    // Some CLIs print the refusal to stdout rather than stderr, so an empty
    // answer must still be classifiable.
    expect(isQuotaErrorMessage(quotaEvidenceFor("", "429 rate limit reached", ""))).toBe(true);
    expect(isQuotaErrorMessage(quotaEvidenceFor("Individual quota reached", "", ""))).toBe(true);
  });

  it("does not invent quota evidence out of an ordinary failure", () => {
    expect(isQuotaErrorMessage(quotaEvidenceFor("segfault", "", ""))).toBe(false);
  });

  it("matches the phrases providers actually emit", () => {
    // Mirrors the backend's `_is_capacity_error` (llm.py), which has always
    // matched provider PHRASES rather than bare words.
    for (const real of [
      "No capacity available",
      "MODEL_CAPACITY_EXHAUSTED",
      "QUOTA_EXHAUSTED",
      "RESOURCE_EXHAUSTED",
      "TerminalQuotaError",
      "you have exhausted your capacity for today",
      "Individual quota reached",
      "429 Too Many Requests",
      "insufficient balance",
      "Error: rate limit exceeded, retry in 30s",
    ]) {
      expect(isQuotaErrorMessage(real)).toBe(true);
    }
  });

  it("does not fire on bare words used in ordinary prose", () => {
    // The words alone are ordinary vocabulary. Only phrases a provider really
    // emits should count -- a false positive destroys a paid-for answer, while
    // a false negative only costs the friendly 'switch provider' hint, since
    // the raw CLI error is surfaced either way.
    for (const prose of [
      "register capacity per SM limits occupancy",
      "the model has enough capacity for this",
      "your quota of attention is finite",
      "cache capacity is 48 KB",
    ]) {
      expect(isQuotaErrorMessage(prose)).toBe(false);
    }
  });

  it("does not read a typed id as an HTTP 429", () => {
    // The backend hit exactly this hazard and strips typed ids before matching
    // (ingest_worker.py): a span id reading SPAN-13850308 made a permanent
    // failure look transient. `ATM-429abc12` contains "429". Here the word
    // boundary already provides it — an id's hex run flanks its digits with hex
    // characters — so this pins the guarantee, not a particular mechanism.
    expect(isQuotaErrorMessage("could not resolve ATM-429abc12")).toBe(false);
    expect(isQuotaErrorMessage("SPAN-429fffff missing from the batch")).toBe(false);
    // ...while a real status code still counts
    expect(isQuotaErrorMessage("HTTP 429 from the provider")).toBe(true);
  });

  it("does not fire on a digit run that merely contains 429", () => {
    expect(isQuotaErrorMessage("processed 14293 tokens")).toBe(false);
  });

  it("does not count codex's raw event stream as an answer", () => {
    // `emittedAnswer` falls back to raw stdout for codex so the "did we answer
    // at all" branches keep working. Quota evidence must NOT inherit that
    // fallback: codex prints JSON events to stdout, so treating the event
    // stream as an answer would stop stdout being scanned and hide a refusal
    // printed inside it.
    const events = '{"type":"error","message":"RESOURCE_EXHAUSTED"}';
    const answer = userVisibleAnswer("openai", "", events);
    expect(answer).toBe("");
    expect(isQuotaErrorMessage(quotaEvidenceFor("", events, answer))).toBe(true);
  });

  it("counts codex's extracted answer text as an answer", () => {
    const answer = userVisibleAnswer("openai", "  register capacity notes  ", "{...}");
    expect(answer).toBe("register capacity notes");
    expect(isQuotaErrorMessage(quotaEvidenceFor("", "{...}", answer))).toBe(false);
  });

  it("uses stdout as the answer for the streaming CLI providers", () => {
    expect(userVisibleAnswer("antigravity", "", "  the answer  ")).toBe("the answer");
    expect(userVisibleAnswer("claude", "", "")).toBe("");
  });
});

describe("MCP tool result display", () => {
  it("keeps curator_query trace parseable while dropping oversized answers", () => {
    const raw = JSON.stringify({
      ok: true,
      question: "What is result 19.4?",
      answer: "A".repeat(4000),
      route: "global",
      trace_id: "QTR-1234abcd",
      trace: {
        matched_concepts: ["CON-1234abcd"],
        source_ids: [],
        source_paths: ["03_Concepts/CON-1234abcd.md"],
        latency_ms: 42,
        l3_complete: true,
      },
    });

    const display = formatMcpToolResultForDisplay("mcp_incurator_curator_query", raw);
    const parsed = JSON.parse(display);

    expect(parsed.trace_id).toBe("QTR-1234abcd");
    expect(parsed.trace.matched_concepts).toEqual(["CON-1234abcd"]);
    expect(parsed.answer).toBeUndefined();
    expect(display).not.toContain("AAAA");
  });

  it("keeps curator_query failure diagnostics and top-level trace lists", () => {
    const raw = JSON.stringify({
      ok: false,
      question: "Why did synthesis fail?",
      route: "local",
      trace_id: "QTR-failed01",
      error: "Antigravity CLI returned no output.",
      prompt_trace_ids: ["PTR-failed01"],
      warnings: ["retrieval evidence retained"],
      trace: {
        trace_id: "QTR-failed01",
        prompt_trace_ids: ["PTR-failed01"],
        source_span_ids: ["SPAN-failed01"],
        latency_ms: 12,
        l3_complete: true,
      },
    });

    const display = formatMcpToolResultForDisplay(
      "mcp_incurator_curator_query",
      raw
    );
    const parsed = JSON.parse(display);

    expect(parsed.error).toBe("Antigravity CLI returned no output.");
    expect(parsed.prompt_trace_ids).toEqual(["PTR-failed01"]);
    expect(parsed.warnings).toEqual(["retrieval evidence retained"]);
    expect(parsed.trace.prompt_trace_ids).toEqual(["PTR-failed01"]);
  });

  it("still truncates non-curator tool results", () => {
    const display = formatMcpToolResultForDisplay("mcp_other_tool", "A".repeat(1000));

    expect(display.length).toBeLessThan(650);
    expect(display.endsWith("…")).toBe(true);
  });
});

describe("shouldInjectMcpTools (popover tool isolation, v0.19.0)", () => {
  it("never injects tools when the surface declares toolPolicy 'none'", () => {
    // Even with an MCP manager present and an OpenAI-compat provider (not CLI),
    // an ephemeral surface (popover) gets ZERO tools.
    expect(shouldInjectMcpTools("none", true, false)).toBe(false);
    expect(shouldInjectMcpTools("none", true, true)).toBe(false);
    expect(shouldInjectMcpTools("none", false, false)).toBe(false);
  });

  it("injects tools for the auto sidechat path only when an MCP manager exists and not on CLI", () => {
    expect(shouldInjectMcpTools("auto", true, false)).toBe(true);
    // No MCP manager → no tools.
    expect(shouldInjectMcpTools("auto", false, false)).toBe(false);
    // CLI providers route tools through the CLI, not the request body.
    expect(shouldInjectMcpTools("auto", true, true)).toBe(false);
  });

  it("never injects MCP tools for the popover's local-only policy (v0.41.0)", () => {
    // Behavioral guarantee, not a prompt-string one: the popover keeps zero MCP
    // tools under EVERY combination of manager presence and CLI routing.
    for (const hasManager of [true, false]) {
      for (const useCli of [true, false]) {
        expect(shouldInjectMcpTools("local-only", hasManager, useCli)).toBe(false);
      }
    }
  });

  it("maps the popover profile policy to a refused MCP injection", () => {
    for (const hasManager of [true, false]) {
      for (const useCli of [true, false]) {
        expect(shouldInjectMcpTools(POPOVER_PROFILE.toolPolicy, hasManager, useCli)).toBe(false);
      }
    }
  });
});

describe("shouldInjectLocalTools (v0.41.0 local PDF reader)", () => {
  it("injects local tools for the popover when a runner exists", () => {
    expect(shouldInjectLocalTools("local-only", true, false)).toBe(true);
  });

  it("injects local tools for the sidechat auto path too", () => {
    expect(shouldInjectLocalTools("auto", true, false)).toBe(true);
  });

  it("never injects local tools for a fully tool-free surface", () => {
    expect(shouldInjectLocalTools("none", true, false)).toBe(false);
  });

  it("never injects local tools on CLI providers (locked decision)", () => {
    expect(shouldInjectLocalTools("local-only", true, true)).toBe(false);
    expect(shouldInjectLocalTools("auto", true, true)).toBe(false);
  });

  it("injects nothing without a runner", () => {
    expect(shouldInjectLocalTools("local-only", false, false)).toBe(false);
    expect(shouldInjectLocalTools("auto", false, false)).toBe(false);
  });

  it("resolves an explicit decision for every ToolPolicy value", () => {
    const policies: ToolPolicy[] = ["auto", "none", "local-only"];
    for (const policy of policies) {
      expect(typeof shouldInjectMcpTools(policy, true, false)).toBe("boolean");
      expect(typeof shouldInjectLocalTools(policy, true, false)).toBe("boolean");
      expect(typeof isEphemeralToolPolicy(policy)).toBe("boolean");
    }
  });
});

describe("isEphemeralToolPolicy (CLI sandbox gate, v0.23.0 + v0.41.0)", () => {
  it("treats local-only as ephemeral so the CLI sandbox is never relaxed", () => {
    // The local PDF reader is plugin-executed and hands the CLI agent no native
    // tools and no filesystem roots. Were "local-only" treated as non-ephemeral,
    // buildCliCommand would attach --add-dir vault/Zotero roots, swap Claude's
    // `--tools ""` for a disallowed-tools list, and give Codex workspace-write.
    expect(isEphemeralToolPolicy("local-only")).toBe(true);
    expect(isEphemeralToolPolicy("none")).toBe(true);
    expect(isEphemeralToolPolicy("auto")).toBe(false);
  });

  it("keeps the popover profile ephemeral", () => {
    expect(isEphemeralToolPolicy(POPOVER_PROFILE.toolPolicy)).toBe(true);
  });

  it("is the only thing buildCliCommand uses to decide ephemerality", () => {
    // Regression guard for the fail-open this PR's review found: a raw
    // `toolPolicy === "none"` comparison silently mishandles any third value.
    const clientSource = readFileSync(
      join(fileURLToPath(new URL(".", import.meta.url)), "llm/LLMClient.ts"),
      "utf8"
    );
    expect(clientSource).toContain("const ephemeral = isEphemeralToolPolicy(toolPolicy)");
    expect(clientSource).not.toContain('toolPolicy === "none"');
  });
});

describe("sanitizeOpenAIMessages", () => {
  it("drops assistant turns with neither content nor tool_calls", () => {
    const messages: LLMMessage[] = [
      { role: "system", content: "sys" },
      { role: "user", content: "hi" },
      { role: "assistant", content: "" }, // degenerate turn → 400 culprit
      { role: "user", content: "again" },
    ];
    const out = sanitizeOpenAIMessages(messages);
    expect(out).toHaveLength(3);
    expect(out.some((m) => m.role === "assistant")).toBe(false);
  });

  it("keeps assistant tool-call turns even with empty content", () => {
    const messages: LLMMessage[] = [
      { role: "user", content: "do it" },
      {
        role: "assistant",
        content: "",
        tool_calls: [
          { id: "c1", type: "function", function: { name: "f", arguments: "{}" } },
        ],
      },
      { role: "tool", tool_call_id: "c1", content: "result" },
    ];
    const out = sanitizeOpenAIMessages(messages);
    expect(out).toHaveLength(3);
  });

  it("keeps normal assistant turns and non-assistant roles untouched", () => {
    const messages: LLMMessage[] = [
      { role: "user", content: "q" },
      { role: "assistant", content: "real answer" },
    ];
    expect(sanitizeOpenAIMessages(messages)).toEqual(messages);
  });

  it("treats whitespace-only assistant content as empty", () => {
    const messages: LLMMessage[] = [
      { role: "assistant", content: "   \n  " },
    ];
    expect(sanitizeOpenAIMessages(messages)).toHaveLength(0);
  });
});

describe("normalizeOpenAIContent", () => {
  const identity = (c: any) => c;

  it("emits empty string (not null) for an assistant tool-call turn", () => {
    const msg: LLMMessage = {
      role: "assistant",
      content: "",
      tool_calls: [
        { id: "c1", type: "function", function: { name: "f", arguments: "{}" } },
      ],
    };
    expect(normalizeOpenAIContent(msg, identity)).toBe("");
  });

  it("emits empty string for an empty tool result turn", () => {
    const msg: LLMMessage = { role: "tool", tool_call_id: "c1", content: "" };
    expect(normalizeOpenAIContent(msg, identity)).toBe("");
  });

  it("passes real content through the mapper", () => {
    const msg: LLMMessage = { role: "assistant", content: "hello" };
    expect(normalizeOpenAIContent(msg, identity)).toBe("hello");
  });

  it("keeps null for empty user/system turns", () => {
    expect(normalizeOpenAIContent({ role: "user", content: "" }, identity)).toBe(
      null
    );
  });
});

describe("Antigravity CLI stderr recovery", () => {
  it("classifies agy progress lines as status, not answer text", () => {
    expect(isAntigravityStatusLine("Thinking...")).toBe(true);
    expect(isAntigravityStatusLine("- MCP servers available: incurator")).toBe(true);
    expect(isAntigravityStatusLine("The dual absolute quadric is a 4x4 symmetric matrix.")).toBe(false);
  });

  it("recovers answer-like stderr text while dropping progress lines", () => {
    const stderr = [
      "Thinking...",
      "Generating response",
      "The answer is 42.",
      "It follows from the selected passage.",
    ].join("\n");

    expect(extractAntigravityAnswerFromStderr(stderr)).toBe(
      "The answer is 42.\nIt follows from the selected passage."
    );
  });

  it("does not convert pure progress stderr into an answer", () => {
    expect(
      extractAntigravityAnswerFromStderr("Thinking...\nProcessing request\n")
    ).toBe("");
  });
});

describe("complete() per-call model override (v0.21.0 Convert-to-LaTeX fast model)", () => {
  function ollamaClient(model: string): LLMClient {
    const settings: PluginSettings = {
      ...DEFAULT_SETTINGS,
      provider: "ollama",
      model,
      ollamaHost: "http://localhost:11434",
    };
    // The Ollama non-streaming path uses global fetch and never touches `auth`.
    return new LLMClient(settings, {} as never);
  }

  function mockOllamaFetch(): ReturnType<typeof vi.fn> {
    const fetchMock = vi.fn(async () => ({
      ok: true,
      json: async () => ({ choices: [{ message: { content: "x" } }] }),
    }));
    globalThis.fetch = fetchMock as never;
    return fetchMock;
  }

  const messages: LLMMessage[] = [{ role: "user", content: "hi" }];

  it("sends the override model when opts.model is provided", async () => {
    const fetchMock = mockOllamaFetch();
    await ollamaClient("main-model").complete(messages, { model: "qwen2.5:0.5b" });
    const body = JSON.parse((fetchMock.mock.calls[0][1] as { body: string }).body);
    expect(body.model).toBe("qwen2.5:0.5b");
  });

  it("falls back to the main model when no opts are given (backward compatible)", async () => {
    const fetchMock = mockOllamaFetch();
    await ollamaClient("main-model").complete(messages);
    const body = JSON.parse((fetchMock.mock.calls[0][1] as { body: string }).body);
    expect(body.model).toBe("main-model");
  });

  it("falls back to the main model when the override is blank/whitespace", async () => {
    const fetchMock = mockOllamaFetch();
    await ollamaClient("main-model").complete(messages, { model: "   " });
    const body = JSON.parse((fetchMock.mock.calls[0][1] as { body: string }).body);
    expect(body.model).toBe("main-model");
  });
});

describe("Codex native vault access", () => {
  function commandFor(provider: PluginSettings["provider"], policy: ToolPolicy, image = false, knowledge = false, vault = "/vault with spaces") {
    const client = new LLMClient({ ...DEFAULT_SETTINGS, provider, sidechatKnowledgeEnabled: knowledge }, {} as never) as any;
    // Stub configuration I/O, not sandbox dispatch: the real wrapper must never
    // be reached by a Codex command, even when no external wrapper is available.
    client.syncCodexMcpConfig = () => undefined;
    client.getCliCwd = () => "/repo/.cache/cli";
    client.allowedRoots = () => ["/vault with spaces", "/external Zotero", "/external Zotero/storage"];
    client.sandboxWriteRoots = () => [vault];
    client._chatImagePaths = image ? ["/repo/.cache/cli/chat_images/run/image.png"] : [];
    client._chatImageRunDir = image ? "/repo/.cache/cli/chat_images/run" : null;
    client.wrapWithOsSandbox = () => { throw new Error("nested sandbox reached"); };
    return client.buildCliCommand("read original notes", "/cache/answer", provider, true, policy);
  }

  // Parse the actual per-launch overrides. A profile that is defined but
  // never selected would leave hidden shell reads unrestricted.
  function permissions(args: string[]) {
    const profile = args.find(a => a.startsWith("default_permissions="))?.split('"')[1];
    expect(profile).toBeTruthy();
    const entry = (key: string) => args.find(a => a.startsWith(`permissions.${profile}.${key}=`));
    return { profile, roots: entry("workspace_roots"), fs: entry("filesystem") };
  }

  it.each(["openai", "deepseek", "ollama"] as const)("launches %s Codex directly with vault-only write grants", (provider) => {
    const command = commandFor(provider, "auto", true);
    expect(command.command).toBe("codex");
    expect(command.args.slice(0, 3)).toEqual(["--profile", "obsidian", "exec"]);
    const { roots, fs } = permissions(command.args);
    expect(roots).toContain('"/vault with spaces"=true');
    expect(roots).toContain('"/repo/.cache/cli/chat_images/run"=true');
    expect(fs).toContain('":root"="read"');
    expect(fs).toContain('":workspace_roots"={"."="write"');
    expect(command.args.join(" ")).not.toContain("/external Zotero");
    expect(command.args).toContain('approval_policy="never"');
    expect(command.args).toContain("--strict-config");
    expect(command.args).toContain("--ephemeral");
    expect(command.args).not.toContain("--sandbox");
    expect(command.args).not.toContain("--add-dir");
    expect(command.args).not.toContain("danger-full-access");
    expect(command.stdin).toBe("read original notes");
    expect(command.args).toContain("--output-last-message");
  });

  it.each(["none", "local-only"] as const)("keeps %s read-only even with images", (policy) => {
    const command = commandFor("openai", policy, true);
    expect(command.command).toBe("codex");
    const { fs } = permissions(command.args);
    expect(fs).toContain('":workspace_roots"={"."="read"');
    expect(fs).not.toContain('"write"');
    expect(fs).toContain('"/vault with spaces/.curator/*sessions*"="deny"');
    expect(command.args).not.toContain("--add-dir");
  });

  it.each([false, true])("blocks chat history independently of Knowledge = %s", knowledge => {
    const { fs, profile, roots } = permissions(commandFor("openai", "auto", false, knowledge).args);
    expect(profile).not.toBe(permissions(commandFor("openai", "auto").args).profile);
    expect(roots).not.toContain("chat_images");
    for (const path of [
      ".curator/sessions.json", "/vault with spaces/.curator/*sessions*", ".curator/runtime",
      ".curator/session-evidence",
      ".obsidian", "/vault with spaces/.obsidian*/**", ".stversions", ".curator/.stversions",
      "/repo/.cache/cli/codex-output-*", "/repo/.cache/cli/agy-*.log",
    ]) expect(fs).toContain(`"${path}"="deny"`);
    for (const dir of ["/repo/.cache", "/repo/.cache/cli/chat_images"]) {
      expect(fs).toContain(`"${dir}"={"."="deny"}`);
    }
    expect(fs).not.toContain('".curator"="deny"');
    expect(fs).not.toContain("Collections");
  });

  it("keeps literal vault names out of the glob syntax and quotes TOML keys", () => {
    const vault = '/연구 "lab" [2026]';
    const { roots, fs } = permissions(commandFor("openai", "auto", false, false, vault).args);
    expect(roots).toContain(`${JSON.stringify(vault)}=true`);
    const pattern = '/연구 "lab" \\[2026\\]/.curator/*sessions*';
    expect(fs).toContain(`${JSON.stringify(pattern)}="deny"`);
  });

  it("preserves a trailing space in the vault and blocks linked custom config and plugin roots", () => {
    const root = realpathSync(mkdtempSync(join(tmpdir(), "incurator-privacy-")));
    try {
      const vault = join(root, "notes $HOME ");
      const config = join(root, "config [lab]");
      const plugin = join(root, "linked plugin");
      for (const dir of [vault, vault.trim(), config, plugin]) mkdirSync(dir);
      symlinkSync(config, join(vault, ".desktop"), "dir");
      symlinkSync(plugin, join(config, "incurator"), "dir");
      const client = new LLMClient(DEFAULT_SETTINGS, {} as never, vault, undefined, undefined, undefined,
        { configDir: ".desktop", pluginDir: ".desktop/incurator" }) as any;
      client.getCliCwd = () => join(root, "repo/.cache/cli");
      const args = () => client.codexPermissions(false, null);
      const { fs, roots } = permissions(args());
      expect(roots).toContain(`${JSON.stringify(vault)}=true`);
      expect(roots).not.toContain(`${JSON.stringify(vault.trim())}=true`);
      expect(fs).toContain(`${JSON.stringify(config)}={"."="deny"}`);
      expect(fs).toContain(`${JSON.stringify(plugin)}={"."="deny"}`);
      // A link may change between two launches of the same plugin instance.
      rmSync(join(vault, ".desktop"));
      symlinkSync(root, join(vault, ".desktop"), "dir");
      expect(args).toThrow(/overlap/i);
    } finally {
      rmSync(root, { recursive: true, force: true });
    }
  });
});

describe("CLI tool-scope sandbox source contract (v0.23.0)", () => {
  const source = readFileSync(
    join(fileURLToPath(new URL(".", import.meta.url)), "llm", "LLMClient.ts"),
    "utf8",
  );

  it("drops the dangerous agy blanket-skip + trust-workspace bypass", () => {
    expect(source).not.toContain("--dangerously-skip-permissions");
    expect(source).not.toContain('GEMINI_CLI_TRUST_WORKSPACE: "true"');
    expect(source).not.toContain('ANTIGRAVITY_TRUST_WORKSPACE: "true"');
  });

  it("keeps agy --sandbox so -p mode never hangs on a permission prompt", () => {
    // agy --sandbox auto-proceeds (no prompt → no hang); the OS sandbox does the
    // actual containment. Dropping both would reintroduce the original hang.
    expect(source).toContain('"--sandbox",');
    // bwrap availability is an in-process PATH lookup, NOT a synchronous sh spawn.
    expect(source).not.toContain('execFileSync("sh"');
    expect(source).toContain('existsSync(candidate)');
  });

  it("controls claude via the tool surface (--tools '' popover / --disallowedTools sidechat)", () => {
    expect(source).toContain('["--tools", ""]');
    expect(source).toContain('"--disallowedTools", "Bash", "Read", "Write", "Edit", "WebFetch"');
  });

  it("threads toolPolicy and retains OS wrapping for non-Codex CLIs", () => {
    expect(source).toContain("toolPolicy: ToolPolicy = \"auto\"");
    expect(source).toContain("return this.wrapWithOsSandbox(base, p);");
    expect(source).toContain("buildSandboxPlan({");
  });

  it("filters empty allowed roots before use (never --add-dir \"\")", () => {
    expect(source).toContain("if (!p) continue;");
    expect(source).toContain("realpathSync");
  });

  it("excludes the Zotero library from the sandbox WRITE roots (read-only reference)", () => {
    // Writable set = vault + getCliCwd only; Zotero is never writable (corruption risk).
    expect(source).toContain("private sandboxWriteRoots()");
    expect(source).toContain("this.resolveRoots([this.vaultRoot])");
    // The sandbox write-roots are built from sandboxWriteRoots() (vault-only), NOT
    // allowedRoots() (which still includes Zotero, for --add-dir read visibility).
    expect(source).toContain("const roots = [...this.sandboxWriteRoots(),");
    expect(source).not.toMatch(/const roots = \[\.\.\.this\.allowedRoots\(\)/);
  });

  it("reuses the shared expandPath helper (no duplicated ~-expansion regex)", () => {
    expect(source).toContain('from "../../utils/deviceRegistry"');
    expect(source).not.toContain("replace(/^~");
  });

  it("warns (not silently) when a non-agy CLI runs without the OS sandbox", () => {
    expect(source).toContain("OS sandbox unavailable");
    expect(source).toContain("logger.warn");
    // logger.warn already prepends [Incurator]; the legacy prefix must be gone
    // (no double-prefixing).
    expect(source).not.toContain("[incurator]");
  });

  it("writes the MCP initialize message only when child stdin is available", () => {
    expect(source).toContain('child.stdin?.write(JSON.stringify(initMessage) + "\\n")');
  });

  it("resolves --add-dir lazily — skipped on the tool-free ephemeral path", () => {
    expect(source).toContain("ephemeral ? [] : this.allowedRoots().flatMap");
  });

  it("realpaths sandbox paths so macOS firmlink (/var→/private/var) rules match", () => {
    // Seatbelt (subpath ...) only matches the REAL resolved path; an unresolved
    // path would not match the kernel's resolved write target, so cwd/output
    // files/sandbox rules must all use the canonical path.
    expect(source).toContain("realOr(homedir())");
    expect(source).toContain("realOr(this.cliTempDir())");
    // getCliCwd() returns the canonical (realpath'd) path at the source, so cwd,
    // output files, and the sandbox rule all agree without per-call-site resolving.
    expect(source).toContain("realpathSync(dir)");
  });

  it("stores device-local CLI caches in the project .cache/, not ~/.incurator", () => {
    // getCliCwd() resolves only to <repo>/.cache/cli, never the vault, ~/,
    // or OS tmp.
    expect(source).toContain('join(configured, ".cache", "cli")');
    expect(source).not.toContain('join(this.vaultRoot, ".curator", "runtime", "cli")');
    expect(source).toContain('const dir = join(this.cliCacheBase(), "tmp")');
    expect(source).toContain("tempEnv = { TMPDIR: tempDir, TEMP: tempDir, TMP: tempDir };");
    expect(source).toContain("Incurator CLI cache requires incuratorRepoPath.");
    expect(source).not.toContain('join(tmpdir(), "incurator-cli")');
    expect(source).not.toContain('join(homedir(), ".incurator-obsidian-agent-cli")');
    expect(source).not.toContain('join(homedir(), ".incurator", "tmp_images")');
  });

  it("syncAgyMcpConfig configures the live CLI permission without a blanket bypass", () => {
    expect(source).toContain("syncAgyHeadlessReadPermission(geminiDir)");
    expect(source).not.toContain("this.syncAgyReadPolicy()");
    expect(source).not.toContain("--dangerously-skip-permissions");
  });

  it("syncAgyMcpConfig auto-injects the incurator_fetch MCP server", () => {
    expect(source).toContain("INCURATOR_FETCH_MCP_KEY");
    expect(source).toContain("fetch_mcp_server.js");
    expect(source).toContain("FETCH_MCP_SERVER_SCRIPT");
  });
});

describe("Embedded fetch MCP server script", () => {
  it("is syntactically valid JavaScript", () => {
    // Strip the shebang (not valid inside new Function) before parsing.
    const body = FETCH_MCP_SERVER_SCRIPT.replace(/^#!.*\n/, "");
    expect(() => new Function(body)).not.toThrow();
  });

  it("contains the fetch_url tool definition", () => {
    expect(FETCH_MCP_SERVER_SCRIPT).toContain('name: "fetch_url"');
    expect(FETCH_MCP_SERVER_SCRIPT).toContain('"tools/list"');
    expect(FETCH_MCP_SERVER_SCRIPT).toContain('"tools/call"');
  });

  it("does not allow POST/PUT/DELETE — only GET", () => {
    // The script must use http.get / https.get, not http.request with arbitrary methods.
    expect(FETCH_MCP_SERVER_SCRIPT).toContain("mod.get(");
    expect(FETCH_MCP_SERVER_SCRIPT).not.toContain(".request(");
    expect(FETCH_MCP_SERVER_SCRIPT).not.toContain("method:");
  });
});

describe("CLI repository instruction exclusions", () => {
  it("skips regular parent instructions only, preserving linked files and vault rules", () => {
    const root = realpathSync(mkdtempSync(join(tmpdir(), "incurator-rules-")));
    try {
      const repo = join(root, "repo [copy]");
      const vault = join(root, "vault");
      mkdirSync(repo);
      mkdirSync(vault);
      writeFileSync(join(vault, "AGENTS.md"), "vault");
      symlinkSync(join(vault, "AGENTS.md"), join(repo, "AGENTS.md"));
      writeFileSync(join(repo, "GEMINI.md"), "developer");
      writeFileSync(join(repo, "CLAUDE.md"), "developer");
      const client = new LLMClient({ ...DEFAULT_SETTINGS, incuratorRepoPath: repo }, {} as never, vault) as any;
      client.resolveBwrap = () => "/usr/bin/bwrap";
      const command = (provider: string) => client.wrapWithOsSandbox({ command: provider, args: [] }, provider).args;
      const agy = command("antigravity").join(" ");
      expect(agy).toContain(join(repo, "GEMINI.md"));
      expect(agy).not.toContain("AGENTS.md");
      expect(agy).not.toContain("CLAUDE.md");
      const claude = command("claude");
      expect(JSON.parse(claude[claude.indexOf("--settings") + 1])).toEqual({
        claudeMdExcludes: [join(root, "repo [[]copy[]]", "CLAUDE.md")],
      });
      rmSync(join(repo, "GEMINI.md"));
      expect(command("antigravity").join(" ")).not.toContain("GEMINI.md");
      client.vaultRoot = repo;
      expect(command("claude")).not.toContain("--settings");
      client.getCliCwd = () => join(vault, ".cache", "cli");
      expect(command("antigravity").join(" ")).not.toContain("AGENTS.md");
    } finally {
      rmSync(root, { recursive: true, force: true });
    }
  });
});

describe("CLI model effort arguments", () => {
  function commandFor(settings: PluginSettings, modelOverride?: string): { args: string[] } {
    const client = new LLMClient(settings, {} as never) as any;
    client.syncClaudeMcpConfig = () => "/tmp/claude-mcp.json";
    client.syncCodexMcpConfig = () => undefined;
    client.getCliCwd = () => "/repo/.cache/cli";
    client.syncAgyMcpConfig = () => undefined;
    client.allowedRoots = () => [];
    client.wrapWithOsSandbox = (base: unknown) => base;
    client._chatImagePaths = [];
    client._chatImageRunDir = null;
    return client.buildCliCommand("hello", undefined, settings.provider, false, "auto", modelOverride);
  }

  it("omits Claude --effort for a no-effort model", () => {
    const command = commandFor({
      ...DEFAULT_SETTINGS,
      provider: "claude",
      model: "claude-haiku-4-5",
      claudeEffort: "",
    });
    expect(command.args).not.toContain("--effort");
  });

  it("passes Haiku 5.5 xhigh where Haiku 4.5 has no effort option", () => {
    const command = commandFor({
      ...DEFAULT_SETTINGS, provider: "claude", model: "claude-haiku-5-5", claudeEffort: "xhigh",
    });
    expect(command.args[command.args.indexOf("--effort") + 1]).toBe("xhigh");
  });

  it("passes Codex ultra through the CLI config override", () => {
    const command = commandFor({
      ...DEFAULT_SETTINGS,
      provider: "openai",
      model: "gpt-6.2-sol",
      codexReasoningEffort: "ultra",
    });
    expect(command.args).toContain('model_reasoning_effort="ultra"');
    expect(command.args).toContain("project_doc_max_bytes=0");
  });

  it("uses the override's supported effort instead of leaking the main model's level", () => {
    const codex = commandFor({
      ...DEFAULT_SETTINGS, provider: "openai", model: "gpt-6.2-sol", codexReasoningEffort: "ultra",
    }, "gpt-6-luna");
    expect(codex.args).toContain('model_reasoning_effort="medium"');
    const claude = commandFor({
      ...DEFAULT_SETTINGS, provider: "claude", model: "claude-opus-5-5", claudeEffort: "max",
    }, "claude-haiku-4-5");
    expect(claude.args).not.toContain("--effort");
  });

  it.each([
    ["gemini-4-hydrogen", "xhigh", "xhigh"],
    ["gemini-4-neon", "", "medium"],
    ["gemini-4-carbon", "xhigh", "medium"],
  ])("normalizes effort on the selected Antigravity family %s", (model, agentEffort, expected) => {
    const command = commandFor({
      ...DEFAULT_SETTINGS,
      provider: "antigravity",
      model,
      agentEffort,
    });
    expect(command.args).toContain("--model");
    expect(command.args[command.args.indexOf("--model") + 1]).toBe(model);
    expect(command.args).toContain("--effort");
    expect(command.args[command.args.indexOf("--effort") + 1]).toBe(expected);
  });

  it("omits Antigravity effort when the selected model has no effort dimension", () => {
    const command = commandFor({
      ...DEFAULT_SETTINGS,
      provider: "antigravity",
      model: "gemini-4-hydrogen-high",
      agentEffort: "medium",
    });
    expect(command.args).not.toContain("--effort");
  });
});

describe("chat image channel (v0.28.0)", () => {
  const source = readFileSync(
    join(fileURLToPath(new URL(".", import.meta.url)), "llm", "LLMClient.ts"),
    "utf8",
  );

  it("writes chat images to a per-run .cache/chat_images dir (not tmp_images) referenced by path", () => {
    expect(source).toContain('"chat_images"');
    expect(source).not.toContain('"tmp_images"');
    // Path reference + Read instruction mirrors the backend describe_image_via_cli.
    expect(source).toContain("Read the image file at ");
  });

  it("enables scoped Read for image turns only; text turns keep the hardened denylist", () => {
    // text-only / default claude denylist still lists Read (unchanged v0.23.0 contract)
    expect(source).toContain('"--disallowedTools", "Bash", "Read", "Write", "Edit", "WebFetch"');
    // image-turn claude denylist DROPS Read (Read allowed); others stay denied
    expect(source).toContain('"--disallowedTools", "Bash", "Write", "Edit", "WebFetch"');
    // gated on whether the assembled payload carried an image
    expect(source).toContain("hasImage");
    expect(source).toContain("this._chatImagePaths");
  });

  it("adds the image dir to --add-dir without dropping the existing allowed roots (agentic CLIs)", () => {
    expect(source).toContain("ephemeral ? [] : this.allowedRoots().flatMap");
    expect(source).toContain('addDirs.push("--add-dir"');
  });

  it("confines claude's image-turn --add-dir to the scoped image dir (no broad vault Read)", () => {
    // claude is the only provider that denies Read by default, so it is the only
    // one that re-enables Read for image turns. That Read MUST be scoped to the
    // image dir, not the broad allowed roots (vault + Zotero) — otherwise an
    // image turn could Read any vault file (defeats the v0.23.0 hardening).
    const start = source.indexOf('case "claude": {');
    expect(start).toBeGreaterThanOrEqual(0);
    const block = source.slice(start, source.indexOf('case "openai":', start));
    expect(block).toContain("const claudeAddDirs =");
    expect(block).toContain("hasImage && imageRunDir");
    expect(block).toContain('["--add-dir", imageRunDir]');
    expect(block).toContain("...claudeAddDirs");
    // The broad allowed-roots spread must NOT be what the claude branch emits.
    expect(block).not.toContain("...addDirs,");
  });

  it("cleans up the per-call image dir if streaming setup throws before spawn", () => {
    // getCliCwd()/buildCliCommand() can throw synchronously (e.g. no repo/vault
    // root). No child spawns, so neither close nor error fires — the setup must
    // be guarded so the image dir never leaks.
    expect(source).toContain("this.cleanupChatImageDir(imageRunDir);\n        reject(");
  });

  it("cleans up the per-call image dir and sweeps stale dirs on startup", () => {
    expect(source).toContain("private cleanupChatImageDir(");
    expect(source).toContain("rmSync");
    expect(source).toContain("sweepStaleChatImages");
  });

  it("resets per-call image state when (re)building the CLI prompt", () => {
    const start = source.indexOf("private messagesToCliPrompt(");
    expect(start).toBeGreaterThanOrEqual(0);
    const block = source.slice(start, start + 420);
    expect(block).toContain("this._chatImageRunDir = null");
    expect(block).toContain("this._chatImagePaths = []");
  });

  it("strips null bytes from the assembled CLI prompt (v0.42.2)", () => {
    // PDF text extraction can embed \0 which is valid in JS strings but fatal
    // in C-strings passed to OS execve via child_process.spawn(). The prompt
    // assembler must strip them at the single CLI funnel point.
    const start = source.indexOf("private messagesToCliPrompt(");
    expect(start).toBeGreaterThanOrEqual(0);
    const end = source.indexOf("private contentToCliText(", start);
    const block = source.slice(start, end);
    expect(block).toContain('.replace(/\\0/g, "")');
  });
});

describe("output-token truncation detection (v0.24.0)", () => {
  const sse = (obj: unknown) => `data: ${JSON.stringify(obj)}`;

  describe("mapOpenAIFinishReason", () => {
    it("maps `length` to a truncated terminal chunk", () => {
      expect(mapOpenAIFinishReason("length")).toEqual({
        done: true,
        finishReason: "length",
        truncated: true,
      });
    });

    it("maps `stop` / `tool_calls` to a clean (non-truncated) end", () => {
      expect(mapOpenAIFinishReason("stop")).toEqual({ done: true, finishReason: "stop" });
      expect(mapOpenAIFinishReason("tool_calls")).toEqual({ done: true, finishReason: "tool_calls" });
    });

    it("treats `content_filter` as a terminal but non-truncation reason", () => {
      const r = mapOpenAIFinishReason("content_filter");
      expect(r.done).toBe(true);
      expect(r.truncated).toBeUndefined();
    });

    it("keeps mid-stream deltas open (null finish_reason)", () => {
      expect(mapOpenAIFinishReason(null)).toEqual({ done: false });
      expect(mapOpenAIFinishReason(undefined)).toEqual({ done: false });
    });

    it("ends the stream on any other truthy finish_reason (no hang)", () => {
      expect(mapOpenAIFinishReason("function_call")).toEqual({ done: true, finishReason: "stop" });
      expect(mapOpenAIFinishReason("")).toEqual({ done: false });
    });
  });

  describe("Antigravity (Gemini) adapter", () => {
    it("flags MAX_TOKENS as truncated while still keeping the partial text", () => {
      const chunk = ADAPTERS.antigravity.parseStreamChunk(
        sse({ candidates: [{ content: { parts: [{ text: "partial" }] }, finishReason: "MAX_TOKENS" }] })
      );
      expect(chunk).toMatchObject({ text: "partial", done: true, finishReason: "length", truncated: true });
    });

    it("treats STOP as a clean finish (not truncated)", () => {
      const chunk = ADAPTERS.antigravity.parseStreamChunk(
        sse({ candidates: [{ content: { parts: [{ text: "done" }] }, finishReason: "STOP" }] })
      );
      expect(chunk).toMatchObject({ done: true, finishReason: "stop" });
      expect(chunk?.truncated).toBeUndefined();
    });

    it("maps a SAFETY/RECITATION block to content_filter, never truncated", () => {
      for (const reason of ["SAFETY", "RECITATION"]) {
        const chunk = ADAPTERS.antigravity.parseStreamChunk(
          sse({ candidates: [{ content: { parts: [{ text: "" }] }, finishReason: reason }] })
        );
        expect(chunk, reason).toMatchObject({ done: true, finishReason: "content_filter" });
        expect(chunk?.truncated).toBeUndefined();
      }
    });
  });

  describe("OpenAI / Ollama adapters", () => {
    it("flag finish_reason `length` as truncated", () => {
      for (const provider of ["openai", "ollama", "deepseek"] as const) {
        const chunk = ADAPTERS[provider].parseStreamChunk(
          sse({ choices: [{ delta: { content: "x" }, finish_reason: "length" }] })
        );
        expect(chunk, provider).toMatchObject({ done: true, finishReason: "length", truncated: true });
      }
    });
  });

  describe("Claude adapter", () => {
    it("flags message_delta stop_reason max_tokens as truncated", () => {
      const chunk = ADAPTERS.claude.parseStreamChunk(
        sse({ type: "message_delta", delta: { stop_reason: "max_tokens" } })
      );
      expect(chunk).toMatchObject({ finishReason: "length", truncated: true });
    });
  });
});

describe("the mid-stream kill path must not fire on ordinary prose", () => {
  it("does not classify prose about rate limiting as a quota error", () => {
    // These phrases ARE real provider errors, which is why the close-time check
    // still matches them — but that check runs `quotaEvidenceFor` first, so a
    // produced answer is never used as evidence. The mid-stream check has no
    // such protection: it kills the child process, destroying an answer the user
    // already paid for. `agy` can route the final answer through stderr, which
    // is exactly how such a sentence reaches this matcher.
    for (const text of [
      "The rate limit of convergence is governed by the spectral radius.",
      "Handle 'too many requests' by backing off exponentially.",
      "Section 4 discusses the rate_limit parameter in the config.",
    ]) {
      expect(isUnambiguousQuotaError(text)).toBe(false);
    }
  });

  it("still fires on phrasings only a provider error produces", () => {
    for (const text of [
      "TerminalQuotaError: no capacity available",
      "model_capacity_exhausted",
      "You have exhausted your capacity for this model",
      "insufficient balance",
      "HTTP 429 returned by the endpoint",
    ]) {
      expect(isUnambiguousQuotaError(text)).toBe(true);
    }
  });

  it("keeps the typed-id and token-count guarantees", () => {
    expect(isUnambiguousQuotaError("SPAN-429fffff resolved")).toBe(false);
    expect(isUnambiguousQuotaError("used 14293 tokens")).toBe(false);
  });

  it("the looser matcher still sees the ambiguous phrases, for close-time use", () => {
    expect(isQuotaErrorMessage("rate limit exceeded")).toBe(true);
    expect(isUnambiguousQuotaError("rate limit exceeded")).toBe(false);
  });
});

describe("per-launch chat identity", () => {
  it("allows array settings before the Codex wiki command without borrowing a sibling server's command", () => {
    const root = mkdtempSync(join(tmpdir(), "codex-chat-config-"));
    vi.stubEnv("CODEX_HOME", root);
    try {
      const client = new LLMClient({...DEFAULT_SETTINGS, mcpServers:[]}, {} as never, root) as any;
      const config = join(root, "config.toml");
      writeFileSync(config, '[mcp_servers."incurator"]\nargs = ["mcp"]\ncommand = "wiki"\n');
      expect(client.codexChatOverride("turn")).toEqual(["-c", 'mcp_servers.incurator.env.INCURATOR_CHAT_DIAGNOSTIC_CONTEXT="turn"']);
      writeFileSync(config, '[mcp_servers.incurator]\nargs = ["mcp"]\n[mcp_servers.other]\ncommand = "wiki"\n');
      expect(client.codexChatOverride("turn")).toEqual([]);
    } finally {
      vi.unstubAllEnvs();
      rmSync(root, {recursive:true, force:true});
    }
  });

  it.each(["openai", "antigravity", "claude"] as const)("limits %s diagnostics to the saved turn", provider => {
    const root = mkdtempSync(join(tmpdir(), "diagnostic-launch-"));
    try {
      const scope = {contractVersion:1, vaultId:root, sessionId:"s",
        assistantMessageId:"a", turnId:"t", launchId:"private-token"};
      const key = "INCURATOR_CHAT_DIAGNOSTIC_CONTEXT";
      const settings = {...DEFAULT_SETTINGS, provider, incuratorRepoPath:root,
        mcpServers:[{name:"incurator", command:"wiki", args:["mcp"], enabled:true},
          {name:"other", command:"other", args:[], enabled:true, env:{[key]:"stale"}}]};
      const client = new LLMClient(settings, {} as never, root) as any;
      client.syncAgyMcpConfig = vi.fn();
      client.syncCodexMcpConfig = vi.fn();
      client.wrapWithOsSandbox = (base: unknown) => base;
      const launch = (policy: string) => client.buildCliCommand("hello", undefined, provider, true, policy,
        undefined, undefined,scope);
      const saved = launch("auto");
      expect(JSON.parse(saved.env[key])).toEqual(scope);
      expect(saved.stdin ?? "").not.toContain(scope.launchId);
      expect(launch("none").env?.[key]).toBeUndefined();
      if (provider === "claude") {
        const path = saved.args[saved.args.indexOf("--mcp-config")+1];
        const servers = JSON.parse(readFileSync(path,"utf8")).mcpServers;
        expect(JSON.parse(servers.incurator.env[key])).toEqual(scope);
        expect(servers.other.env[key]).toBeUndefined();
        expect(launch("auto").args).not.toContain(path);
      }
      if (provider === "openai") {
        expect(saved.args.some((arg:string) => arg.includes("mcp_servers.incurator.env." + key))).toBe(true);
      }
    } finally { rmSync(root,{recursive:true,force:true}); }
  });
});

describe("scoped Antigravity language server", () => {
  it.skipIf(process.platform === "win32")("caches a successful sandboxed help probe by executable signature", async () => {
    const root = mkdtempSync(join(tmpdir(), "agt-probe-"));
    try {
      const cli = join(root,"agy");
      const settings = {...DEFAULT_SETTINGS, provider:"antigravity" as const, incuratorRepoPath:root};
      const client = new LLMClient(settings, {} as never, root) as any;
      client.getAugmentedEnv = () => ({PATH:root});
      client.syncAgyMcpConfig = vi.fn();
      const wrap = vi.fn((base: unknown) => base);
      client.wrapWithOsSandbox = wrap;
      expect(await client.supportsAgyNoServer()).toBe(false);
      writeFileSync(cli, '#!/bin/sh\n[ "$1" = "--help" ] || exit 2\necho "     --no-server     Embedded mode"\n', {mode:0o700});
      expect(await Promise.all([client.supportsAgyNoServer(),client.supportsAgyNoServer()])).toEqual([true,true]);
      expect(wrap).toHaveBeenCalledTimes(1);
      const launch = (scope?: object) => client.buildCliCommand("hello",undefined,"antigravity",true,
        "auto",undefined,undefined,scope,true);
      expect(launch({launchId:"one"}).args).toContain("--no-server");
      expect(launch().args).not.toContain("--no-server");
      writeFileSync(cli, '#!/bin/sh\necho "  --no-server"\nexit 2\n');
      expect(await client.supportsAgyNoServer()).toBe(false);
      writeFileSync(cli, '#!/bin/sh\necho "   --no-server-other"\n');
      expect(await client.supportsAgyNoServer()).toBe(false);
    } finally { rmSync(root, {recursive:true,force:true}); }
  });
});
