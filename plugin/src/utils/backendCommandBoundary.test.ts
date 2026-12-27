import { readFileSync } from "fs";
import { join } from "path";
import { fileURLToPath } from "url";
import { describe, expect, it } from "vitest";

describe("backend command boundary", () => {
  it("routes Zotero through the hidden plugin namespace", () => {
    const root = fileURLToPath(new URL("../../", import.meta.url));
    const source = readFileSync(join(root, "src/agent/incuratorClient.ts"), "utf8");

    expect(source).toContain("\"plugin\", \"zotero\", \"status\"");
    expect(source).toContain("\"plugin\", \"zotero\", \"init\"");
    expect(source).toContain("\"plugin\", \"zotero\", \"search\"");
    expect(source).toContain("\"plugin\", \"zotero\", \"metadata\"");
    expect(source).toContain("\"plugin\", \"zotero\", \"annotations\"");
    expect(source).toContain("\"plugin\", \"zotero\", \"resolve-pdf\"");
    expect(source).not.toContain("[\n      \"zotero\",");
  });

  it("constructs IncuratorClient with a backend JSON command runner", () => {
    const root = fileURLToPath(new URL("../../", import.meta.url));
    const source = readFileSync(join(root, "main.ts"), "utf8");
    const chatSidebar = readFileSync(join(root, "src/ui/chat/ChatSidebarView.ts"), "utf8");

    expect(source).toContain("this.runBackendJsonCommand.bind(this)");
    expect(chatSidebar).toContain("this.plugin.runBackendJsonCommand.bind(this.plugin)");
  });

  it("routes plugin secrets through stdin instead of a visible argv value", () => {
    const root = fileURLToPath(new URL("../../", import.meta.url));
    const client = readFileSync(join(root, "src/agent/incuratorClient.ts"), "utf8");
    const main = readFileSync(join(root, "main.ts"), "utf8");
    const setSecret = client.slice(
      client.indexOf("async setSecret"),
      client.indexOf("async getSecret"),
    );

    expect(setSecret).toContain('"--value", "-"');
    expect(setSecret).toContain("value");
    expect(main).toContain("async runBackendCommand(");
    expect(main).toContain("stdinData?: string");
    expect(main).toContain("cp.stdin?.end(stdinData)");
  });

  it("parses JSON stdout before treating a non-zero backend exit as opaque", () => {
    const root = fileURLToPath(new URL("../../", import.meta.url));
    const source = readFileSync(join(root, "main.ts"), "utf8");
    const runner = source.slice(
      source.indexOf("async runBackendJsonCommand"),
      source.indexOf("async searchZoteroItems")
    );

    expect(runner).toContain('const text = (result.output || "").trim()');
    expect(runner).toContain("return JSON.parse(text)");
    expect(runner).not.toContain("if (!result.ok)");
  });

  it("dashboard uses the shared backend command runner", () => {
    const root = fileURLToPath(new URL("../../", import.meta.url));
    const dashboard = readFileSync(join(root, "src/ui/incuratorDashboardModal.ts"), "utf8");

    expect(dashboard).toContain("this.plugin.runBackendCommand(cmdArgs)");
    expect(dashboard).not.toContain("require(\"child_process\").spawn");
  });

  it("routes source, PDF, query, and promote through hidden plugin commands first", () => {
    const root = fileURLToPath(new URL("../../", import.meta.url));
    const source = readFileSync(join(root, "src/agent/incuratorClient.ts"), "utf8");

    expect(source).toContain("\"plugin\", \"source\", \"status\"");
    expect(source).toContain("\"plugin\", \"version\"");
    expect(source).toContain("\"plugin\", \"source\", \"import\"");
    expect(source).toContain("\"plugin\", \"source\", \"register\"");
    expect(source).toContain("\"plugin\", \"source\", \"rebind\"");
    expect(source).toContain("\"plugin\", \"pdf\", \"context\"");
    expect(source).toContain("\"plugin\", \"pdf\", \"search\"");
    expect(source).toContain("\"plugin\", \"query\"");
    expect(source).toContain("\"plugin\", \"promote\"");
    expect(source).toContain("\"plugin\", \"zotero\", \"status\"");
    expect(source).toContain("\"plugin\", \"zotero\", \"init\"");
  });

  it("does not keep an Incurator MCP fallback inside the plugin-local client", () => {
    const root = fileURLToPath(new URL("../../", import.meta.url));
    const source = readFileSync(join(root, "src/agent/incuratorClient.ts"), "utf8");

    expect(source).not.toContain("MCPManager");
    expect(source).not.toContain("getIncuratorTools");
    expect(source).not.toContain("tryTool");
    expect(source).not.toContain("curator_get_version");
    expect(source).not.toContain("check_source_status");
    expect(source).not.toContain("search_curator");
  });

  it("installs plugin by copying pre-built files without running git pull or setup.sh", () => {
    const root = fileURLToPath(new URL("../../", import.meta.url));
    const source = readFileSync(join(root, "main.ts"), "utf8");

    // Copies pre-built plugin files from repo — does not re-run setup.sh or git pull
    expect(source).toContain('installPluginArtifacts(join(repoPath, "plugin"), destDir)');
    const installer = readFileSync(join(root, "nativeRuntime.cjs"), "utf8");
    expect(installer).toContain('const entries = ["styles.css", "manifest.json", "native-runtime.json", "main.js"]');
    expect(installer).toContain("verifyNativeRuntime(source)");
    expect(installer).toContain("replaceFile(path.join(source, entry), path.join(destination, entry))");
    expect(source).toContain("return true;");
    expect(source).toContain("return false;");
    expect(source).not.toContain("if (copied === 0)");
    expect(source).not.toContain("git pull");
    expect(source).not.toContain('execAsync("./setup.sh"');
  });
});
