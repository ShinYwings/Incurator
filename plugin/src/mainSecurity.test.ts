import { readFileSync } from "fs";
import { fileURLToPath } from "url";
import { join } from "path";
import { describe, expect, it } from "vitest";

function mainSource(): string {
  const dir = fileURLToPath(new URL(".", import.meta.url));
  return readFileSync(join(dir, "..", "main.ts"), "utf8");
}

describe("G17-6: deepseekApiKey must never be persisted in data.json", () => {
  it("_persistableSettings strips deepseekApiKey before saveData", () => {
    const src = mainSource();
    expect(src).toContain("_persistableSettings()");
    expect(src).toContain("deepseekApiKey: _stripped");
    expect(src).toContain("deepseekApiKey: \"\"");
  });

  it("_persistableSettings strips machine-local backend and Zotero paths", () => {
    const src = mainSource();
    expect(src).toContain('incuratorBackendCommand: "wiki"');
    expect(src).toContain("incuratorBackendArgs: []");
    expect(src).toContain('incuratorRepoPath: ""');
    expect(src).toContain('zoteroBasePath: ""');
    expect(src).toContain("devicePathsMigrated");
  });

  it("settings data.json writes go through a single serialized writer (G17-11)", () => {
    const src = mainSource();

    expect(src).not.toContain("saveData(this.settings)");
    expect(src).toContain("private settingsPersistPromise");
    expect(src).toContain("private persistSettings(): Promise<void>");
    expect(src).toContain("this.settingsPersistPromise = this.settingsPersistPromise");
    expect(src.match(/saveData\(this\._persistableSettings\(\)\)/g) || []).toHaveLength(1);
  });

  it("loadSettings restores deepseekApiKey from env DEEPSEEK_API_KEY", () => {
    const src = mainSource();
    expect(src).toContain("DEEPSEEK_API_KEY");
    expect(src).toContain("settings.deepseekApiKey = envKey");
  });
});

describe("G17-5: Check DeepSeek API Key command must check credentials", () => {
  it("routes the command through a DeepSeek key check instead of login help", () => {
    const src = mainSource();

    expect(src).toContain('id: "login-deepseek"');
    expect(src).toContain("this.checkDeepSeekApiKey();");
    expect(src).toContain("private async checkDeepSeekApiKey()");
    expect(src).toContain("this.settings.deepseekApiKey?.trim()");
    expect(src).toContain('this.authResolver.resolveToken("deepseek")');
    expect(src).not.toContain('this.startProviderLogin("deepseek")');
  });
});

describe("G17-9: global external-link patch teardown must preserve later patches", () => {
  it("restores window.open and shell.openExternal only when this plugin still owns the patch", () => {
    const src = mainSource();

    expect(src).toContain("const patchedWindowOpen");
    expect(src).toContain("if (window.open === patchedWindowOpen)");
    expect(src).toContain("if (mod.shell.openExternal === patched)");
  });
});

describe("G17-6: Zotero refresh must use the note's stamped import profile", () => {
  it("selects the refresh profile from frontmatter instead of always profiles[0]", () => {
    const src = mainSource();

    expect(src).toContain("resolveZoteroRefreshProfile(profiles, cache.frontmatter)");
    expect(src).not.toContain("const p = profiles[0]; // use first profile as default");
  });
});

describe("G17-4: model default migration must be catalogue-based", () => {
  it("does not keep an unbounded stale model denylist", () => {
    const src = mainSource();

    expect(src).toContain("private migrateUnavailableModelDefaults()");
    expect(src).toContain("const knownModel = getModelOption(");
    expect(src).toContain("if (this.settings.model && knownModel) {");
    expect(src).toContain(
      "return normalizePluginModelEffort(this.settings, this.availableModels, false);"
    );
    expect(src).not.toContain("unavailableDefaults");
    expect(src).toContain("normalizePluginModelEffort(");
  });

  it("applies the same preset-only mapping on startup and refresh for every provider", () => {
    const src = mainSource();
    expect(src).toContain("resolveBundledModel(provider, model) || getDefaultModel(");
    expect(src).toContain("if (target === model) return false;");
    expect(src).toContain("if (this.migrateUnavailableModelDefaults()) await this.saveSettings()");
  });
});

describe("G17-7: Zotero reload must not rewrite a note from empty metadata", () => {
  it("guards the resolved item metadata before re-rendering the note", () => {
    const src = mainSource();

    expect(src).toContain("const metadata = await this.getZoteroItemMetadata(itemKey);");
    // An empty-object metadata result (citekey passed as item key, or item not
    // found) must abort before renderTemplate/modify.
    expect(src).toContain("Object.keys(metadata as Record<string, unknown>).length === 0");
    // …and an unresolved (empty) item key must short-circuit before the backend
    // round-trip entirely.
    expect(src).toContain("This note has no resolvable Zotero item key");
    expect(
      src.indexOf("if (!itemKey) {") < src.indexOf("await this.getZoteroItemMetadata(itemKey)")
    ).toBe(true);
  });
});

describe("G17-12: deprecated imageFolder is migrated out of stored profiles", () => {
  it("loadSettings runs the one-time asset-folder migration and persists changes", () => {
    const src = mainSource();

    expect(src).toContain("migrateZoteroProfileAssetFolders(this.settings.zoteroProfiles)");
  });
});

describe("G17-8: device registry writes use one async helper", () => {
  it("does not inline sync mkdir/write sequences in each devices.json writer", () => {
    const src = mainSource();

    expect(src).toContain('import { dirname, join } from "path";');
    expect(src).toContain("private async writeDeviceRegistry(");
    expect(src).toContain("await fs.mkdir(dirname(configPath), { recursive: true });");
    expect(src).not.toContain('const path = require("path");');
    expect(src).not.toContain("fsSync.existsSync(dir)");
  });
});

describe("Quick Query PDF reference fetch", () => {
  it("captures the originating PDF selection and crop before chat can change focus", () => {
    const src = mainSource();
    const command = src.slice(src.indexOf('id: "line-reference"'), src.indexOf('id: "snip-pdf-to-chat"'));
    expect(command).not.toContain("window.getSelection()");
    expect(command).toContain("getPdfSelection(leaf)");
    expect(command).not.toContain('type: "text"');
    const crop = src.slice(src.indexOf("pdfView.startSnippingMode("), src.indexOf('id: "open-ai-agent-chat"'));
    for (const block of [command, crop]) {
      const capture = block.slice(0, block.indexOf("this.ensureChatOpen()"));
      expect(capture).toContain('type: "pdf-page"');
      expect(capture).toContain("filePath:");
      expect(capture).toContain("zoteroAttachmentKey:");
    }
  });
  it("uses backend PDF context before falling back to PDF.js viewer fetch", () => {
    const src = mainSource();
    const methodStart = src.indexOf("async fetchActivePdfPage(");
    const methodEnd = src.indexOf("  /** Return the full document BM25 index", methodStart);
    const body = src.slice(methodStart, methodEnd);

    expect(methodStart).toBeGreaterThanOrEqual(0);
    expect(body).toContain("this.incuratorClient.getPdfContext({");
    expect(body).toContain("filePath: pdf.filePath");
    expect(body).toContain("fileHash: pdf.fileHash");
    expect(body).toContain("zoteroAttachmentKey: pdf.zoteroAttachmentKey");
    expect(body).toContain("radius: 0");
    expect(body).toContain("maxPages: 1");
    expect(body).toContain("try {");
    expect(body).toContain("} catch (err) {");
    expect(body).toContain("falling back to PDF.js viewer");
    expect(body.indexOf("this.incuratorClient.getPdfContext({")).toBeLessThan(
      body.indexOf("pinnedView.fetchPage(pageNum)")
    );
    expect(body.indexOf("} catch (err) {")).toBeLessThan(
      body.indexOf("pinnedView.fetchPage(pageNum)")
    );
  });

  it("pins the viewer and document identity before any await (v0.41.0)", () => {
    // The viewer fallback must not re-resolve the active view after the backend
    // round-trip: a tab switch during that await would read a page out of the
    // swapped document using bounds validated against the original one.
    const src = mainSource();
    const methodStart = src.indexOf("async fetchActivePdfPage(");
    const methodEnd = src.indexOf("  /** Return the full document BM25 index", methodStart);
    const body = src.slice(methodStart, methodEnd);

    // The single active-view lookup happens before the backend call.
    expect(body.indexOf("getActiveViewOfType(ExternalPdfView)")).toBeLessThan(
      body.indexOf("this.incuratorClient.getPdfContext({")
    );
    // Exactly one lookup — no post-await re-resolution.
    expect(body.split("getActiveViewOfType(ExternalPdfView)").length - 1).toBe(1);
    // Caller-supplied identity and post-await identity are both enforced.
    expect(body).toContain("expectedDocumentId !== undefined && pinnedDocumentId !== expectedDocumentId");
    expect(body).toContain("pinnedView.getDocumentId() !== pinnedDocumentId");
  });

  it("pins identity for the page-image read too (v0.55.0)", () => {
    // read_pdf_page_image crosses TWO awaits — the off-screen render and the
    // backend vision round-trip — so it needs the same pin as the text fetch
    // above, and needs it more: the vision call is the longer of the two. It
    // shipped without one; this is the regression guard for that.
    const src = mainSource();
    const start = src.indexOf("readPageImage: async (pageNum: number) => {");
    expect(start).toBeGreaterThan(-1);
    const body = src.slice(start, src.indexOf("searchAnchor:", start));

    // Exactly one active-view lookup, and it precedes the render.
    expect(body.split("getActiveViewOfType(ExternalPdfView)").length - 1).toBe(1);
    expect(body.indexOf("getActiveViewOfType(ExternalPdfView)")).toBeLessThan(
      body.indexOf("renderPageImageBase64(pageNum)")
    );
    // Caller-supplied identity is enforced before the first await.
    expect(body).toContain(
      "expectedDocumentId !== undefined && pinnedDocumentId !== expectedDocumentId"
    );
    // And identity is re-checked after the render, before the vision call.
    expect(body).toContain("pinnedView.getDocumentId() !== pinnedDocumentId");
    expect(body.indexOf("pinnedView.getDocumentId() !== pinnedDocumentId")).toBeLessThan(
      body.indexOf("this.transcribePdfCrop(")
    );
  });

  it("requires both PDF metadata and the live viewer to describe the captured document", () => {
    const src = mainSource();
    expect(src).toContain("context.pdfPage?.documentId === candidate.getDocumentId()");
    expect(src).toContain("pdf?.documentId !== expectedDocumentId");
    expect(src).toContain("pdf?.documentId === documentId");
    const result = src.slice(src.indexOf("const page = await pinnedView.fetchPage(pageNum);"));
    expect(result.split("return page")[0]).toContain("pinnedView.getDocumentId() !== pinnedDocumentId");
    expect(result.split("return page")[0]).toContain("page?.pageNum !== pageNum");
  });
});

describe("Session sync path hygiene", () => {
  it("uses the typed fail-closed atomic session store", () => {
    const src = mainSource();
    const methodStart = src.indexOf("async saveSessionData(): Promise<SessionReceipt>");
    const methodEnd = src.indexOf("  private async syncDeviceRegistryFromSyncthing", methodStart);
    const body = src.slice(methodStart, methodEnd);

    expect(src).toContain("readSessionStore");
    expect(src).toContain("writeMergedSessionStore");
    expect(src).toContain('canonical.kind === "corrupt" || canonical.kind === "unreadable"');
    expect(src).toContain("private sessionStoreWritable = false");
    expect(src).not.toContain("this.app.vault.adapter.write(");

    // The fail-closed guard and the write itself moved into writeSessionData
    // when saveSessionData became a coalescing wrapper (v0.70.0). The guard is
    // still on the only path that reaches disk.
    const writeStart = src.indexOf("private async writeSessionData(");
    const writeBody = src.slice(writeStart, src.indexOf("\n  }", writeStart));
    expect(writeStart).toBeGreaterThan(-1);
    expect(writeBody).toContain("if (!this.sessionStoreWritable)");

    // Writes must never overlap. This used to be asserted by grepping for a
    // promise-chain assignment; that pinned the implementation, not the
    // property. Serialization now lives in createCoalescedWriter, which has a
    // real concurrency test ("never overlaps writes") instead of a text match.
    expect(body).toContain("this.sessionWriter.save()");
    expect(src).toContain("createCoalescedWriter");
  });
});

describe("Zotero profile durable storage", () => {
  it("distinguishes invalid canonical state and uses commit-time processing", () => {
    const src = mainSource();
    const methodStart = src.indexOf("async loadZoteroProfiles(): Promise<void>");
    const methodEnd = src.indexOf("  async deleteZoteroProfile", methodStart);
    const body = src.slice(methodStart, methodEnd);

    expect(body).toContain("readJsonObjectState(");
    expect(body).toContain('canonical.kind === "corrupt" || canonical.kind === "unreadable"');
    expect(body).toContain("writeMergedZoteroProfilesStore(");
    expect(body).toContain("ZoteroProfileStoreBlockedError");
    expect(body).not.toContain("this.app.vault.adapter.write(");
    expect(src).toContain("private zoteroProfilesPersistPromise");
    expect(src).toContain("this.zoteroProfilesPersistPromise = this.zoteroProfilesPersistPromise");
  });
});

describe("Knowledge Sync watcher resilience", () => {
  it("handles asynchronous watcher errors instead of leaking an unhandled exception", () => {
    const src = mainSource();
    const methodStart = src.indexOf("private startSyncWatcher(): void");
    const methodEnd = src.indexOf("private async runAutoSyncPass()", methodStart);
    const body = src.slice(methodStart, methodEnd);

    expect(body).toContain('this.syncWatcher?.on?.("error", (err) => {');
    expect(body).toContain('logger.warn("sync watcher error:", err);');
  });
});

describe("Temporary file hygiene", () => {
  it("stores PDF crop transcription temp files under the repo cache", () => {
    const src = mainSource();
    // Anchor on the name only. Pinning the full parameter list made this test
    // fail the moment the signature grew a second parameter (v0.52.3), which
    // silently sliced from index -1 rather than reporting a missing method.
    const methodStart = src.indexOf("async transcribePdfCrop(");
    const methodEnd = src.indexOf("  private formatPdfExtractionFailure", methodStart);
    const body = src.slice(methodStart, methodEnd);

    expect(src).not.toContain('import { tmpdir } from "os";');
    expect(body).toContain("vaultMachineCacheDir(repoPath, this.vaultRoot)");
    expect(body).not.toContain('".curator"');
    expect(body).toContain("await fs.mkdtemp(join(baseDir, \"crop-\"))");
    expect(body).toContain("await fs.rm(tmpDir, { recursive: true, force: true });");
  });
});
