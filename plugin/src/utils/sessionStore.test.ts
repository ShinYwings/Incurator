import { describe, expect, it, vi } from "vitest";
import type { App, PluginManifest } from "obsidian";
import type { SessionData } from "../types";
import {
  SessionStoreBlockedError,
  readSessionStore,
  writeMergedSessionStore,
} from "./sessionStore";
import type { VaultTextAdapter } from "./durableJsonStore";

// Exercise the real load, coalescer and commit installation without a vault.
vi.mock("obsidian", () => ({
  Plugin: class {
    constructor(readonly app: unknown, readonly manifest: unknown) {}
    async loadData() { return {}; }
  },
  ItemView: class {}, MarkdownView: class {}, Modal: class {}, SuggestModal: class {},
  FuzzySuggestModal: class {}, PluginSettingTab: class {}, TFile: class {},
  Component: class {}, AbstractInputSuggest: class {}, MarkdownRenderChild: class {}, Notice: class {}, setIcon: vi.fn(),
}));
vi.mock("../ui/externalPdfView", () => ({ ExternalPdfView: class {}, EXTERNAL_PDF_VIEW_TYPE: "pdf" }));
vi.mock("../ui/externalPdfRegistry", () => ({}));
vi.mock("../ui/diffViewer", () => ({ DiffViewer: class {} }));

// An extensionless runtime import can load the packed main.js instead.
const entry = "../../main.ts";
const { default: ObsidianAIAgent } = await import(entry) as typeof import("../../main");

class MemoryAdapter implements VaultTextAdapter {
  readonly files = new Map<string, string>();
  readonly unreadable = new Set<string>();
  failRename = false;
  failProcessAfterUpdate = false;
  failTempWriteAfterCreate = false;
  beforeProcess?: (path: string) => void;

  async mkdir(path: string): Promise<void> {
    this.files.set(path, "");
  }

  async exists(path: string): Promise<boolean> {
    return this.files.has(path);
  }

  async read(path: string): Promise<string> {
    if (this.unreadable.has(path)) throw new Error("permission denied");
    const value = this.files.get(path);
    if (value === undefined) throw new Error("missing");
    return value;
  }

  async write(path: string, data: string): Promise<void> {
    this.files.set(path, data);
    if (this.failTempWriteAfterCreate && path.includes(".tmp-")) {
      throw new Error("interrupted temp write");
    }
  }

  async rename(source: string, target: string): Promise<void> {
    if (this.failRename) throw new Error("interrupted rename");
    const value = this.files.get(source);
    if (value === undefined) throw new Error("missing temp");
    this.files.set(target, value);
    this.files.delete(source);
  }

  async remove(path: string): Promise<void> {
    this.files.delete(path);
  }

  async process(path: string, update: (raw: string) => string): Promise<string> {
    const beforeProcess = this.beforeProcess;
    this.beforeProcess = undefined;
    beforeProcess?.(path);
    if (this.unreadable.has(path)) throw new Error("permission denied");
    const current = this.files.get(path);
    if (current === undefined) throw new Error("missing");
    const next = update(current);
    if (this.failProcessAfterUpdate) {
      this.failProcessAfterUpdate = false;
      throw new Error("interrupted process commit");
    }
    this.files.set(path, next);
    return next;
  }
}

function data(id: string, updatedAt: number): SessionData {
  return {
    chatSessions: [
      {
        id,
        title: id,
        createdAt: updatedAt,
        updatedAt,
        messages: [],
      },
    ],
    activeChatSessionId: id,
  };
}

describe("session save dispatch", () => {
  const path = ".curator/sessions.json";

  async function loaded(existing = true) {
    const adapter = new MemoryAdapter();
    if (existing) {
      await adapter.mkdir(".curator");
      adapter.files.set(path, JSON.stringify(data("local", 1)));
    }
    const plugin = new ObsidianAIAgent({ vault: { adapter } } as unknown as App, {} as PluginManifest);
    await plugin.loadSessionData();
    return { adapter, plugin };
  }

  it("bypasses preflight on proven stores and retains the remote winner", async () => {
    const { adapter, plugin } = await loaded();
    const exists = vi.spyOn(adapter, "exists");
    const read = vi.spyOn(adapter, "read");
    const process = vi.spyOn(adapter, "process");
    adapter.beforeProcess = () => adapter.files.set(path, JSON.stringify(data("local", 3)));
    plugin.sessionData = data("local", 2);
    await plugin.saveSessionData();
    expect(plugin.sessionData.chatSessions[0].updatedAt).toBe(3);
    expect(process).toHaveBeenCalledOnce();
    expect(exists).not.toHaveBeenCalled();
    expect(read).not.toHaveBeenCalled();
  });

  it("uses guarded creation exactly once, even when process might create an empty file", async () => {
    const { adapter, plugin } = await loaded(false);
    const process = vi.spyOn(adapter, "process");
    const exists = vi.spyOn(adapter, "exists");
    const rename = vi.spyOn(adapter, "rename");
    plugin.sessionData = data("new", 1);
    await plugin.saveSessionData();
    expect(process).not.toHaveBeenCalled();
    expect(rename).toHaveBeenCalledOnce();
    expect(exists).toHaveBeenCalledWith(path);
    exists.mockClear();
    await plugin.saveSessionData();
    expect(process).toHaveBeenCalledOnce();
    expect(exists).not.toHaveBeenCalled();
  });

  it("keeps later edits live and reports each of three overlapping saves independently", async () => {
    const { adapter, plugin } = await loaded();
    const process = adapter.process.bind(adapter);
    let release!: () => void;
    let entered!: () => void;
    const started = new Promise<void>(resolve => { entered = resolve; });
    const wait = new Promise<void>(resolve => { release = resolve; });
    let secondEntered!: () => void;
    let finishSecond!: () => void;
    const secondStarted = new Promise<void>(resolve => { secondEntered = resolve; });
    const waitSecond = new Promise<void>(resolve => { finishSecond = resolve; });
    const commits: number[] = [];
    adapter.process = async (target, update) => {
      if (!commits.length) {
        entered();
        await wait;
      } else if (commits.length === 1) {
        secondEntered();
        await waitSecond;
      }
      const raw = await process(target, update);
      commits.push(JSON.parse(raw).chatSessions[0].updatedAt);
      return raw;
    };
    plugin.sessionData.chatSessions[0].updatedAt = 2;
    const first = plugin.saveSessionData();
    await started;
    plugin.sessionData.chatSessions[0].updatedAt = 3;
    const next = plugin.saveSessionData();
    release();
    const firstProof = await first;
    await secondStarted;
    expect(plugin.sessionData.chatSessions[0].updatedAt).toBe(3);
    expect(firstProof.chatSessions[0].updatedAt).toBe(2);
    plugin.sessionData.chatSessions[0].title = "latest";
    plugin.sessionData.chatSessions[0].updatedAt = 4;
    const third = plugin.saveSessionData();
    finishSecond();
    expect((await next).chatSessions[0].title).toBe("local");
    expect((await third).chatSessions[0].title).toBe("latest");
    expect(commits).toEqual([2, 3, 4]);
    expect(plugin.sessionData.chatSessions[0]).toMatchObject({ updatedAt: 4, title: "latest" });
  });

  it("keeps the queued edit retryable after a failed second commit", async () => {
    const { adapter, plugin } = await loaded();
    let second!: Promise<SessionData>;
    adapter.beforeProcess = () => {
      plugin.sessionData.chatSessions[0].updatedAt = 3;
      adapter.beforeProcess = () => { adapter.failProcessAfterUpdate = true; };
      second = plugin.saveSessionData();
    };
    plugin.sessionData.chatSessions[0].updatedAt = 2;
    await plugin.saveSessionData();
    await expect(second).rejects.toThrow("interrupted process commit");
    expect(plugin.sessionData.chatSessions[0].updatedAt).toBe(3);
    expect(JSON.parse(adapter.files.get(path)!).chatSessions[0].updatedAt).toBe(2);
    await plugin.saveSessionData();
    expect(JSON.parse(adapter.files.get(path)!).chatSessions[0].updatedAt).toBe(3);
  });

  it("never recreates a disappeared proven store from stale memory", async () => {
    const { adapter, plugin } = await loaded();
    adapter.files.delete(path);
    await expect(plugin.saveSessionData()).rejects.toThrow("missing");
    expect(adapter.files.has(path)).toBe(false);
  });

  it("diagnoses pre-callback failures and only blocks an invalid store", async () => {
    const { adapter, plugin } = await loaded();
    vi.spyOn(adapter, "process").mockRejectedValueOnce(new Error("busy"));
    await expect(plugin.saveSessionData()).rejects.toThrow("busy");
    await plugin.saveSessionData();
    adapter.unreadable.add(path);
    await expect(plugin.saveSessionData()).rejects.toThrow("unreadable");
    await expect(plugin.saveSessionData()).rejects.toThrow("read-only");
  });

  it("blocks invalid new bytes without a preflight or a second parse of confirmed bytes", async () => {
    const { adapter, plugin } = await loaded();
    const parse = vi.spyOn(JSON, "parse");
    try {
      await plugin.saveSessionData();
      const committed = adapter.files.get(path);
      expect(parse.mock.calls.some(([raw]) => raw === committed)).toBe(false);
    } finally {
      parse.mockRestore();
    }
    const invalid = '{"chatSessions":[{"messages":null}]}';
    adapter.files.set(path, invalid);
    await expect(plugin.saveSessionData()).rejects.toThrow("corrupt");
    expect(adapter.files.get(path)).toBe(invalid);
    await expect(plugin.saveSessionData()).rejects.toThrow("read-only");
  });

  it("only installs the validated adapter result, including transformed or corrupt text", async () => {
    const { adapter, plugin } = await loaded();
    let returned = JSON.stringify(data("peer", 2));
    adapter.process = async (target, update) => {
      update(adapter.files.get(target)!);
      adapter.files.set(target, returned);
      return returned;
    };
    await plugin.saveSessionData();
    expect(plugin.sessionData.activeChatSessionId).toBe("peer");
    returned = "{}";
    await expect(plugin.saveSessionData()).rejects.toThrow("corrupt");
    expect(plugin.sessionData.activeChatSessionId).toBe("peer");
  });
});

describe("durable session store", () => {
  const path = ".curator/sessions.json";

  it("distinguishes missing, corrupt, and unreadable canonical state", async () => {
    const adapter = new MemoryAdapter();
    expect((await readSessionStore(adapter, path)).kind).toBe("missing");

    adapter.files.set(path, '{"chatSessions":');
    expect((await readSessionStore(adapter, path)).kind).toBe("corrupt");

    adapter.files.set(path, '{"chatSessions":[{"id":"damaged","messages":null}]}');
    expect((await readSessionStore(adapter, path)).kind).toBe("corrupt");

    adapter.unreadable.add(path);
    expect((await readSessionStore(adapter, path)).kind).toBe("unreadable");
  });

  it("preserves corrupt bytes and blocks ordinary saves", async () => {
    const adapter = new MemoryAdapter();
    const corrupt = '{"chatSessions":';
    adapter.files.set(path, corrupt);

    await expect(writeMergedSessionStore(adapter, path, data("local", 2)))
      .rejects.toBeInstanceOf(SessionStoreBlockedError);
    expect(adapter.files.get(path)).toBe(corrupt);
  });

  it("serializes concurrent merge-on-save operations", async () => {
    const adapter = new MemoryAdapter();
    adapter.files.set(path, JSON.stringify(data("remote", 1)));

    await Promise.all([
      writeMergedSessionStore(adapter, path, data("linux", 2)),
      writeMergedSessionStore(adapter, path, data("macos", 3)),
    ]);

    const stored = JSON.parse(adapter.files.get(path) || "{}") as SessionData;
    expect(stored.chatSessions.map((session) => session.id).sort())
      .toEqual(["linux", "macos", "remote"]);
  });

  it("merges a peer arrival visible at the atomic process boundary", async () => {
    const adapter = new MemoryAdapter();
    adapter.files.set(path, JSON.stringify(data("remote", 1)));
    adapter.beforeProcess = () => {
      adapter.files.set(
        path,
        JSON.stringify({
          chatSessions: [
            ...data("remote", 1).chatSessions,
            ...data("peer", 2).chatSessions,
          ],
          activeChatSessionId: "peer",
        })
      );
    };

    await writeMergedSessionStore(adapter, path, data("local", 3));

    const stored = JSON.parse(adapter.files.get(path) || "{}") as SessionData;
    expect(stored.chatSessions.map((session) => session.id).sort())
      .toEqual(["local", "peer", "remote"]);
  });

  it("honors a peer deletion tombstone arriving at commit time", async () => {
    const adapter = new MemoryAdapter();
    adapter.files.set(path, JSON.stringify(data("stale", 1)));
    adapter.beforeProcess = () => {
      adapter.files.set(
        path,
        JSON.stringify({
          ...data("stale", 1),
          deletedSessionIds: ["stale"],
        })
      );
    };

    await writeMergedSessionStore(adapter, path, data("stale", 2));

    const stored = JSON.parse(adapter.files.get(path) || "{}") as SessionData;
    expect(stored.chatSessions).toEqual([]);
    expect(stored.deletedSessionIds).toEqual(["stale"]);
  });

  it("preserves structural corruption injected at the process boundary", async () => {
    const adapter = new MemoryAdapter();
    adapter.files.set(path, JSON.stringify(data("existing", 1)));
    const corrupt = '{"chatSessions":';
    adapter.beforeProcess = () => adapter.files.set(path, corrupt);

    await expect(writeMergedSessionStore(adapter, path, data("new", 2)))
      .rejects.toBeInstanceOf(SessionStoreBlockedError);
    expect(adapter.files.get(path)).toBe(corrupt);
  });

  it("leaves the previous file intact when atomic process commit fails", async () => {
    const adapter = new MemoryAdapter();
    const original = JSON.stringify(data("existing", 1));
    adapter.files.set(path, original);
    adapter.failProcessAfterUpdate = true;

    await expect(writeMergedSessionStore(adapter, path, data("new", 2)))
      .rejects.toThrow("interrupted process commit");
    expect(adapter.files.get(path)).toBe(original);
    await expect(writeMergedSessionStore(adapter, path, data("recovered", 3)))
      .resolves.toBeDefined();
  });

  it("cleans a partially written temp sibling during initial creation", async () => {
    const adapter = new MemoryAdapter();
    adapter.failTempWriteAfterCreate = true;

    await expect(writeMergedSessionStore(adapter, path, data("new", 2)))
      .rejects.toThrow("interrupted temp write");
    expect(adapter.files.has(path)).toBe(false);
    expect([...adapter.files.keys()].filter((key) => key.includes(".tmp-"))).toEqual([]);
  });
});

describe("sessions.json sync status must not be misdescribed", () => {
  it("main.ts does not call sessions.json device-local", async () => {
    const { readFileSync } = await import("fs");
    const { fileURLToPath } = await import("url");
    const { join } = await import("path");
    const dir = fileURLToPath(new URL(".", import.meta.url));
    const source = readFileSync(join(dir, "..", "..", "main.ts"), "utf8");

    // `.curator/sessions.json` IS synced across devices. `.stignore` excludes
    // only state.sqlite and runtime/ under .curator/; SYNC_IGNORE_GUIDE.md
    // says sessions.json "may be synchronized because the plugin merges by
    // session"; types.ts calls it "sync-safe"; and `deletedSessionIds` exists
    // precisely so a deletion on one device propagates to another.
    //
    // main.ts described it as "device-local" until v0.69.3, directly above the
    // code that owns the file. That is the comment a person reads before
    // changing its schema -- and a schema change to a file that syncs is a
    // CROSS-DEVICE TRANSPORT change, where an older plugin on another device
    // reads what a newer one wrote.
    const line = source
      .split("\n")
      .find((l) => l.includes("sessions.json") && /device-local/i.test(l));
    expect(line, `main.ts still calls sessions.json device-local: ${line}`).toBeUndefined();
  });
});

it("parses an on-disk session only once per read", async () => {
  const adapter = new MemoryAdapter();
  const raw = JSON.stringify(data("existing", 2));
  adapter.files.set("chat", raw);
  const parse = vi.spyOn(JSON, "parse");
  try {
    expect((await readSessionStore(adapter, "chat")).kind).toBe("valid");
    expect(parse.mock.calls.filter(([arg]) => arg === raw)).toHaveLength(1);
  } finally {
    parse.mockRestore();
  }
});
