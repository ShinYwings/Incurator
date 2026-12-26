import { afterEach, describe, expect, it, vi } from "vitest";
vi.mock("obsidian", () => ({}));
vi.mock("../context/pdfReferenceContext", () => ({ resolveSelectionContextAsync: vi.fn() }));
vi.mock("../context/quickQueryContext", () => ({
  buildQuickQueryMessages: vi.fn(() => []), buildQuickQueryRetrievalQuery: (_selection: string, query: string) => query,
}));
import { resolveSelectionContextAsync } from "../context/pdfReferenceContext";
import { buildQuickQueryMessages } from "../context/quickQueryContext";
import { QuickQueryPopover } from "./quickQueryPopover";
import { IncuratorClient } from "../agent/incuratorClient";
import { DEFAULT_SETTINGS } from "../types";

afterEach(() => vi.useRealTimers());

function deferred<T>() {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((done) => { resolve = done; });
  return { promise, resolve };
}

describe("popover evidence preparation", () => {
  it("recovers from a mismatched launcher and rechecks a replacement before reusing evidence", async () => {
    const settings = {...DEFAULT_SETTINGS};
    const backend = vi.fn(async (args: string[]) => args[1] === "version"
      ? {build: {backend_version: "0.87.0"}} : {ok: true, items: [{detail: settings.incuratorBackendCommand}]})
      .mockResolvedValueOnce({build: {backend_version: "0.86.0"}});
    const client = new IncuratorClient(settings, "0.87.0", backend);
    const popover: any = Object.create(QuickQueryPopover.prototype);
    Object.assign(popover, {capturedSelection: "passage", vaultWorkspacePath: () => "/vault",
      plugin: {settings, incuratorClient: client}});
    expect(await popover.vaultEvidenceFor("First?")).toContain("<incurator_lookup_status>");
    expect(await popover.vaultEvidenceFor("again")).toBeUndefined();
    expect(backend).toHaveBeenCalledOnce();
    expect((await popover.vaultEvidenceFor("Related notes?")).text).toContain("wiki");
    settings.incuratorBackendCommand = "other-launcher";
    expect((await popover.vaultEvidenceFor("More details?")).text).toContain("other-launcher");
    expect(backend.mock.calls.map(([args]) => args[1])).toEqual(["version", "version", "context", "version", "context"]);
  });

  it("reports a disabled backend before reading cached evidence, except when lookup is skipped", async () => {
    const popover: any = Object.create(QuickQueryPopover.prototype);
    const settings = {incuratorEnabled: false, sidechatKnowledgeEnabled: true, sidechatKnowledgeMode: "discovery"};
    const fetchContext = vi.fn();
    Object.assign(popover, {capturedSelection: "passage", plugin: {settings, incuratorClient: {available: true, fetchContext}},
      vaultEvidenceCache: {mode: "discovery", pending: Promise.resolve("earlier evidence")}});
    expect(await popover.vaultEvidenceFor("Related notes?")).toContain("<incurator_lookup_status>");
    expect(await popover.vaultEvidenceFor("rewrite this")).toBeUndefined();
    expect(await popover.vaultEvidenceFor("again")).toBeUndefined();
    settings.sidechatKnowledgeEnabled = false;
    expect(await popover.vaultEvidenceFor("Related notes?")).toBeUndefined();
    expect(fetchContext).not.toHaveBeenCalled();
  });

  it.each([true, false])("keeps a late deep result (ok=%s) out of the new Search cache", async ok => {
    const old = deferred<any>();
    const fetchContext = vi.fn().mockReturnValueOnce(old.promise)
      .mockResolvedValueOnce({ok: true, items: [{detail: "NEW_SEARCH"}]});
    const popover: any = Object.create(QuickQueryPopover.prototype);
    const settings = {sidechatKnowledgeMode: "research"};
    Object.assign(popover, {capturedSelection: "passage", vaultWorkspacePath: () => "/vault",
      plugin: {settings, incuratorClient: {available: true, fetchContext}}});
    const first = popover.vaultEvidenceFor("What is this?");
    settings.sidechatKnowledgeMode = "search";
    const second = popover.vaultEvidenceFor("Explain this");
    old.resolve({ok, items: [{detail: "OLD_RESEARCH"}]});
    if (ok) expect(await first).toMatchObject({text: expect.stringContaining("OLD_RESEARCH")});
    else expect(await first).toContain("<incurator_lookup_status>");
    expect(await second).toMatchObject({text: expect.stringContaining("NEW_SEARCH")});
    expect(await popover.vaultEvidenceFor("More details?")).toEqual(await second);
    expect(fetchContext.mock.calls.map(([, opts]) => opts.knowledgeMode)).toEqual(["research", "search"]);
  });

  it("keeps evidence ready after the deadline, without enriching a gated follow-up", async () => {
    vi.useFakeTimers();
    const references = deferred<any>();
    const evidence = deferred<any>();
    vi.mocked(resolveSelectionContextAsync).mockReturnValue(references.promise);
    const fetchContext = vi.fn(() => evidence.promise);
    const streamChat = vi.fn(async () => undefined);
    const popover: any = Object.create(QuickQueryPopover.prototype);
    Object.assign(popover, {
      capturedSelection: "passage", turns: [], popoverEl: null,
      startThinkingTimer: vi.fn(), stopThinkingTimer: vi.fn(), vaultWorkspacePath: () => "/vault",
      plugin: {
        refreshActiveContext: () => ({ pdfPage: { pageNum: 1 } }),
        createActivePdfReader: () => undefined,
        getActivePdfDocumentId: () => "doc1", getActivePdfDocumentIndex: () => undefined,
        getPinnedContextRefs: () => [], incuratorClient: { available: true, fetchContext },
        settings: { provider: "openai", streamingEnabled: true }, llmClient: { streamChat },
      },
    });
    const answerEl = { empty: vi.fn(), createSpan: vi.fn() };
    popover.plugin.settings.sidechatKnowledgeMode = "discovery";
    const pending = popover.runQuery("Explain this", answerEl, {}, {});
    popover.plugin.settings.sidechatKnowledgeMode = "search";
    await vi.advanceTimersByTimeAsync(5000);
    evidence.resolve({ ok: true, items: [{ detail: "READY_EVIDENCE" }] });
    await vi.advanceTimersByTimeAsync(5000);
    references.resolve({ block: "explicit reference" });
    await pending;
    expect(vi.mocked(buildQuickQueryMessages).mock.lastCall?.[0].knowledgeMode).toBe("discovery");
    expect(vi.mocked(buildQuickQueryMessages).mock.lastCall?.[0].vaultEvidenceBlock)
      .toMatchObject({text: expect.stringContaining("READY_EVIDENCE")});
    await popover.runQuery("again", answerEl, {}, {});
    expect(vi.mocked(buildQuickQueryMessages).mock.lastCall?.[0].vaultEvidenceBlock).toBeUndefined();
    expect(fetchContext).toHaveBeenCalledOnce();
  });
  it("starts evidence while references resolve, with one deadline from the start", async () => {
    vi.useFakeTimers();
    const references = deferred<any>();
    const evidence = deferred<any>();
    vi.mocked(resolveSelectionContextAsync).mockReturnValue(references.promise);
    const fetchContext = vi.fn(() => evidence.promise);
    const streamChat = vi.fn(async () => undefined);
    const popover: any = Object.create(QuickQueryPopover.prototype);
    Object.assign(popover, {
      capturedSelection: "passage", turns: [], popoverEl: null,
      startThinkingTimer: vi.fn(), stopThinkingTimer: vi.fn(), vaultWorkspacePath: () => "/vault",
      plugin: {
        refreshActiveContext: () => ({ pdfPage: { pageNum: 1 } }),
        createActivePdfReader: () => undefined,
        getActivePdfDocumentId: () => "doc1", getActivePdfDocumentIndex: () => undefined,
        getPinnedContextRefs: () => [],
        incuratorClient: { available: true, fetchContext },
        settings: { provider: "openai", streamingEnabled: true }, llmClient: { streamChat },
      },
    });
    const answerEl = { empty: vi.fn(), createSpan: vi.fn() };
    const pending = popover.runQuery("Explain this", answerEl, {}, {});
    expect(fetchContext).toHaveBeenCalledTimes(1);
    expect(streamChat).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(4000);
    references.resolve({ block: "explicit reference" });
    await pending;
    expect(streamChat).toHaveBeenCalledTimes(1);
    expect(vi.mocked(buildQuickQueryMessages).mock.lastCall?.[0].vaultEvidenceBlock)
      .toContain("<incurator_lookup_status>");
    // Reuse the same still-pending background lookup after the first turn.
    const followup = popover.vaultEvidenceFor("What else?");
    evidence.resolve({ ok: false, error: "PRIVATE" });
    const failed = await followup;
    expect(failed).toContain("<incurator_lookup_status>");
    expect(failed).not.toContain("PRIVATE");
    popover.plugin.settings.sidechatKnowledgeEnabled = false;
    expect(await popover.vaultEvidenceFor("What else?")).toBeUndefined();
    expect(fetchContext).toHaveBeenCalledTimes(1);
  });
});
