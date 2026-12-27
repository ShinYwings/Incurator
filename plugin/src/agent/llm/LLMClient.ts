import type { ChatDiagnosticContext } from "../../types";
import { vaultMachineCacheDir } from "../../utils/machineCache";
import { sessionLockDirectory } from "../../utils/sessionEvidence";
import { logger } from "../../utils/logger";
import { watchAgyQuota } from "./agyQuotaWatch";
import { bindRecipient } from "./bindRecipient";
import { requestUrl, Notice } from "obsidian";
import { execFile, spawn } from "child_process";
import { randomUUID } from "crypto";
import {
  existsSync,
  lstatSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  realpathSync,
  renameSync,
  rmSync,
  statSync,
  unlinkSync,
  writeFileSync,
} from "fs";
import { homedir } from "os";
import { dirname, isAbsolute, join, relative, resolve as resolvePath, sep } from "path";
import { buildSandboxPlan } from "../sandboxWrapper";
import { CliAnswerStream } from "./cliAnswerStream";
import { promisify, TextDecoder } from "util";
import { expandPath } from "../../utils/deviceRegistry";
import { getBundledModelCatalogue, getLaunchEffort } from "../../utils/bundledModelCatalogue";
import { modelSupportsVision } from "../../types";
import type { MCPManager } from "../mcpClient";
import {
  buildLocalPdfTools,
  formatAnchorHits,
  isLocalPdfToolName,
  parseLocalPdfToolCall,
  LOCAL_PDF_FETCH_BUDGET,
  LOCAL_PDF_IMAGE_BUDGET,
  LOCAL_PDF_SEARCH_TOP_K,
  type LocalPdfToolContext,
  type LocalPdfToolRunner,
} from "./localPdfTools";
import { buildGuiCliSearchPaths, type CLICredential, type CLIAuthResolver } from "../../auth/cliAuth";
import type {
  LLMProvider,
  PluginSettings,
  LLMMessage,
  LLMContentPart,
  MCPTool,
  StreamChunk,
  ProviderUsage,
} from "../../types";
import type { ToolPolicy } from "../../context/promptRegistry";
import {
  isAntigravityPermissionDenial,
  isAntigravityTimeoutDiagnostic,
  formatMcpToolResultForDisplay,
  formatQuotaErrorMessage,
  isAntigravityStatusLine,
  isQuotaErrorMessage,
  isUnambiguousQuotaError,
  quotaEvidenceFor,
  userVisibleAnswer,
  mapOpenAIFinishReason,
  normalizeOpenAIContent,
  isEphemeralToolPolicy,
  sanitizeOpenAIMessages,
  shouldInjectLocalTools,
  shouldInjectMcpTools,
} from "./messageUtils";

// Antigravity PRUNES allow-rules it does not recognise, then drops an empty
// `permissions` object entirely. `$read_file$()` — the form shipped since the
// rule was introduced — is not a recognised rule, so it was silently deleted on
// the CLI's very next run and the grant survived exactly zero model calls.
//
// v0.53.1 corrected the SHAPE and verified the rule survived a run. Surviving
// is not granting, and that distinction is what let the bug live another three
// releases: `read_file()` persists in settings.json and authorizes nothing, so
// every image read still came back
//   "jetski: no output produced — a tool required the read_file permission
//    that headless mode cannot prompt for, so it was auto-denied".
//
// Measured against agy 1.1.13, each rule written to settings.json and then
// asked to read a real PNG:
//
//   read_file(*)                    -> the model read the file
//   read_file(/tmp/agyprobe.png)    -> auto-denied  (an EXACT path is refused)
//   read_file(/tmp/*)               -> auto-denied
//   read_file()                     -> auto-denied  (what v0.53.1 shipped)
//
// Only the wildcard is honoured — a path-scoped read rule is not a narrower
// grant, it is no grant. `command(wiki)` was measured the same way and DOES
// work scoped, so the v0.23.0 posture keeps its narrow command permission; only
// the read rule is forced wide by the CLI's own parser.
const AGY_READ_PERMISSION = "read_file(*)";
// Spawning the configured MCP server ("wiki mcp") needs the command permission.
// This became reachable in v0.53.0, when the Obsidian plugin first got an
// incurator MCP entry — before that the model had no curator tool to call, so
// the denial never fired on this path. SCOPED to `wiki` on purpose: a bare
// `command()` would be the blanket bypass the v0.23.0 posture forbids. Measured:
// `command(wiki)` survives an agy run; `$command$()` and `run_shell_command()`
// are pruned like the read rule was.
const AGY_COMMAND_PERMISSION = "command(wiki)";
// Calling ANY MCP tool needs its own permission, and — like `read_file` and
// unlike `command` — only the wildcard is honoured. Measured against agy 1.1.22
// with the server correctly registered, asking it to call `fetch_url`:
//
//   mcp(incurator_fetch)  -> auto-denied
//   mcp(fetch_url)        -> auto-denied
//   mcp(*)                -> the call ran and returned a live httpbin UUID
//
// So a target-scoped rule here is not a narrower grant, it is no grant — the
// identical finding v0.56.1 recorded for `read_file`. Without this line every
// MCP tool is denied in headless mode, which is why three consecutive
// "permission fixes" (v0.53.1, v0.56.1, and the fetch server itself) all
// shipped granting nothing.
//
// State the cost plainly rather than talk it down. `mcp(*)` is a wildcard over
// the MCP permission CLASS, exactly as `read_file(*)` is over reads -- it is not
// scoped to Incurator. It authorises headless calls into EVERY server in agy's
// registry, and `syncAgyMcpConfig` deliberately merges into that registry so
// servers the user added with `agy mcp add` survive; those become callable too.
//
// It is still meaningfully narrower than the CLI's blanket permission-skip flag,
// which this codebase refuses and a test asserts never appears in this source at
// all -- hence not naming it here: that flag approves every tool CLASS including
// the shell, while this one approves no class but MCP. There is no third option;
// the scoped forms were measured and grant nothing.
const AGY_MCP_PERMISSION = "mcp(*)";
const AGY_REQUIRED_PERMISSIONS = [
  AGY_READ_PERMISSION,
  AGY_COMMAND_PERMISSION,
  AGY_MCP_PERMISSION,
];
/**
 * Rules earlier releases of THIS function wrote, since measured to grant
 * nothing. Removed on upgrade so a dead rule cannot masquerade as configured
 * read access. Never includes a rule we did not write ourselves.
 */
const AGY_RETIRED_PERMISSIONS = ["read_file()", "$read_file$()"];
const INCURATOR_AGY_POLICY_HEADER =
  "# Auto-generated by Incurator plugin — do not edit manually.";

// ─── Embedded MCP Fetch Server ──────────────────────────────────
// A minimal, zero-dependency Node.js MCP stdio server that exposes a
// `fetch_url` tool (GET-only). Written to ~/.gemini/incurator/ at plugin
// startup and auto-injected into the agy settings.json so the headless CLI
// can fetch URLs without requiring a shell `curl` permission grant.
const INCURATOR_FETCH_MCP_KEY = "incurator_fetch";
export const FETCH_MCP_SERVER_SCRIPT = `#!/usr/bin/env node
"use strict";
const readline = require("readline");
const https = require("https");
const http = require("http");
const dns = require("dns");

const SERVER_INFO = {
  name: "incurator-fetch",
  version: "0.1.0",
};

const TOOLS = [
  {
    name: "fetch_url",
    description:
      "Fetch a URL via HTTP GET. Textual responses (HTML/JSON/plain text) are " +
      "returned inline, truncated at 100KB. A BINARY response (PDF, image) is " +
      "NOT returned inline -- returning it as text would corrupt it -- it is " +
      "saved to disk and the reply gives you the path; for a PDF, read it with " +
      "curator_get_pdf_toc or curator_get_pdf_context. Only GET is supported. " +
      "Public web addresses only: loopback, private, and link-local addresses " +
      "are refused.",
    inputSchema: {
      type: "object",
      properties: {
        url: {
          type: "string",
          description: "The URL to fetch (http or https).",
        },
      },
      required: ["url"],
    },
  },
];

function isBlockedAddress(h) {
  if (/^127\\./.test(h)) return true;
  if (/^10\\./.test(h)) return true;
  if (/^192\\.168\\./.test(h)) return true;
  if (/^172\\.(1[6-9]|2[0-9]|3[01])\\./.test(h)) return true;
  if (/^169\\.254\\./.test(h)) return true;          // link-local, incl. cloud metadata
  if (h === "0.0.0.0" || h === "::" || h === "::1") return true;
  if (/^(fc|fd|fe80)/.test(h)) return true;        // IPv6 ULA / link-local
  return false;
}

function isBlockedHost(hostname) {
  // SSRF guard. This tool is handed to a model that reads URLs out of ingested
  // documents, so "the model was talked into fetching it" is the realistic
  // input. Measured before this guard existed: it fetched http://127.0.0.1:8731
  // without complaint, and a dev machine here runs Ollama on 11434 and
  // Syncthing's unauthenticated REST API on 8384.
  var h = (hostname || "").toLowerCase().replace(/^\\[|\\]$/g, "");
  if (h === "localhost" || h.endsWith(".localhost")) return true;
  // IPv4-mapped IPv6 defeats every decimal-dotted pattern below, because Node's
  // URL parser normalises the readable form to hex: \`[::ffff:127.0.0.1]\` comes
  // back as \`[::ffff:7f00:1]\`, which matches none of them. Unmap first.
  var mapped = /^::ffff:([0-9a-f]{1,4}):([0-9a-f]{1,4})$/.exec(h);
  if (mapped) {
    var a = parseInt(mapped[1], 16);
    var b = parseInt(mapped[2], 16);
    h = [(a >> 8) & 255, a & 255, (b >> 8) & 255, b & 255].join(".");
  } else if (h.indexOf("::ffff:") === 0) {
    h = h.slice(7);                                // already dotted-quad form
  }
  return isBlockedAddress(h);
}

function checkUrl(url) {
  if (!url.startsWith("http://") && !url.startsWith("https://")) {
    throw new Error("Only http:// and https:// URLs are supported");
  }
  var parsed;
  try {
    parsed = new URL(url);
  } catch (e) {
    throw new Error("Malformed URL");
  }
  if (isBlockedHost(parsed.hostname)) {
    throw new Error(
      "Refusing to fetch a loopback, private, or link-local address (" +
      parsed.hostname + "). This tool reaches the public web only."
    );
  }
  return parsed;
}

// Content types we can honestly return as text. Anything else is binary:
// coercing it into a JS string with += destroys it irreversibly. Measured on a
// 314-byte PDF before this split: 132 replacement characters out, unrecoverable.
function isTextual(contentType) {
  var t = (contentType || "").toLowerCase();
  if (!t) return true;
  if (t.indexOf("text/") === 0) return true;
  return /(json|xml|javascript|x-www-form-urlencoded|yaml)/.test(t);
}

var MAX_BYTES = 100000;

function collect(res, resolve, reject) {
  var textual = isTextual(res.headers["content-type"]);
  var chunks = [];
  var total = 0;
  var truncated = false;
  var settled = false;
  res.on("data", function (c) {
    total += c.length;
    if (total <= MAX_BYTES) {
      chunks.push(c);
    } else if (!truncated) {
      truncated = true;
      res.destroy();
    }
  });
  function done() {
    if (settled) return;
    settled = true;
    var buf = Buffer.concat(chunks);
    if (textual) {
      resolve({
        status: res.statusCode,
        body: buf.toString("utf8") + (truncated ? "\\n\\n[truncated at 100KB]" : "")
      });
      return;
    }
    // Binary. Do NOT stringify it. Save it and hand back the path, so the model
    // can use the tools that actually read this kind of file --
    // curator_get_pdf_toc / curator_get_pdf_context for a PDF -- instead of
    // being handed mojibake and guessing.
    try {
      var path = require("path");
      var fs = require("fs");
      var dir = path.join(require("os").homedir(), ".gemini", "incurator", "fetched");
      fs.mkdirSync(dir, { recursive: true });
      var ct = (res.headers["content-type"] || "").toLowerCase();
      var ext = ct.indexOf("pdf") >= 0 ? ".pdf"
        : ct.indexOf("png") >= 0 ? ".png"
        : (ct.indexOf("jpeg") >= 0 || ct.indexOf("jpg") >= 0) ? ".jpg"
        : "";
      var dest = path.join(dir, "fetch-" + Date.now() + "-" + Math.random().toString(36).slice(2, 8) + ext);
      fs.writeFileSync(dest, buf);
      resolve({
        status: res.statusCode,
        body:
          "This URL returned binary content (" + (ct || "unknown type") + "), not text, so it " +
          "was saved to disk instead of being returned inline -- returning it as text would " +
          "corrupt it.\\n\\nSaved to: " + dest + "\\nBytes: " + buf.length +
          (truncated ? " (TRUNCATED at 100KB -- incomplete file)" : "") +
          "\\n\\nFor a PDF, read it with the curator tools rather than re-fetching: " +
          "curator_get_pdf_toc for its table of contents, curator_get_pdf_context " +
          "for the text of specific pages."
      });
    } catch (e) {
      reject(new Error("Binary response could not be saved: " + e.message));
    }
  }
  res.on("end", done);
  res.on("close", function () { if (truncated) done(); });
  res.on("error", reject);
}

function fetchUrl(url) {
  return new Promise(function (resolve, reject) {
    var parsed;
    try {
      parsed = checkUrl(url);
    } catch (e) {
      return reject(e);
    }
    var mod = parsed.protocol === "https:" ? https : http;
    // Pin the resolved address. \`checkUrl\` only saw the hostname TEXT; the
    // connect does its own DNS. An attacker who controls a domain's A record --
    // no more capability than "can serve a web page", which the threat model
    // already grants -- points it at 127.0.0.1 or 169.254.169.254 and the
    // text-level check waves it through. Validating inside \`lookup\` closes it
    // for the initial request and, since the redirect reuses this function, for
    // the redirect hop too.
    var guardedLookup = function (hostname, options, callback) {
      return dns.lookup(hostname, options, function (err, address, family) {
        if (err) return callback(err);
        // Node calls back with an ARRAY when \`options.all\` is set, which
        // happy-eyeballs (autoSelectFamily, on by default since Node 20) does.
        // Reading it as a single address stringifies to "[object Object]",
        // matches no rule, and the guard silently passes everything -- measured:
        // a hostname resolving to 127.0.0.1 connected straight through.
        var list = Array.isArray(address)
          ? address.map(function (a) { return a.address; })
          : [address];
        for (var i = 0; i < list.length; i++) {
          if (isBlockedAddress(String(list[i]).toLowerCase())) {
            return callback(new Error(
              "Refusing to connect: " + hostname + " resolves to a loopback, " +
              "private, or link-local address (" + list[i] + ")."
            ));
          }
        }
        callback(null, address, family);
      });
    };
    var req = mod.get(url, { headers: { "User-Agent": "Incurator/1.0" }, lookup: guardedLookup }, function (res) {
      // Follow one redirect
      if ((res.statusCode === 301 || res.statusCode === 302) && res.headers.location) {
        var target;
        try {
          // Re-check the destination. A public URL redirecting to
          // 169.254.169.254 is the standard way around a scheme-only check.
          target = checkUrl(new URL(res.headers.location, url).toString());
        } catch (e) {
          return reject(e);
        }
        var rMod = target.protocol === "https:" ? https : http;
        rMod.get(target.toString(), { headers: { "User-Agent": "Incurator/1.0" }, lookup: guardedLookup }, function (r2) {
          collect(r2, resolve, reject);
        }).on("error", reject);
        return;
      }
      collect(res, resolve, reject);
    });
    req.on("error", reject);
    req.setTimeout(30000, function () { req.destroy(new Error("timeout")); });
  });
}

function respond(id, result) {
  const msg = JSON.stringify({ jsonrpc: "2.0", id, result });
  process.stdout.write(msg + "\\n");
}

function respondError(id, code, message) {
  const msg = JSON.stringify({ jsonrpc: "2.0", id, error: { code, message } });
  process.stdout.write(msg + "\\n");
}

const rl = readline.createInterface({ input: process.stdin, terminal: false });
rl.on("line", async (line) => {
  let parsed;
  try {
    parsed = JSON.parse(line);
  } catch {
    return;
  }
  const { id, method, params } = parsed;

  if (method === "initialize") {
    respond(id, {
      protocolVersion: "2024-11-05",
      capabilities: { tools: {} },
      serverInfo: SERVER_INFO,
    });
    return;
  }
  if (method === "notifications/initialized") return;
  if (method === "notifications/cancelled") {
    process.exit(0);
  }

  if (method === "tools/list") {
    respond(id, { tools: TOOLS });
    return;
  }

  if (method === "tools/call") {
    const toolName = params?.name;
    const args = params?.arguments || {};
    if (toolName !== "fetch_url") {
      respondError(id, -32601, "Unknown tool: " + toolName);
      return;
    }
    if (!args.url || typeof args.url !== "string") {
      respond(id, {
        content: [{ type: "text", text: "Error: 'url' argument is required and must be a string." }],
        isError: true,
      });
      return;
    }
    try {
      const result = await fetchUrl(args.url);
      const truncated = result.body.length > 100000
        ? result.body.slice(0, 100000) + "\\n[truncated at 100KB]"
        : result.body;
      respond(id, {
        content: [{ type: "text", text: "HTTP " + result.status + "\\n\\n" + truncated }],
      });
    } catch (err) {
      respond(id, {
        content: [{ type: "text", text: "Fetch error: " + (err.message || String(err)) }],
        isError: true,
      });
    }
    return;
  }

  // JSON-RPC: a message with no id is a NOTIFICATION and the server MUST NOT
  // reply to it. Answering one puts an unsolicited, id-less error on the wire;
  // this repo's own client drops it, but a stricter one need not.
  if (id === undefined || id === null) return;
  respondError(id, -32601, "Method not found: " + method);
});
`;

/**
 * Prepare Antigravity CLI for non-interactive PDF/image reads without granting
 * blanket tool approval. Antigravity 1.1.3+ soft-denies unapproved tools in
 * headless mode and 1.1.5+ reads persisted permissions from this CLI-specific
 * settings file.
 */
export function syncAgyHeadlessReadPermission(geminiDir: string): void {
  const cliDir = join(geminiDir, "antigravity-cli");
  const settingsPath = join(cliDir, "settings.json");
  mkdirSync(cliDir, { recursive: true });

  let existing: Record<string, unknown> = {};
  if (existsSync(settingsPath)) {
    let parsed: unknown;
    try {
      parsed = JSON.parse(readFileSync(settingsPath, "utf-8"));
    } catch (error) {
      throw new Error(
        `Antigravity CLI settings are malformed; refusing to overwrite ${settingsPath}: ${error instanceof Error ? error.message : String(error)}`,
      );
    }
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      throw new Error(
        `Antigravity CLI settings must be a JSON object; refusing to overwrite ${settingsPath}.`,
      );
    }
    existing = parsed as Record<string, unknown>;
  }

  const rawPermissions = existing.permissions;
  if (
    rawPermissions !== undefined &&
    (!rawPermissions || typeof rawPermissions !== "object" || Array.isArray(rawPermissions))
  ) {
    throw new Error(
      `Antigravity CLI settings permissions must be an object; refusing to overwrite ${settingsPath}.`,
    );
  }
  const permissions = (rawPermissions ?? {}) as Record<string, unknown>;
  const rawAllow = permissions.allow;
  if (
    rawAllow !== undefined &&
    (!Array.isArray(rawAllow) || rawAllow.some((entry) => typeof entry !== "string"))
  ) {
    throw new Error(
      `Antigravity CLI settings permissions.allow must be a string array; refusing to overwrite ${settingsPath}.`,
    );
  }
  const allow = (rawAllow as string[] | undefined) ?? [];
  const merged = {
    ...existing,
    permissions: {
      ...permissions,
      allow: [
        // Drop rules THIS function shipped in an earlier release and has since
        // measured to be inert. `read_file()` persists in settings.json and
        // authorizes nothing, so leaving it behind on upgrade would keep a dead
        // grant sitting next to the live one, looking for all the world like
        // read access is configured. Only our own retired output is removed;
        // every rule the user or another tool added is preserved untouched.
        ...allow.filter((rule) => !AGY_RETIRED_PERMISSIONS.includes(rule)),
        ...AGY_REQUIRED_PERMISSIONS.filter((rule) => !allow.includes(rule)),
      ],
    },
  };

  const tempPath = join(
    cliDir,
    `settings.json.incurator-${process.pid}-${Math.random().toString(36).slice(2)}.tmp`,
  );
  try {
    writeFileSync(tempPath, `${JSON.stringify(merged, null, 2)}\n`);
    renameSync(tempPath, settingsPath);
  } finally {
    rmSync(tempPath, { force: true });
  }

  const obsoletePolicyPath = join(geminiDir, "policies", "incurator-read.toml");
  try {
    if (
      existsSync(obsoletePolicyPath) &&
      readFileSync(obsoletePolicyPath, "utf-8").startsWith(INCURATOR_AGY_POLICY_HEADER)
    ) {
      unlinkSync(obsoletePolicyPath);
    }
  } catch (error) {
    logger.warn(
      `Could not clean obsolete Incurator Antigravity policy ${obsoletePolicyPath}: ${error instanceof Error ? error.message : String(error)}`,
    );
  }
}
export {
  extractAntigravityAnswerFromStderr,
  formatMcpToolResultForDisplay,
  formatQuotaErrorMessage,
  isAntigravityStatusLine,
  isQuotaErrorMessage,
  quotaEvidenceFor,
  userVisibleAnswer,
  mapOpenAIFinishReason,
  normalizeOpenAIContent,
  sanitizeOpenAIMessages,
  shouldInjectMcpTools,
} from "./messageUtils";

// ─── Provider-specific request builders ─────────────────────────

interface ProviderAdapter {
  buildUrl(model: string): string;
  buildHeaders(credential: CLICredential): Record<string, string>;
  buildBody(
    messages: LLMMessage[],
    stream: boolean,
    tools?: any[]
  ): Record<string, unknown>;
  parseStreamChunk(raw: string): StreamChunk | null;
  parseFullResponse(json: unknown): string;
}

// ─── Base Adapter (shared SSE envelope + default headers) ────────

/**
 * Common behaviour shared by all provider adapters:
 *  - default Bearer + Content-Type headers (Claude adds anthropic-version)
 *  - SSE envelope parsing (`data: ` prefix, `[DONE]`, JSON.parse + try/catch)
 *
 * Subclasses implement the genuinely provider-specific bits: buildUrl,
 * buildBody, parseFullResponse, and extractDelta (pulling text/done out of a
 * parsed SSE data object).
 */
abstract class BaseProviderAdapter implements ProviderAdapter {
  abstract buildUrl(model: string): string;
  abstract buildBody(
    messages: LLMMessage[],
    stream: boolean,
    tools?: any[]
  ): Record<string, unknown>;
  abstract parseFullResponse(json: unknown): string;

  buildHeaders(credential: CLICredential): Record<string, string> {
    return {
      Authorization: `Bearer ${credential.token}`,
      "Content-Type": "application/json",
    };
  }

  parseStreamChunk(raw: string): StreamChunk | null {
    const line = raw.trim();
    if (!line.startsWith("data: ")) return null;
    const json = line.slice(6);
    if (json === "[DONE]") return { text: "", done: true };
    let parsed: any;
    try {
      parsed = JSON.parse(json);
    } catch {
      return null;
    }
    return this.extractDelta(parsed);
  }

  /** Extract {text, done} from one parsed SSE data object (provider-specific). */
  protected abstract extractDelta(parsed: any): StreamChunk | null;
}

// ─── Antigravity Adapter ────────────────────────────────────────

class AntigravityAdapter extends BaseProviderAdapter {
  buildUrl(model: string): string {
    return `https://generativelanguage.googleapis.com/v1beta/models/${model}:streamGenerateContent?alt=sse`;
  }

  buildBody(messages: LLMMessage[]): Record<string, unknown> {
    const contents = messages
      .filter((m) => m.role !== "system")
      .map((m) => ({
        role: m.role === "assistant" ? "model" : "user",
        parts: this.toParts(m.content),
      }));

    const systemMsg = messages.find((m) => m.role === "system");
    const body: Record<string, unknown> = { contents };
    if (systemMsg) {
      body.systemInstruction = {
        parts: [
          {
            text:
              typeof systemMsg.content === "string"
                ? systemMsg.content
                : systemMsg.content
                    .filter((p) => p.type === "text")
                    .map((p) => (p as { type: "text"; text: string }).text)
                    .join("\n"),
          },
        ],
      };
    }
    return body;
  }

  private toParts(
    content: string | LLMContentPart[]
  ): Array<Record<string, unknown>> {
    if (typeof content === "string") {
      return [{ text: content }];
    }
    return content.map((part) => {
      if (part.type === "text") return { text: part.text };
      return {
        inlineData: { mimeType: part.mimeType, data: part.data },
      };
    });
  }

  protected extractDelta(parsed: any): StreamChunk | null {
    const text = parsed?.candidates?.[0]?.content?.parts?.[0]?.text || "";
    const reason = parsed?.candidates?.[0]?.finishReason as string | undefined;
    // Gemini ends a complete answer with "STOP"; an output-cap cut-off is
    // "MAX_TOKENS" (a recoverable truncation → auto-continue). SAFETY/RECITATION
    // are content-filter blocks that terminate the stream but must NOT be
    // continued. Any non-empty finishReason terminates the stream.
    if (reason === "MAX_TOKENS") {
      return { text, done: true, finishReason: "length", truncated: true };
    }
    if (reason === "SAFETY" || reason === "RECITATION") {
      return { text, done: true, finishReason: "content_filter" };
    }
    return reason ? { text, done: true, finishReason: "stop" } : { text, done: false };
  }

  parseFullResponse(json: unknown): string {
    const data = json as {
      candidates?: Array<{
        content?: { parts?: Array<{ text?: string }> };
      }>;
    };
    return data?.candidates?.[0]?.content?.parts?.[0]?.text || "";
  }
}

// ─── Claude Adapter ─────────────────────────────────────────────

class ClaudeAdapter extends BaseProviderAdapter {
  buildUrl(): string {
    return "https://api.anthropic.com/v1/messages";
  }

  buildHeaders(credential: CLICredential): Record<string, string> {
    return {
      Authorization: `Bearer ${credential.token}`,
      "anthropic-version": "2023-06-01",
      "Content-Type": "application/json",
    };
  }

  buildBody(
    messages: LLMMessage[],
    stream: boolean,
    tools?: any[]
  ): Record<string, unknown> {
    const systemMsg = messages.find((m) => m.role === "system");
    const chatMessages = messages
      .filter((m) => m.role !== "system")
      .map((m) => ({
        role: m.role,
        content: this.toContent(m.content),
      }));

    return {
      model: "", // Will be overridden
      max_tokens: 8192,
      stream,
      ...(systemMsg
        ? {
            system:
              typeof systemMsg.content === "string"
                ? systemMsg.content
                : systemMsg.content
                    .filter((p) => p.type === "text")
                    .map(
                      (p) => (p as { type: "text"; text: string }).text
                    )
                    .join("\n"),
          }
        : {}),
      messages: chatMessages,
    };
  }

  private toContent(
    content: string | LLMContentPart[]
  ): string | Array<Record<string, unknown>> {
    if (typeof content === "string") return content;
    return content.map((part) => {
      if (part.type === "text") return { type: "text", text: part.text };
      return {
        type: "image",
        source: {
          type: "base64",
          media_type: part.mimeType,
          data: part.data,
        },
      };
    });
  }

  protected extractDelta(parsed: any): StreamChunk | null {
    if (parsed.type === "content_block_delta") {
      return { text: parsed.delta?.text || "", done: false };
    }
    // Claude reports the terminal reason on `message_delta` (stop_reason:
    // "end_turn" | "max_tokens" | "tool_use" | ...) just before `message_stop`.
    // Surface a truncation flag here so the chat layer can auto-continue.
    if (parsed.type === "message_delta" && parsed.delta?.stop_reason === "max_tokens") {
      return { text: "", done: false, finishReason: "length", truncated: true };
    }
    if (parsed.type === "message_stop") {
      return { text: "", done: true };
    }
    return null;
  }

  parseFullResponse(json: unknown): string {
    const data = json as {
      content?: Array<{ type: string; text?: string }>;
    };
    return (
      data?.content
        ?.filter((b) => b.type === "text")
        .map((b) => b.text || "")
        .join("") || ""
    );
  }
}

// ─── OpenAI Adapter ─────────────────────────────────────────────

class OpenAIAdapter extends BaseProviderAdapter {
  buildUrl(): string {
    return "https://api.openai.com/v1/chat/completions";
  }

  buildBody(
    messages: LLMMessage[],
    stream: boolean,
    tools?: any[]
  ): Record<string, unknown> {
    const body: Record<string, unknown> = {
      model: "", // Will be overridden
      stream,
      messages: sanitizeOpenAIMessages(messages).map((m) => {
        const mapped: any = {
          role: m.role,
          content: normalizeOpenAIContent(m, (c) => this.toContent(c)),
        };
        if (m.name) mapped.name = m.name;
        if (m.role === "assistant" && m.tool_calls && m.reasoning_content !== undefined) {
          mapped.reasoning_content = m.reasoning_content;
        }
        if (m.tool_calls) mapped.tool_calls = m.tool_calls;
        if (m.tool_call_id) mapped.tool_call_id = m.tool_call_id;
        return mapped;
      }),
    };
    if (tools && tools.length > 0) {
      body.tools = tools;
    }
    return body;
  }

  private toContent(
    content: string | LLMContentPart[]
  ): string | Array<Record<string, unknown>> {
    if (typeof content === "string") return content;
    return content.map((part) => {
      if (part.type === "text") return { type: "text", text: part.text };
      return {
        type: "image_url",
        image_url: {
          url: `data:${part.mimeType};base64,${part.data}`,
        },
      };
    });
  }

  protected extractDelta(parsed: any): StreamChunk | null {
    const delta = parsed.choices?.[0]?.delta;
    return {
      text: delta?.content || "",
      reasoning_content: delta?.reasoning_content,
      tool_calls: delta?.tool_calls,
      ...mapOpenAIFinishReason(parsed.choices?.[0]?.finish_reason),
    };
  }

  parseFullResponse(json: unknown): string {
    const data = json as {
      choices?: Array<{ message?: { content?: string } }>;
    };
    return data?.choices?.[0]?.message?.content || "";
  }
}

class DeepSeekAdapter extends OpenAIAdapter {
  buildUrl(): string {
    return "https://api.deepseek.com/chat/completions";
  }
}

// ─── Ollama Adapter (OpenAI-compatible /v1/chat/completions) ────

class OllamaAdapter extends BaseProviderAdapter {
  constructor(private host: string) {
    super();
  }

  buildUrl(): string {
    return `${this.host.replace(/\/$/, "")}/v1/chat/completions`;
  }

  buildHeaders(): Record<string, string> {
    return { "Content-Type": "application/json" };
  }

  buildBody(messages: LLMMessage[], stream: boolean, tools?: any[]): Record<string, unknown> {
    const body: Record<string, unknown> = {
      model: "", // overridden by caller
      stream,
      messages: sanitizeOpenAIMessages(messages).map((m) => {
        const mapped: any = {
          role: m.role,
          content: normalizeOpenAIContent(m, (c) => this.toContent(c)),
        };
        if (m.name) mapped.name = m.name;
        if (m.tool_calls) mapped.tool_calls = m.tool_calls;
        if (m.tool_call_id) mapped.tool_call_id = m.tool_call_id;
        return mapped;
      }),
    };
    if (tools && tools.length > 0) {
      body.tools = tools;
    }
    return body;
  }

  private toContent(content: string | LLMContentPart[]): string | Array<Record<string, unknown>> {
    if (typeof content === "string") return content;
    return content.map((part) => {
      if (part.type === "text") return { type: "text", text: part.text };
      return { type: "image_url", image_url: { url: `data:${part.mimeType};base64,${part.data}` } };
    });
  }

  protected extractDelta(parsed: any): StreamChunk | null {
    const delta = parsed.choices?.[0]?.delta;
    return {
      text: delta?.content || "",
      reasoning_content: delta?.reasoning_content,
      tool_calls: delta?.tool_calls,
      ...mapOpenAIFinishReason(parsed.choices?.[0]?.finish_reason),
    };
  }

  parseFullResponse(json: unknown): string {
    const data = json as { choices?: Array<{ message?: { content?: string } }> };
    return data?.choices?.[0]?.message?.content || "";
  }
}

// ─── Main LLM Client ────────────────────────────────────────────

export const ADAPTERS: Record<LLMProvider, ProviderAdapter> = {
  antigravity: new AntigravityAdapter(),
  claude: new ClaudeAdapter(),
  openai: new OpenAIAdapter(),
  ollama: new OllamaAdapter("http://localhost:11434"), // host updated at runtime
  deepseek: new DeepSeekAdapter(),
};

const execFileAsync = promisify(execFile);
const CLI_TIMEOUT_MS = 5 * 60 * 1000;

function isAbortError(error: unknown): boolean {
  return typeof error === "object" && error !== null &&
    "name" in error && error.name === "AbortError";
}

interface ExposedMcpTool {
  type: "function";
  function: {
    name: string;
    description?: string;
    parameters: MCPTool["inputSchema"];
  };
}

interface McpToolRoute {
  serverName: string;
  toolName: string;
}

/** Build a bijective model-facing tool list without reverse-parsing sanitized names. */
export function buildMcpToolExposure(
  rawTools: Array<MCPTool & { serverName: string }>,
): { tools: ExposedMcpTool[]; routes: Map<string, McpToolRoute> } {
  const routes = new Map<string, McpToolRoute>();
  const tools = rawTools.map((tool) => {
    const sanitized = `${tool.serverName}__${tool.name}`
      .replace(/[^a-zA-Z0-9_-]/g, "_") || "mcp_tool";
    let exposedName = sanitized;
    let suffix = 2;
    while (routes.has(exposedName)) {
      exposedName = `${sanitized}__${suffix}`;
      suffix += 1;
    }
    routes.set(exposedName, { serverName: tool.serverName, toolName: tool.name });
    return {
      type: "function" as const,
      function: {
        name: exposedName,
        description: tool.description,
        parameters: tool.inputSchema,
      },
    };
  });
  return { tools, routes };
}

const CHAT_CONTEXT = "INCURATOR_CHAT_DIAGNOSTIC_CONTEXT";

export class LLMClient {
  private getAugmentedEnv(extraEnv?: Record<string, string | undefined>): NodeJS.ProcessEnv {
    const home = process.env.HOME || process.env.USERPROFILE || "";
    const customPaths = buildGuiCliSearchPaths(home).join(":");

    const currentPath = process.env.PATH || "";
    const newPath = currentPath ? `${customPaths}:${currentPath}` : customPaths;
    let tempEnv: Record<string, string> = {};
    try {
      const tempDir = this.cliTempDir();
      tempEnv = { TMPDIR: tempDir, TEMP: tempDir, TMP: tempDir };
    } catch {
      tempEnv = {};
    }

    const baseEnv = { ...process.env };
    delete baseEnv[CHAT_CONTEXT];
    // Scrub IDE-injected Antigravity variables so spawned CLIs (like agy)
    // don't connect to the host IDE daemon and get hijacked by IDE metadata.
    for (const key of Object.keys(baseEnv)) {
      if (key.startsWith("ANTIGRAVITY_")) {
        delete baseEnv[key];
      }
    }

    return {
      ...baseEnv,
      ...extraEnv,
      ...tempEnv,
      PATH: newPath,
    };
  }
  private settings: PluginSettings;
  private auth: CLIAuthResolver;
  private foregroundRequestControllers = new Set<AbortController>();
  private foregroundRequestController: AbortController | null = null;
  private requestAbortCleanup = new WeakMap<AbortController, () => void>();
  // v0.28.0 interactive chat image channel: per-CLI-call temp PNG dir + paths.
  // Set by messagesToCliPrompt → contentToCliText, read by buildCliCommand to
  // scope Read, and cleaned up in the CLI/stream finally. See PLUGIN_SCHEMA §2.1.3.
  private _chatImageRunDir: string | null = null;
  private _chatImagePaths: string[] = [];
  private vaultRoot: string;
  private persistSettings?: () => Promise<void>;
  private mcpManager?: MCPManager;
  private beforeProviderLaunch?: () => void | Promise<void>;
  /** Plugin-executed read-only PDF reader (v0.41.0). Never an MCP tool. */
  private localPdfToolRunner?: LocalPdfToolRunner;

  constructor(
    settings: PluginSettings,
    auth: CLIAuthResolver,
    vaultRoot: string = "",
    persistSettings?: () => Promise<void>,
    mcpManager?: MCPManager,
    beforeProviderLaunch?: () => void | Promise<void>,
    private readonly obsidianDirs?: { configDir: string; pluginDir?: string },
  ) {
    this.settings = settings;
    this.auth = auth;
    this.vaultRoot = vaultRoot;
    this.persistSettings = persistSettings;
    this.mcpManager = mcpManager;
    this.beforeProviderLaunch = beforeProviderLaunch;
    // Best-effort startup sweep of crash-leftover chat image temp dirs (v0.28.0).
    this.sweepStaleChatImages();
  }

  /** Install the read-only PDF page reader (v0.41.0). See PLUGIN_SCHEMA §13.7. */
  setLocalPdfToolRunner(runner: LocalPdfToolRunner | undefined): void {
    this.localPdfToolRunner = runner;
  }

  /**
   * Execute one local PDF tool call. Every failure mode — unavailable runner,
   * bad arguments, out-of-range page, exhausted budget, or a document swapped
   * mid-request — becomes a typed tool message the model can answer around.
   * A changed document identity must NEVER be resolved against the new
   * document, so it fails rather than silently reading a different PDF.
   */
  private async runLocalPdfTool(
    name: string,
    rawArgs: string,
    runner: LocalPdfToolRunner | undefined,
    captured: LocalPdfToolContext | undefined,
    budget: number,
    imageBudget: number,
  ): Promise<{ content: string; pagesFetched: number; imagesRead: number }> {
    if (!runner || !captured) {
      return {
        content: "Error: the PDF page reader is not available.",
        pagesFetched: 0,
        imagesRead: 0,
      };
    }
    if (runner.describeContext().documentId !== captured.documentId) {
      return {
        content:
          "Error: the open document changed during this request; the page " +
          "reader is no longer valid. Answer from the context you already have.",
        pagesFetched: 0,
        imagesRead: 0,
      };
    }

    const parsed = parseLocalPdfToolCall(name, rawArgs, captured);
    if (parsed.kind === "error") {
      return {
        content: `Error (${parsed.code}): ${parsed.message}`,
        pagesFetched: 0,
        imagesRead: 0,
      };
    }

    try {
      if (parsed.kind === "read_page_image") {
        // Budgeted separately from text reads: a render plus a vision
        // round-trip is the escalation of last resort, not a browsing mode.
        if (imageBudget <= 0) {
          return {
            content:
              "Error (budget_exhausted): no further page images are available " +
              "for this question. Answer from what you already have.",
            pagesFetched: 0,
            imagesRead: 0,
          };
        }
        const transcribed = await runner.readPageImage(parsed.pageNum);
        if (!transcribed?.trim()) {
          return {
            content:
              `Error (not_found): page ${parsed.pageNum} could not be read as an image.`,
            pagesFetched: 0,
            imagesRead: 1,
          };
        }
        return {
          content: `Page ${parsed.pageNum}, read from the page image:\n${transcribed.trim()}`,
          pagesFetched: 0,
          imagesRead: 1,
        };
      }

      if (parsed.kind === "fetch_page") {
        if (budget <= 0) {
          return {
            content:
              "Error (budget_exhausted): no further page reads are available " +
              "for this question. Answer from the pages you already have.",
            pagesFetched: 0,
            imagesRead: 0,
          };
        }
        const text = await runner.fetchPage(parsed.pageNum);
        if (!text?.trim()) {
          return {
            content: `Error (not_found): page ${parsed.pageNum} has no extractable text.`,
            pagesFetched: 1,
            imagesRead: 0,
          };
        }
        return {
          content: `Page ${parsed.pageNum}:\n${text.trim()}`,
          pagesFetched: 1,
          imagesRead: 0,
        };
      }

      const hits = await runner.searchAnchor(parsed.query, LOCAL_PDF_SEARCH_TOP_K);
      return { content: formatAnchorHits(hits), pagesFetched: 0, imagesRead: 0 };
    } catch (err) {
      const detail = err instanceof Error ? err.message : String(err);
      return {
        content: `Error: PDF reader failed: ${detail}`,
        pagesFetched: 0,
        imagesRead: 0,
      };
    }
  }

  updateSettings(settings: PluginSettings): void {
    this.settings = settings;
  }

  /** Abort the foreground request selected by the active UI surface. */
  abort(): void {
    this.foregroundRequestController?.abort();
  }

  private beginRequest(ownerSignal?: AbortSignal): AbortController {
    const controller = new AbortController();
    if (ownerSignal) {
      const abortFromOwner = () => controller.abort(ownerSignal.reason);
      if (ownerSignal.aborted) {
        abortFromOwner();
      } else {
        ownerSignal.addEventListener("abort", abortFromOwner, { once: true });
        this.requestAbortCleanup.set(controller, () => {
          ownerSignal.removeEventListener("abort", abortFromOwner);
        });
      }
    }
    if (!ownerSignal) {
      this.foregroundRequestControllers.add(controller);
      this.foregroundRequestController = controller;
    }
    return controller;
  }

  private endRequest(controller: AbortController): void {
    this.requestAbortCleanup.get(controller)?.();
    this.requestAbortCleanup.delete(controller);
    this.foregroundRequestControllers.delete(controller);
    if (this.foregroundRequestController === controller) {
      const remaining = Array.from(this.foregroundRequestControllers);
      this.foregroundRequestController = remaining[remaining.length - 1] ?? null;
    }
  }

  private withAbort<T>(operation: () => Promise<T>, signal: AbortSignal): Promise<T> {
    if (signal.aborted) {
      return Promise.reject(new DOMException("aborted", "AbortError"));
    }
    return new Promise<T>((resolve, reject) => {
      const onAbort = () => reject(new DOMException("aborted", "AbortError"));
      signal.addEventListener("abort", onAbort, { once: true });
      if (signal.aborted) {
        signal.removeEventListener("abort", onAbort);
        reject(new DOMException("aborted", "AbortError"));
        return;
      }
      let operationPromise: Promise<T>;
      try {
        operationPromise = operation();
      } catch (error) {
        signal.removeEventListener("abort", onAbort);
        reject(error);
        return;
      }
      operationPromise.then(
        (value) => {
          signal.removeEventListener("abort", onAbort);
          resolve(value);
        },
        (error) => {
          signal.removeEventListener("abort", onAbort);
          reject(error);
        },
      );
    });
  }

  /** Test MCP Connection */
  async testMcpConnection(serverName: string): Promise<{ name: string; version: string }> {
    return new Promise((resolve, reject) => {
      const rawServer = this.settings.mcpServers.find((s) => s.name === serverName);
      if (!rawServer) {
        return reject(new Error(`Server ${serverName} not found in settings.`));
      }

      if (!rawServer.command) {
        return reject(new Error("Command is empty."));
      }

      const serverConfig = this.processMcpServer(rawServer);
      const env = this.getAugmentedEnv(serverConfig.env);

      const child = spawn(serverConfig.command, serverConfig.args, { env });

      // The two pipes can each split a UTF-8 character across reads.
      const stdoutDecoder = new TextDecoder();
      const stderrDecoder = new TextDecoder();
      let stdoutBuffer = "";
      let stderrBuffer = "";
      let resolved = false;

      const timeout = setTimeout(() => {
        if (!resolved) {
          resolved = true;
          child.kill();
          reject(new Error("Connection timed out after 5 seconds."));
        }
      }, 5000);

      child.stdout.on("data", (data) => {
        if (resolved) return;
        stdoutBuffer += stdoutDecoder.decode(data, { stream: true });
        
        // Try to parse out the first complete JSON object (MCP initialize response)
        const lines = stdoutBuffer.split("\n");
        for (const line of lines) {
          if (!line.trim()) continue;
          try {
            const parsed = JSON.parse(line);
            if (parsed.jsonrpc === "2.0" && parsed.id === 1) {
              resolved = true;
              clearTimeout(timeout);
              child.kill();
              
              const info = parsed.result?.serverInfo || { name: "Unknown", version: "Unknown" };
              resolve({ name: info.name, version: info.version });
              return;
            }
          } catch (e) {
            // Incomplete JSON line or non-JSON output, keep buffering
          }
        }
      });

      child.stderr.on("data", (data) => {
        stderrBuffer += stderrDecoder.decode(data, { stream: true });
      });

      child.on("error", (err) => {
        if (!resolved) {
          resolved = true;
          clearTimeout(timeout);
          reject(new Error(`Failed to start process: ${err.message}`));
        }
      });

      child.on("close", (code) => {
        if (!resolved) {
          resolved = true;
          clearTimeout(timeout);
          reject(new Error(`Process exited with code ${code}. Stderr: ${stderrBuffer.substring(0, 200)}`));
        }
      });

      const initMessage = {
        jsonrpc: "2.0",
        id: 1,
        method: "initialize",
        params: {
          protocolVersion: "2024-11-05",
          capabilities: {},
          clientInfo: {
            name: "incurator-obsidian-agent-test",
            version: "1.0.0"
          }
        }
      };
      
      child.stdin?.write(JSON.stringify(initMessage) + "\n");
    });
  }

  /**
   * Stream a chat completion, calling onChunk for each token.
   * Returns the full assembled response text.
   */
  async streamChat(
    messages: LLMMessage[],
    onChunk: (chunk: StreamChunk) => void,
    opts?: { chatDiagnostics?: ChatDiagnosticContext; toolPolicy?: ToolPolicy; signal?: AbortSignal; expectedLocalPdfDocumentId?: string | null }
  ): Promise<string> {
    const checkRecipient = bindRecipient(() => this.settings);
    const controller = this.beginRequest(opts?.signal);
    try {
      if (controller.signal.aborted) {
        onChunk({ text: "", done: true });
        return "";
      }
      await this.beforeProviderLaunch?.();
      checkRecipient();
      if (controller.signal.aborted) {
        onChunk({ text: "", done: true });
        return "";
      }
      const toolPolicy: ToolPolicy = opts?.toolPolicy ?? "auto";
    // Capture the manager once so its presence is stable across the async tool
    // loop below (no state drift if this.mcpManager is swapped mid-flight) and so
    // TypeScript narrows it to non-null after the early return — no `!` needed.
    const mcpManager = this.mcpManager;
    const useCli = this.shouldUseCli(messages);
    // Single decision point PER TOOL FAMILY. `toolPolicy: "none"` funnels into
    // the SAME no-tools single-turn path as CLI providers and the no-manager
    // case, so the tool-free paths can never diverge. `"local-only"` (the Quick
    // Query popover since v0.41.0) refuses MCP identically but may still carry
    // the plugin-executed PDF reader — see PLUGIN_SCHEMA §13.7.
    const injectTools = shouldInjectMcpTools(toolPolicy, Boolean(mcpManager), useCli);
    // Capture the runner AND its resolved context once per request, mirroring
    // the mcpManager capture above: every round must resolve against the same
    // document identity even if the active PDF changes mid-flight.
    const localRunner = this.localPdfToolRunner;
    const injectLocal = shouldInjectLocalTools(toolPolicy, Boolean(localRunner), useCli);
    // A surface can bind its viewer before preparing evidence. Setup above
    // may outlive that tab. Null explicitly denies PDF access for this turn,
    // including when the sidebar still exposes unrelated MCP tools.
    const expected = opts?.expectedLocalPdfDocumentId;
    const live = injectLocal && localRunner && expected !== null ? localRunner.describeContext() : undefined;
    const localContext = expected === undefined || live?.documentId === expected ? live : undefined;
    const localTools = localContext ? buildLocalPdfTools(localContext) : [];

    if ((!injectTools || !mcpManager) && localTools.length === 0) {
      const { text } = await this._streamChatSingleTurn(
        messages,
        onChunk,
        undefined,
        toolPolicy,
        controller,
        opts?.chatDiagnostics,
      );
      return text;
    }

    const rawTools = injectTools && mcpManager ? mcpManager.getAllTools() : [];
    const { tools, routes } = buildMcpToolExposure(rawTools);
    let localFetchBudget = LOCAL_PDF_FETCH_BUDGET;
    let localImageBudget = LOCAL_PDF_IMAGE_BUDGET;

    let currentMessages = [...messages];
    let fullFinalText = "";
    const MAX_RECURSION = 5;
    let iteration = 0;

    while (iteration < MAX_RECURSION) {
      checkRecipient();
      iteration++;
      const isLastTurn = iteration === MAX_RECURSION;
      // Don't pass tools if it's the last turn to force a final answer
      const exposed = [...tools, ...localTools];
      const activeTools = isLastTurn ? undefined : (exposed.length > 0 ? exposed : undefined);

      const { text, tool_calls, toolReply } = await this._streamChatSingleTurn(
        currentMessages,
        onChunk,
        activeTools,
        toolPolicy,
        controller,
        opts?.chatDiagnostics,
      );
      fullFinalText += text;

      if (!tool_calls || tool_calls.length === 0) {
        break;
      }

      // Append assistant's tool call message
      currentMessages.push({
        role: "assistant",
        ...(toolReply ?? { content: text }),
        tool_calls,
      });

      // Execute tools
      for (const tc of tool_calls) {
        onChunk({ text: `\n> Running tool: ${tc.function.name}...\n`, done: false, eventType: "status" });
        try {
          // Local (plugin-executed) tools are routed before MCP so a local name
          // can never reach mcpManager, and so their failures stay typed
          // messages the model can answer around instead of thrown turns.
          if (isLocalPdfToolName(tc.function.name)) {
            const budget = localFetchBudget;
            const outcome = await this.runLocalPdfTool(
              tc.function.name,
              tc.function.arguments || "{}",
              localRunner,
              localContext,
              budget,
              localImageBudget,
            );
            localFetchBudget -= outcome.pagesFetched;
            localImageBudget -= outcome.imagesRead;
            currentMessages.push({
              role: "tool",
              tool_call_id: tc.id,
              name: tc.function.name,
              content: outcome.content,
            });
            continue;
          }

          const route = routes.get(tc.function.name);
          if (!route) throw new Error(`Unknown MCP tool: ${tc.function.name}`);
          if (!mcpManager) throw new Error(`No MCP manager for tool: ${tc.function.name}`);

          let args = {};
          try {
            args = JSON.parse(tc.function.arguments || "{}");
          } catch (e) {
            throw new Error(`Invalid JSON arguments: ${tc.function.arguments}`);
          }

          const result = opts?.chatDiagnostics
            ? await mcpManager.callTool(route.serverName, route.toolName, args, opts.chatDiagnostics)
            : await mcpManager.callTool(route.serverName, route.toolName, args);
          const resultContent = result.content.map(c => c.text).join("\n");
          
          currentMessages.push({
            role: "tool",
            tool_call_id: tc.id,
            name: tc.function.name,
            content: resultContent,
          });
        } catch (e) {
          const errStr = e instanceof Error ? e.message : String(e);
          currentMessages.push({
            role: "tool",
            tool_call_id: tc.id,
            name: tc.function.name,
            content: `Error executing tool: ${errStr}`,
          });
        }
      }
    }

    return fullFinalText;
    } finally {
      this.endRequest(controller);
    }
  }

  // Apply the same DeepSeek capabilities to streaming chat and one-shot requests.
  private buildHttpBody(
    provider: LLMProvider, model: string, messages: LLMMessage[], stream: boolean, tools?: any[],
  ): Record<string, unknown> {
    const body = ADAPTERS[provider].buildBody(messages, stream, tools);
    body.model = model;
    if (provider === "deepseek") {
      if (messages.some((m) => Array.isArray(m.content) && m.content.some((part) => part.type === "image"))
          && !modelSupportsVision(getBundledModelCatalogue(), provider, model)) {
        throw new Error(`${model} does not support images. Choose DeepSeek Flash for image input.`);
      }
      const effort = getLaunchEffort(provider, model, this.settings);
      if (effort) {
        body.thinking = { type: "enabled" };
        body.reasoning_effort = effort;
      }
    }
    return body;
  }

  private async _streamChatSingleTurn(
    messages: LLMMessage[],
    onChunk: (chunk: StreamChunk) => void,
    tools?: any[],
    toolPolicy: ToolPolicy = "auto",
    requestController?: AbortController,
    diagnostics?: ChatDiagnosticContext,
  ): Promise<{ text: string; tool_calls?: any[]; toolReply?: { content: string; reasoning_content: string } }> {
    const ownsController = requestController === undefined;
    const controller = requestController ?? this.beginRequest();
    const checkRecipient = bindRecipient(() => this.settings);
    try {
      const provider = this.settings.provider;

    if (this.shouldUseCli(messages)) {
      const text = await this.streamChatViaCli(
        messages,
        onChunk,
        toolPolicy,
        controller.signal,
        diagnostics,
      );
      return { text };
    }

    // For Ollama, refresh the adapter host from current settings
    if (provider === "ollama") {
      ADAPTERS.ollama = new OllamaAdapter(this.settings.ollamaHost || "http://localhost:11434");
    }

    const adapter = ADAPTERS[provider];
    const credential = provider === "ollama"
      ? { type: "bearer" as const, token: "" }
      : provider === "deepseek"
        ? { type: "bearer" as const, token: this.settings.deepseekApiKey || process.env.DEEPSEEK_API_KEY || "" }
      : await this.auth.resolveCredential(provider);
    checkRecipient();

    // Guard: DeepSeek requires an API key — reject early before making a request
    // that will return a 400 error with a confusing "Invalid assistant message" error.
    if (provider === "deepseek" && !credential.token) {
      throw new Error(
        "DeepSeek API key is not set.\n" +
        "Go to Settings → AI Provider and enter your API key,\n" +
        "or set the DEEPSEEK_API_KEY environment variable."
      );
    }

    const url = adapter.buildUrl(this.settings.model);
    const headers = adapter.buildHeaders(credential);
    const body = this.buildHttpBody(provider, this.settings.model, messages, true, tools);

    // Use fetch for streaming (Obsidian's requestUrl doesn't support streaming)
    let fullText = "";
    const toolCallsMap = new Map<number, any>();
    // DeepSeek requires the raw reasoning field alongside tool calls. Keep the
    // display markup out of the next round, even for streams without a final LF.
    const toolReply = provider === "deepseek" && tools?.length
      ? { content: "", reasoning_content: "" } : undefined;

    try {
      let response: Response;
      try {
        response = await fetch(url, {
          method: "POST",
          headers,
          body: JSON.stringify(body),
          signal: controller.signal,
        });
      } catch (fetchErr) {
        if (isAbortError(fetchErr)) throw fetchErr;
        if (provider === "ollama") {
          throw new Error(
            `Ollama is not reachable at ${this.settings.ollamaHost || "http://localhost:11434"}.\n` +
            `Start it with: ollama serve`
          );
        }
        throw fetchErr;
      }

      if (!response.ok) {
        const errorText = await response.text();
        if (response.status === 401 || response.status === 403) {
          if (provider === "ollama") {
            throw new Error(`Ollama returned auth error ${response.status} — check your Ollama server config.`);
          }
          if (provider === "deepseek") {
            this.auth.invalidate(provider);
            throw new Error(`DeepSeek API authentication failed (${response.status}). Check DEEPSEEK_API_KEY.`);
          }
          this.auth.invalidate(provider);
          new Notice(`${provider} HTTP auth failed. Retrying through the provider CLI login session.`);
          checkRecipient();
          const text = await this.streamChatViaCli(
            messages,
            onChunk,
            toolPolicy,
            controller.signal,
          );
          return { text };
        }
        throw new Error(`LLM API error ${response.status}: ${errorText.slice(0, 200)}`);
      }

      const reader = response.body?.getReader();
      if (!reader) {
        throw new Error("Response body is not readable");
      }

      const decoder = new TextDecoder();
      let buffer = "";

      let isReasoning = false;
      while (true) {
        const { done, value } = await reader.read();
        // At EOF the last unterminated SSE line is complete too.
        buffer += decoder.decode(value, { stream: !done });
        const lines = buffer.split("\n");
        buffer = done ? "" : lines.pop() || "";

        for (const line of lines) {
          if (!line.trim()) continue;
          const chunk = adapter.parseStreamChunk(line);
          if (chunk) {
            // The UI receives its existing formatted text, never a second copy
            // of the provider's tool-only field in the public stream chunk.
            const { reasoning_content: reasoning, ...display } = chunk;
            if (toolReply) {
              toolReply.content += chunk.text;
              toolReply.reasoning_content += reasoning ?? "";
            }
            let chunkText = "";
            if (reasoning) {
              chunkText = (isReasoning ? "" : "<think>\n") + reasoning;
              isReasoning = true;
            }
            if (isReasoning && chunk.text) {
              isReasoning = false;
              chunkText += "\n</think>\n\n";
            }
            chunkText += chunk.text;
            fullText += chunkText;
            
            if (chunk.tool_calls) {
              for (const tc of chunk.tool_calls) {
                const tcId = tc.id || `call_${Math.random().toString(36).substring(2, 9)}`;
                if (!toolCallsMap.has(tc.index)) {
                  toolCallsMap.set(tc.index, { id: tcId, type: tc.type || "function", function: { name: tc.function?.name || "", arguments: tc.function?.arguments || "" } });
                } else {
                  const existing = toolCallsMap.get(tc.index);
                  if (tc.function?.arguments) existing.function.arguments += tc.function.arguments;
                }
              }
            }
            
            // Re-emit chunk with formatted text
            onChunk({ ...display, text: chunkText });
            if (chunk.done) break;
          }
        }
        if (done) break;
      }

      if (isReasoning) {
        // Ensure reasoning block is closed if the stream ends abruptly
        isReasoning = false;
        fullText += "\n</think>\n\n";
        onChunk({ text: "\n</think>\n\n", done: false });
      }

      // Ensure we send a done signal
      onChunk({ text: "", done: true });
    } catch (err: unknown) {
      if (isAbortError(err)) {
        onChunk({ text: "", done: true });
        return { text: fullText };
      }
      const msg = err instanceof Error ? err.message : String(err);
      if (isQuotaErrorMessage(msg)) {
        throw new Error(formatQuotaErrorMessage(provider, msg));
      }
      throw err;
    }

    const tool_calls = toolCallsMap.size > 0 ? Array.from(toolCallsMap.values()) : undefined;
    return { text: fullText, tool_calls, toolReply };
    } finally {
      if (ownsController) this.endRequest(controller);
    }
  }

  /**
   * Non-streaming request (for inline edits where we need the full result).
   */
  async complete(
    messages: LLMMessage[],
    opts?: { chatDiagnostics?: ChatDiagnosticContext; model?: string; toolPolicy?: ToolPolicy; signal?: AbortSignal }
  ): Promise<string> {
    const checkRecipient = bindRecipient(() => this.settings);
    const controller = this.beginRequest(opts?.signal);
    try {
      if (controller.signal.aborted) {
        throw new DOMException("aborted", "AbortError");
      }
      await this.beforeProviderLaunch?.();
      checkRecipient();
      if (controller.signal.aborted) {
        throw new DOMException("aborted", "AbortError");
      }
      const provider = this.settings.provider;
    // Per-call model override (v0.21.0): a task-specialized light model (e.g.
    // Convert-to-LaTeX) may run on a smaller model than the main chat `model`.
    // Empty/unset falls back to the configured model, preserving prior behavior.
    const model = opts?.model?.trim() || this.settings.model;
    const toolPolicy: ToolPolicy = opts?.toolPolicy ?? "auto";

    if (this.shouldUseCli(messages)) {
      // `await` is load-bearing: returning the promise unawaited settles the
      // enclosing `try`, so the `finally` runs `endRequest(controller)` at
      // LAUNCH instead of at completion. That detaches the owner's abort
      // listener while the CLI child is still running, so a Stop/dismiss no
      // longer reaches it.
      return await this.completeViaCli(messages, toolPolicy, model, controller.signal, opts?.chatDiagnostics);
    }

    // Ollama uses fetch for non-streaming too (requestUrl may not reach localhost in all envs)
    if (provider === "ollama") {
      ADAPTERS.ollama = new OllamaAdapter(this.settings.ollamaHost || "http://localhost:11434");
      const adapter = ADAPTERS.ollama;
      const body = adapter.buildBody(messages, false);
      (body as Record<string, unknown>).model = model;
      try {
        const res = await fetch(adapter.buildUrl(model), {
          method: "POST",
          headers: adapter.buildHeaders({ type: "bearer", token: "" }),
          body: JSON.stringify(body),
          signal: controller.signal,
        });
        if (!res.ok) throw new Error(`Ollama error ${res.status}: ${await res.text()}`);
        return adapter.parseFullResponse(await res.json());
      } catch (err) {
        if (isAbortError(err)) throw err;
        const msg = err instanceof Error ? err.message : String(err);
        if (msg.includes("Failed to fetch") || msg.includes("ECONNREFUSED")) {
          throw new Error(`Ollama not reachable at ${this.settings.ollamaHost || "http://localhost:11434"}. Run: ollama serve`);
        }
        throw new Error(`Ollama request failed: ${msg}`);
      }
    }

    const adapter = ADAPTERS[provider];
    const credential = provider === "deepseek"
      ? { type: "bearer" as const, token: this.settings.deepseekApiKey || process.env.DEEPSEEK_API_KEY || "" }
      : await this.auth.resolveCredential(provider);
    checkRecipient();

    let url = adapter.buildUrl(model);
    const headers = adapter.buildHeaders(credential);
    const body = this.buildHttpBody(provider, model, messages, false);

    // For Antigravity non-streaming, use generateContent instead of streamGenerateContent
    if (provider === "antigravity") {
      url = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent`;
    }

    try {
      const response = await this.withAbort(
        () => requestUrl({
          url,
          method: "POST",
          headers,
          body: JSON.stringify(body),
        }),
        controller.signal,
      );

      return adapter.parseFullResponse(response.json);
    } catch (err: unknown) {
      if (isAbortError(err)) {
        throw err;
      }
      const msg = err instanceof Error ? err.message : String(err);
      if (msg.includes("401") || msg.includes("403")) {
        if (provider === "deepseek") {
          this.auth.invalidate(provider);
          throw new Error("DeepSeek API authentication failed. Check DEEPSEEK_API_KEY.");
        }
        this.auth.invalidate(provider);
        new Notice(`${provider} HTTP auth failed. Retrying through the provider CLI login session.`);
        // Same `await` requirement as the primary CLI path above: without it the
        // enclosing `finally` tears the request down at launch.
        checkRecipient();
        return await this.completeViaCli(messages, toolPolicy, model, controller.signal, opts?.chatDiagnostics);
      }
      if (isQuotaErrorMessage(msg)) {
        throw new Error(formatQuotaErrorMessage(provider, msg));
      }
      throw new Error(`LLM request failed: ${msg}`);
    }
    } finally {
      this.endRequest(controller);
    }
  }

  private shouldUseCli(_messages: LLMMessage[]): boolean {
    if (this.settings.provider === "ollama" || this.settings.provider === "deepseek") return false;
    return true;
  }

  // Newer Antigravity versions can start a language server scoped to this
  // process. A shared server may already hold another turn's environment.
  // Probe the same executable in the same sandbox, outside model input.
  private agyCapability?: { key: string; result: Promise<boolean> };
  private async supportsAgyNoServer(): Promise<boolean> {
    const env = this.getAugmentedEnv();
    for (const directory of (env.PATH || "").split(":")) {
      if (!isAbsolute(directory)) continue;
      const file = join(directory, "agy");
      try {
        const stat = statSync(file, {throwIfNoEntry:false});
        if (!stat?.isFile() || !(stat.mode & 0o111)) continue;
        const key = [file, stat.dev, stat.ino, stat.size, stat.mtimeMs, stat.ctimeMs].join("\0");
        if (this.agyCapability?.key === key) return this.agyCapability.result;
        const {command, args} = this.wrapWithOsSandbox({command:file, args:["--help"]}, "antigravity");
        const result = execFileAsync(command, args, {
          env, cwd:this.getCliCwd(), timeout:3000, windowsHide:true,
        }).then(({stdout,stderr}) => /^\s*--no-server(?:\s|$)/m.test(stdout + "\n" + stderr),
          () => false);
        this.agyCapability = {key, result};
        return result;
      } catch {
        // A missing, unreadable or incompatible CLI keeps the original
        // command. Normal launch still enforces mandatory containment.
        return false;
      }
    }
    return false;
  }

  private async streamChatViaCli(
    messages: LLMMessage[],
    onChunk: (chunk: StreamChunk) => void,
    toolPolicy: ToolPolicy = "auto",
    signal: AbortSignal,
    diagnostics?: ChatDiagnosticContext,
  ): Promise<string> {
    const checkRecipient = bindRecipient(() => this.settings);
    const isolate = !signal.aborted && !!diagnostics && toolPolicy === "auto" &&
      this.settings.provider === "antigravity" && await this.supportsAgyNoServer();
    checkRecipient();
    return new Promise((resolve, reject) => {
      if (signal.aborted) {
        onChunk({ text: "", done: true });
        resolve("");
        return;
      }
      const provider = this.settings.provider;
      const prompt = this.messagesToCliPrompt(messages);
      const imageRunDir = this._chatImageRunDir;
      let cwd: string;
      let outputFile: string | undefined;
      let diagnosticLog: string | undefined;
      let command: string;
      let args: string[] = [];
      let env: Record<string, string> | undefined;
      let stdin: string | undefined;
      try {
        cwd = this.getCliCwd();
        diagnosticLog = provider === "antigravity"
          ? join(cwd, `agy-${Date.now()}-${Math.random().toString(36).slice(2)}.log`)
          : undefined;
        outputFile =
          provider === "openai"
            ? join(
                cwd,
                `codex-output-${Date.now()}-${Math.random().toString(36).slice(2)}.txt`
              )
            : undefined;
        ({ command, args, env, stdin } = this.buildCliCommand(
          prompt,
          outputFile,
          provider,
          true,
          toolPolicy,
          undefined,
          diagnosticLog,
          diagnostics,
          isolate,
        ));
      } catch (err) {
        // Synchronous setup failed before any child spawn, so neither "close"
        // nor "error" will fire — clean the image dir here so it never leaks.
        this.cleanupChatConfig(args);
        this.cleanupChatImageDir(imageRunDir);
        reject(err instanceof Error ? err : new Error(String(err)));
        return;
      }

      let fullOutput = "";
      let fullStdout = "";
      let fullStderr = "";

      // State for CLI JSON/event parsing
      let jsonBuffer = "";
      let codexJsonBuffer = "";
      let inThinking = false;
      let prevThinkingLen = 0;
      let prevTextLen = 0;
      const seenToolIds = new Map<string, string>();
      let claudeResult = "";
      let claudeIsError = false;
      let statusBlockOpen = false;
      let lastCodexStatus = "";
      let codexAnswerText = "";
      const nativeStream = provider === "openai" || provider === "antigravity"
        ? new CliAnswerStream(provider) : null;
      let observedUsage: Partial<ProviderUsage> | undefined;

      const emitCodexStatus = (status: string) => {
        if (!status || status === lastCodexStatus) return;
        lastCodexStatus = status;
        if (!statusBlockOpen) {
          onChunk({ text: "<thinking>\n", done: false });
          statusBlockOpen = true;
        }
        onChunk({ text: `\n- ${status}`, done: false });
      };

      const closeStatusBlock = () => {
        if (statusBlockOpen) {
          onChunk({ text: "\n</thinking>\n\n", done: false });
          statusBlockOpen = false;
          inThinking = false;
        }
      };

      const processNativeLine = (line: string) => {
        if (!nativeStream) return;
        const chunk = nativeStream.consume(line);
        const status = chunk.status || (provider === "openai" ? this.summarizeCodexJsonLine(line) : "");
        if (status) emitCodexStatus(status);
        if (chunk.text) {
          closeStatusBlock();
          onChunk({ text: chunk.text, done: false });
        }
        codexAnswerText = nativeStream.text;
      };

      const emitMcpAvailability = () => {
        const enabledServers = this.settings.mcpServers
          .filter((server) => server.enabled && server.name.trim())
          .map((server) => server.name.trim());
        if (enabledServers.length === 0) return;
        emitCodexStatus(`MCP servers available: ${enabledServers.join(", ")}`);
      };

      const processClaudeJsonLine = (line: string) => {
        if (!line.trim()) return;
        let event: Record<string, unknown>;
        try {
          event = JSON.parse(line);
        } catch {
          return;
        }

        if (event.type === "assistant") {
          const content = (event.message as Record<string, unknown>)?.content as Array<Record<string, unknown>> || [];
          for (const block of content) {
            if (block.type === "thinking") {
              const thinking = (block.thinking as string) || "";
              if (thinking.length > prevThinkingLen) {
                if (!inThinking) {
                  if (!statusBlockOpen) {
                    onChunk({ text: "<thinking>\n", done: false });
                    statusBlockOpen = true;
                  } else {
                    onChunk({ text: "\n\n", done: false });
                  }
                  inThinking = true;
                }
                onChunk({ text: thinking.slice(prevThinkingLen), done: false });
                prevThinkingLen = thinking.length;
              }
            } else if (block.type === "tool_use") {
              const toolId = (block.id as string) || "";
              if (!seenToolIds.has(toolId)) {
                const toolName = (block.name as string) || "tool";
                seenToolIds.set(toolId, toolName);
                if (inThinking) {
                  inThinking = false;
                }
                if (!statusBlockOpen) {
                  onChunk({ text: "<thinking>\n", done: false });
                  statusBlockOpen = true;
                }
                const input = block.input as Record<string, unknown> || {};
                // Format args as compact JSON, capped to avoid huge blocks
                const argsJson = JSON.stringify(input, null, 2);
                const argsDisplay = argsJson.length > 800 ? argsJson.slice(0, 800) + "\n  ..." : argsJson;
                onChunk({ text: `\n\n🔧 **${toolName}**\n\`\`\`json\n${argsDisplay}\n\`\`\``, done: false });
              }
            } else if (block.type === "text") {
              const text = (block.text as string) || "";
              if (text.length > prevTextLen) {
                if (inThinking || statusBlockOpen) {
                  onChunk({ text: "\n</thinking>\n\n", done: false });
                  inThinking = false;
                  statusBlockOpen = false;
                }
                onChunk({ text: text.slice(prevTextLen), done: false });
                prevTextLen = text.length;
              }
            }
          }
        } else if (event.type === "user") {
          const content = (event.message as Record<string, unknown>)?.content as Array<Record<string, unknown>> || [];
          for (const block of content) {
            if (block.type === "tool_result") {
              const toolId = (block.tool_use_id as string) || "tool";
              const toolName = seenToolIds.get(toolId) || "tool";
              let resultText = "";
              if (typeof block.content === "string") {
                resultText = block.content;
              } else if (Array.isArray(block.content)) {
                resultText = JSON.stringify(block.content, null, 2);
              } else if (event.tool_use_result) {
                resultText = JSON.stringify(event.tool_use_result, null, 2);
              }
              
              resultText = formatMcpToolResultForDisplay(toolName, resultText);
              if (!statusBlockOpen) {
                onChunk({ text: "<thinking>\n", done: false });
                statusBlockOpen = true;
              }
              onChunk({ text: `\n\n✅ **${toolName}** result:\n\`\`\`\n${resultText}\n\`\`\``, done: false });
            }
          }
        } else if (event.type === "result") {
          if (statusBlockOpen || inThinking) {
            onChunk({ text: "\n</thinking>\n\n", done: false });
            inThinking = false;
            statusBlockOpen = false;
          }
          claudeResult = (event.result as string) || "";
          claudeIsError = (event.is_error as boolean) || false;
          observedUsage = this.mergeUsage(observedUsage, this.extractUsage(event, provider));
        }
      };

      if (provider === "openai") {
        emitCodexStatus(`Preparing context for ${this.settings.model}`);
        emitCodexStatus("Starting Codex CLI");
      } else if (provider === "antigravity") {
        emitCodexStatus("Starting Antigravity CLI");
      }
      emitMcpAvailability();

      let child: ReturnType<typeof spawn>;
      let quotaWatch: ReturnType<typeof watchAgyQuota> | undefined;
      try {
        quotaWatch = diagnosticLog ? watchAgyQuota(diagnosticLog, (reason) => {
          if (signal.aborted) return;
          fullStderr += `\n${reason}`;
          quotaWatch?.dispose();
          child.kill();
          closeStatusBlock();
          reject(new Error(formatQuotaErrorMessage(provider, reason)));
        }) : undefined;
        child = spawn(command, args, {
          cwd,
          env: this.getAugmentedEnv(env),
          stdio: ["pipe", "pipe", "pipe"],
          windowsHide: true,
        });
      } catch (err) {
        quotaWatch?.dispose();
        this.cleanupChatConfig(args);
        this.cleanupChatImageDir(imageRunDir);
        reject(err);
        return;
      }

      // Early model rejection can close the pipe during a large write. Let
      // cancellation and native diagnostics take priority over a broken pipe.
      let inputError: Error | undefined;
      child.stdin?.once("error", error => { inputError = error; });
      child.stdin?.end(stdin);

      const abortChild = () => {
        quotaWatch?.dispose();
        child.kill();
      };
      if (signal.aborted) abortChild();
      else signal.addEventListener("abort", abortChild, { once: true });
      const detachAbort = () => signal.removeEventListener("abort", abortChild);

      const stdoutDecoder = new TextDecoder("utf-8");
      const stderrDecoder = new TextDecoder("utf-8");

      const processStdoutText = (text: string) => {
        if (!text) return;
        fullOutput += text;

        if (provider === "claude") {
          jsonBuffer += text;
          const lines = jsonBuffer.split("\n");
          jsonBuffer = lines.pop() || "";
          for (const line of lines) {
            processClaudeJsonLine(line);
          }
        } else if (nativeStream) {
          codexJsonBuffer += text;
          const lines = codexJsonBuffer.split("\n");
          codexJsonBuffer = lines.pop() || "";
          for (const line of lines) {
            processNativeLine(line);
          }
        } else {
          closeStatusBlock();
          onChunk({ text, done: false });
        }
      };

      child.stdout?.on("data", (data) => {
        const text = stdoutDecoder.decode(data, { stream: true });
        
        fullStdout += text;
        const authKeywords = [
          "Authentication required",
          "paste the authorization code",
          "You must login",
          "claude login",
          "codex login",
          "Session expired"
        ];
        if (!nativeStream && authKeywords.some(kw => fullStdout.includes(kw))) {
          child.kill();
          reject(new Error(`CLI authentication required. Please go to Settings -> Incurator -> ${provider} and click 'Login' to authenticate interactively.`));
          return;
        }

        processStdoutText(text);
      });

      child.stderr?.on("data", (data) => {
        const text = stderrDecoder.decode(data, { stream: true });
        
        fullStderr += text;
        const authKeywords = [
          "Authentication required",
          "paste the authorization code",
          "You must login",
          "claude login",
          "codex login",
          "Session expired"
        ];
        if (!nativeStream && authKeywords.some(kw => fullStderr.includes(kw))) {
          child.kill();
          reject(new Error(`CLI authentication required. Please go to Settings -> Incurator -> ${provider} and click 'Login' to authenticate interactively.`));
          return;
        }

        // Native JSON providers have structured failure events. Their stderr
        // can quote arbitrary diagnostics (including 429), so it cannot justify
        // killing a valid answer. agy's hidden retries are monitored separately
        // through this invocation's exact runtime failure records.
        if (!nativeStream && isUnambiguousQuotaError(fullStderr)) {
          child.kill();
          reject(new Error(formatQuotaErrorMessage(provider, fullStderr.trim())));
          return;
        }

        // For non-JSON stdout providers, intercept stderr as thinking updates.
        // agy can occasionally route the final answer through stderr; only
        // display known status/progress lines here and recover answer-like
        // stderr content on process close if stdout stayed empty.
        if (provider === "antigravity") {
          const lines = text.split("\n");
          for (const line of lines) {
            const cleanLine = line.trim();
            if (cleanLine && isAntigravityStatusLine(cleanLine)) {
              emitCodexStatus(cleanLine);
            }
          }
        } else if (provider !== "claude" && provider !== "openai") {
          const lines = text.split("\n");
          for (const line of lines) {
            const cleanLine = line.trim();
            if (cleanLine) {
              emitCodexStatus(cleanLine);
            }
          }
        }
      });

      child.on("close", (code) => {
        if (!signal.aborted) quotaWatch?.poll();
        quotaWatch?.dispose();
        detachAbort();
        // v0.28.0: clean the per-call image dir on every terminal path (success,
        // error-exit, and abort → kill → close all flow through here).
        this.cleanupChatConfig(args);
        this.cleanupChatImageDir(imageRunDir);
        processStdoutText(stdoutDecoder.decode());
        fullStderr += stderrDecoder.decode();

        if (provider === "claude") {
          // Flush remaining buffer
          if (jsonBuffer.trim()) processClaudeJsonLine(jsonBuffer);
          if (inThinking || statusBlockOpen) onChunk({ text: "</thinking>\n\n", done: false });
          onChunk({ text: "", done: true });
          if (claudeIsError) {
            reject(new Error(`claude CLI error: ${claudeResult}`));
          } else {
            this.recordUsage(provider, observedUsage);
            resolve(claudeResult || fullOutput);
          }
          return;
        }

        if (nativeStream && codexJsonBuffer.trim()) {
          processNativeLine(codexJsonBuffer);
        }

        // Account for the complete native event stream before a Codex last-message
        // file replaces it with answer text. Completion uses the same reducer.
        if (nativeStream) observedUsage = this.extractUsageFromJsonLines(fullOutput, provider);

        if (outputFile && existsSync(outputFile)) {
          try {
            fullOutput = readFileSync(outputFile, "utf-8").trim();
            const finalDelta = nativeStream?.reconcileFinal(fullOutput);
            if (finalDelta) {
              closeStatusBlock();
              onChunk({ text: finalDelta, done: false });
            }
            unlinkSync(outputFile);
          } catch (e) {
            // ignore
          }
        } else if (!nativeStream) {
          fullOutput = this.cleanCliOutput(provider, fullOutput);
        }

        if (nativeStream) {
          fullOutput = nativeStream.text;
          codexAnswerText = fullOutput;
        }

        closeStatusBlock();

        const trimmedOutput = fullOutput.trim();
        // The user-visible answer: codex streams via codexAnswerText, other CLI
        // providers stream fullOutput. Use this to decide "did we answer at all".
        const emittedAnswer =
          provider === "openai"
            ? codexAnswerText.trim() || trimmedOutput
            : trimmedOutput;
        const aborted = signal.aborted;
        // NEVER scan the answer for quota keywords — see `quotaEvidenceFor`.
        // Deliberately NOT `emittedAnswer`: for codex that falls back to the raw
        // JSON event stream, which would stop stdout being scanned and hide a
        // refusal printed inside it.
        const combinedForQuota = quotaEvidenceFor(
          fullStderr,
          fullOutput,
          userVisibleAnswer(provider, codexAnswerText, trimmedOutput)
        );

        if (aborted) {
          onChunk({ text: "", done: true });
          this.recordUsage(provider, observedUsage);
          resolve(fullOutput);
        } else if (nativeStream?.error || (provider === "antigravity" && isAntigravityTimeoutDiagnostic(fullStderr))) {
          closeStatusBlock();
          reject(new Error(nativeStream?.error || "Antigravity timed out before completing the answer. Partial output is preserved."));
        } else if (code === 0 && provider === "antigravity" && !nativeStream?.hasFinalResult) {
          reject(new Error("Antigravity ended without a successful final result. Partial output is preserved."));
        } else if (!nativeStream && isQuotaErrorMessage(combinedForQuota)) {
          // Provider token/quota exhausted — surface a real error instead of
          // spinning forever or silently returning an empty answer.
          reject(
            new Error(
              formatQuotaErrorMessage(
                provider,
                fullStderr.trim() || trimmedOutput || "quota or capacity exhausted"
              )
            )
          );
        } else if (code !== 0) {
          const errText = fullStderr.trim();
          reject(new Error(`${provider} CLI failed: ${errText.slice(0, 500)}`));
        } else if (inputError) {
          reject(inputError);
        } else if (emittedAnswer.length === 0) {
          // Exit 0 but no answer text — e.g. agy shows "Thinking…" then ends with
          // nothing. Usually quota/capacity, a timeout, or an empty model
          // response. Reject so the UI shows an error instead of an empty bubble
          // or an endless spinner.
          const errText = fullStderr.trim();
          // Name the cause when the CLI told us what it was. A denied tool and an
          // exhausted quota are indistinguishable from here — both are "exit 0,
          // no answer" — and sending someone to switch providers over a
          // permission problem costs them a change that cannot possibly help.
          const denied = errText
            .split(/\r?\n/)
            .some((line) => isAntigravityPermissionDenial(line));
          reject(
            new Error(
              denied
                ? `${provider} attempted a tool outside this chat's permitted scope and returned no answer. The request failed; no note edit was applied.`
                : `${provider} returned no answer (empty response).` +
                  (errText ? `\n\n${errText.slice(0, 400)}` : "") +
                  `\n\nThe CLI supplied no completed answer. Account usage cannot be determined from an empty response.`
            )
          );
        } else {
          onChunk({ text: "", done: true });
          this.recordUsage(provider, observedUsage);
          resolve(fullOutput);
        }
      });

      child.on("error", (err) => {
        quotaWatch?.dispose();
        detachAbort();
        // spawn failure may fire without a "close"; clean the image dir here too.
        this.cleanupChatConfig(args);
        this.cleanupChatImageDir(imageRunDir);
        const msg = err instanceof Error ? err.message : String(err);
        if (msg.includes("ENOENT")) {
          reject(
            new Error(
              `${provider} CLI "${command}" is not installed or not found on PATH.\n\nInstall the CLI first, then retry.`
            )
          );
        } else {
          reject(
            new Error(
              `${provider} CLI request failed: ${msg}\n\nRun the provider CLI login again, then retry.`
            )
          );
        }
      });
    });
  }

  private summarizeToolInput(toolName: string, input: Record<string, unknown>): string {
    const lower = toolName.toLowerCase();
    if (lower === "bash") return `\`${String(input.command || "").slice(0, 120)}\``;
    if (lower === "read") return String(input.file_path || "").split("/").pop() || "";
    if (lower === "write" || lower === "edit") return String(input.file_path || "").split("/").pop() || "";
    if (lower === "websearch") return `"${String(input.query || "").slice(0, 80)}"`;
    if (lower === "webfetch") return String(input.url || "").slice(0, 80);
    // MCP tools: mcp_<server>_<method> → show method + first value
    const keys = Object.keys(input);
    if (keys.length === 0) return "";
    const first = String(input[keys[0]] || "").slice(0, 80);
    return first ? `${keys[0]}="${first}"` : "";
  }

  private summarizeCodexJsonLine(line: string): string | null {
    if (!line.trim()) return null;
    let event: Record<string, unknown>;
    try {
      event = JSON.parse(line) as Record<string, unknown>;
    } catch {
      return null;
    }

    const msg =
      event.msg && typeof event.msg === "object"
        ? (event.msg as Record<string, unknown>)
        : undefined;
    const type = String(event.type || msg?.type || "");
    const item = (event.item || msg || event) as Record<string, unknown>;
    const itemType = String(item.type || "");
    const toolName = this.findNestedString(item, ["name", "tool_name", "command"]);

    if (type.includes("turn.started")) return "Planning the answer";
    if (type.includes("turn.completed")) return "Composing final response";
    if (type.includes("error")) return "Codex reported an error";
    if (type.includes("item.started") || type.includes("item.completed")) {
      if (itemType.includes("reasoning")) return "Reasoning over the supplied context";
      if (itemType.includes("tool") || toolName) {
        // Show actual tool name and arguments for MCP tool calls
        const isMcp = toolName && toolName.startsWith("mcp_");
        const callArgs = this.findNestedString(item, ["arguments", "input", "params"]);
        if (isMcp && callArgs) {
          return `🔧 **${toolName}** \`${callArgs.slice(0, 120)}\``;
        }
        return `Using tool: **${toolName || "unknown"}**`;
      }
      if (itemType.includes("message")) return "Drafting response text";
    }
    // Tool output / result events
    if (type.includes("tool_result") || type.includes("tool_output")) {
      const outputVal = this.findNestedString(item, ["output", "result", "content"]);
      const name = toolName || "tool";
      return outputVal ? `✅ **${name}** → \`${outputVal.slice(0, 120)}\`` : `✅ **${name}** returned`;
    }

    return null;
  }

  private findNestedString(value: unknown, keys: string[]): string | null {
    if (!value || typeof value !== "object") return null;
    const record = value as Record<string, unknown>;
    for (const key of keys) {
      const candidate = record[key];
      if (typeof candidate === "string" && candidate.trim()) {
        return candidate.trim().slice(0, 120);
      }
    }
    for (const child of Object.values(record)) {
      const found = this.findNestedString(child, keys);
      if (found) return found;
    }
    return null;
  }

  private async completeViaCli(
    messages: LLMMessage[],
    toolPolicy: ToolPolicy = "auto",
    model = this.settings.model,
    signal?: AbortSignal,
    diagnostics?: ChatDiagnosticContext,
  ): Promise<string> {
    if (signal?.aborted) {
      throw new DOMException("aborted", "AbortError");
    }
    const provider = this.settings.provider;
    const checkRecipient = bindRecipient(() => this.settings);
    const isolate = !!diagnostics && toolPolicy === "auto" && provider === "antigravity" &&
      await this.supportsAgyNoServer();
    checkRecipient();
    if (signal?.aborted) throw new DOMException("aborted", "AbortError");
    const prompt = this.messagesToCliPrompt(messages);
    const imageRunDir = this._chatImageRunDir;
    const cwd = this.getCliCwd();
    const diagnosticLog = provider === "antigravity"
      ? join(cwd, `agy-${Date.now()}-${Math.random().toString(36).slice(2)}.log`)
      : undefined;
    const outputFile =
      provider === "openai"
        ? join(
            cwd,
            `codex-output-${Date.now()}-${Math.random().toString(36).slice(2)}.txt`
          )
        : undefined;
    const { command, args, env, stdin } = this.buildCliCommand(
      prompt,
      outputFile,
      provider,
      true,
      toolPolicy,
      model,
      diagnosticLog,
      diagnostics,
      isolate,
    );

    // Compose caller cancellation with a terminal provider diagnostic without
    // aborting another overlapping invocation or mutating shared settings.
    const invocation = new AbortController();
    let quotaWatch: ReturnType<typeof watchAgyQuota> | undefined;
    const abortInvocation = () => {
      quotaWatch?.dispose();
      invocation.abort();
    };
    if (signal?.aborted) invocation.abort();
    else signal?.addEventListener("abort", abortInvocation, { once: true });
    let quotaReason = "";
    try {
      quotaWatch = diagnosticLog ? watchAgyQuota(diagnosticLog, (reason) => {
        if (signal?.aborted) return;
        quotaReason = reason;
        invocation.abort();
      }) : undefined;
      const run = execFileAsync(command, args, {
        cwd,
        env: this.getAugmentedEnv(env),
        timeout: CLI_TIMEOUT_MS,
        maxBuffer: 10 * 1024 * 1024,
        windowsHide: true,
        signal: invocation.signal,
      });
      let inputError: Error | undefined;
      if (stdin !== undefined) {
        run.child.stdin?.once("error", error => { inputError = error; });
        run.child.stdin?.end(stdin);
      }
      const { stdout, stderr } = await run;
      if (signal?.aborted) throw new DOMException("aborted", "AbortError");
      quotaWatch?.poll();
      if (quotaReason) throw new Error(formatQuotaErrorMessage(provider, quotaReason));
      if (inputError) throw inputError;

      if (provider === "claude") {
        const result = this.extractClaudeJsonResult(stdout);
        if (result !== null) {
          this.recordUsage(provider, this.extractUsageFromJsonLines(stdout, provider));
          return result;
        }
        throw new Error("claude CLI returned no result event.");
      }

      if (provider === "antigravity") {
        const stream = new CliAnswerStream(provider);
        for (const line of stdout.split(/\r?\n/)) stream.consume(line);
        if (stream.error || isAntigravityTimeoutDiagnostic(stderr)) {
          throw new Error(stream.error || "Antigravity timed out before completing the answer.");
        }
        if (!stream.hasFinalResult) throw new Error("Antigravity ended without a successful final result.");
        if (!stream.text.trim()) throw new Error(stderr.trim() || "Antigravity returned no answer.");
        this.recordUsage(provider, this.extractUsageFromJsonLines(stdout, provider));
        return stream.text;
      }

      const output =
        outputFile && existsSync(outputFile)
          ? readFileSync(outputFile, "utf-8").trim()
          : this.cleanCliOutput(provider, stdout);
      if (output.length > 0) {
        this.recordUsage(provider, this.extractUsageFromJsonLines(stdout, provider));
        return output;
      }

      const err = stderr.trim();
      if (err.length > 0) {
        throw new Error(err.slice(0, 500));
      }
      throw new Error(`${provider} CLI returned an empty response.`);
    } catch (err: unknown) {
      if (signal?.aborted) throw new DOMException("aborted", "AbortError");
      if (quotaReason) throw new Error(formatQuotaErrorMessage(provider, quotaReason));
      if (err instanceof Error && err.name === "AbortError") throw err;
      const msg = err instanceof Error ? err.message : String(err);
      if (msg.includes("ENOENT")) {
        throw new Error(
          `${provider} CLI is not installed or not found on PATH.\n\nInstall the CLI first, then retry.`
        );
      }
      throw new Error(`${provider} CLI request failed: ${msg}`);
    } finally {
      quotaWatch?.dispose();
      signal?.removeEventListener("abort", abortInvocation);
      if (outputFile && existsSync(outputFile)) {
        unlinkSync(outputFile);
      }
      this.cleanupChatConfig(args);
      this.cleanupChatImageDir(imageRunDir);
    }
  }

  private extractClaudeJsonResult(stdout: string): string | null {
    for (const line of stdout.trim().split("\n").reverse()) {
      try {
        const event = JSON.parse(line) as Record<string, unknown>;
        if (event.type === "result") {
          if (event.is_error) throw new Error(String(event.result || "claude error"));
          return String(event.result || "");
        }
      } catch (e) {
        if (e instanceof Error && e.message.startsWith("claude error")) throw e;
      }
    }
    return null;
  }

  private extractUsageFromJsonLines(stdout: string, provider: LLMProvider): Partial<ProviderUsage> | undefined {
    // One prompt per native process. The final turn totals can repeat numbers
    // already seen in progress. Match snapshots by step identity, never value:
    // distinct steps can consume exactly the same number of tokens.
    const steps = new Map<number, Partial<ProviderUsage>>();
    let terminal: Partial<ProviderUsage> | undefined;
    let fallback: Partial<ProviderUsage> | undefined;
    for (const line of stdout.split("\n")) {
      if (!line.trim()) continue;
      let event: Record<string, unknown>;
      try { event = JSON.parse(line); } catch { continue; }
      if (!event || typeof event !== "object") continue;
      const usage = this.extractUsage(event, provider);
      if (!usage) continue;
      if (provider !== "antigravity" && provider !== "openai") {
        fallback = this.mergeUsage(fallback, usage);
        continue;
      }
      const final = provider === "antigravity" ? event.event === "result" : event.type === "turn.completed";
      const index = (event.step_update as Record<string, unknown> | undefined)?.step_index;
      if (final) {
        terminal = { ...terminal, ...usage };
      } else if (provider === "antigravity" && typeof index === "number" && Number.isInteger(index)) {
        steps.set(index, { ...steps.get(index), ...usage });
      } else {
        // Without a step identifier, repeated progress is a single snapshot.
        fallback = { ...fallback, ...usage };
      }
    }
    let indexed: Partial<ProviderUsage> | undefined;
    for (const step of steps.values()) indexed = this.mergeUsage(indexed, step);
    return terminal || indexed ? { ...fallback, ...indexed, ...terminal } : fallback;
  }

  private extractUsage(event: Record<string, unknown>, provider: LLMProvider): Partial<ProviderUsage> | undefined {
    const usageCandidate =
      event.usage ||
      (event.result as Record<string, unknown> | undefined)?.usage ||
      (event.step_update as Record<string, unknown> | undefined)?.usage ||
      (event.message as Record<string, unknown> | undefined)?.usage ||
      (event.msg as Record<string, unknown> | undefined)?.usage ||
      (event.msg as Record<string, unknown> | undefined)?.usage_info;
    if (!usageCandidate || typeof usageCandidate !== "object") return undefined;

    const usage = usageCandidate as Record<string, unknown>;
    const inputTokens = this.readUsageNumber(usage, [
      "input_tokens",
      "inputTokens",
      "prompt_tokens",
      "promptTokens",
    ]);
    const cachedInputTokens = this.readUsageNumber(usage, [
      "cached_input_tokens",
      "cachedInputTokens",
      "cache_read_input_tokens",
      "cacheReadInputTokens",
      ...(provider === "antigravity" ? ["cache_read_tokens"] : []),
    ]);
    const outputTokens = this.readUsageNumber(usage, [
      "output_tokens",
      "outputTokens",
      "completion_tokens",
      "completionTokens",
    ]);
    const reasoningOutputTokens = this.readUsageNumber(usage, [
      "reasoning_output_tokens",
      "reasoningOutputTokens",
      "reasoning_tokens",
      "reasoningTokens",
      ...(provider === "antigravity" ? ["thinking_tokens"] : []),
    ]);

    // A missing field can fall back to a step. An explicit zero supersedes it.
    const counts = { inputTokens, cachedInputTokens, outputTokens, reasoningOutputTokens };
    const reported = Object.entries(counts).filter(([, value]) => value !== undefined);
    return reported.length ? Object.fromEntries(reported) : undefined;
  }

  private readUsageNumber(usage: Record<string, unknown>, keys: string[]): number | undefined {
    for (const key of keys) {
      const value = usage[key];
      const parsed = typeof value === "string" && value.trim() ? Number(value) : value;
      if (typeof parsed === "number" && Number.isSafeInteger(parsed) && parsed >= 0) return parsed;
    }
    return undefined;
  }

  private mergeUsage(
    current: Partial<ProviderUsage> | undefined,
    next: Partial<ProviderUsage> | undefined
  ): Partial<ProviderUsage> | undefined {
    if (!next) return current;
    // Keep unreported counts absent until all sources have been reconciled.
    const totals = { ...current };
    for (const key of ["inputTokens", "cachedInputTokens", "outputTokens", "reasoningOutputTokens"] as const) {
      if (next[key] !== undefined) totals[key] = (current?.[key] ?? 0) + next[key];
    }
    return totals;
  }

  private recordUsage(provider: LLMProvider, usage?: Partial<ProviderUsage>): void {
    const current = this.settings.providerUsage[provider] || {
      requests: 0,
      inputTokens: 0,
      cachedInputTokens: 0,
      outputTokens: 0,
      reasoningOutputTokens: 0,
    };
    this.settings.providerUsage[provider] = {
      requests: current.requests + 1,
      inputTokens: current.inputTokens + (usage?.inputTokens || 0),
      cachedInputTokens:
        current.cachedInputTokens + (usage?.cachedInputTokens || 0),
      outputTokens: current.outputTokens + (usage?.outputTokens || 0),
      reasoningOutputTokens:
        current.reasoningOutputTokens + (usage?.reasoningOutputTokens || 0),
      lastUsedAt: Date.now(),
    };
    this.persistSettings?.().catch(() => {
      // Usage accounting should never block the answer.
    });
  }

  private buildCliCommand(
    prompt: string,
    outputFile?: string,
    provider?: LLMProvider,
    preferStdin = false,
    toolPolicy: ToolPolicy = "auto",
    modelOverride?: string,
    diagnosticLog?: string,
    diagnostics?: ChatDiagnosticContext,
    isolateAgy = false,
  ): {
    command: string;
    args: string[];
    env?: Record<string, string>;
    stdin?: string;
  } {
    const model = modelOverride?.trim() || this.settings.model;
    const p = provider ?? this.settings.provider;
    // FAIL-OPEN GUARD: toolPolicy defaults to "auto" (full tools). Any EPHEMERAL surface
    // (popover, inline preview, …) MUST pass a non-"auto" toolPolicy — a call site that
    // omits it silently gets the full tool surface. The predicate is exhaustive over
    // ToolPolicy (v0.41.0) so a newly added value is a compile error here rather than a
    // silent grant: "local-only" is ephemeral too, because the local PDF reader is
    // plugin-executed and hands the CLI agent no native tools or filesystem roots.
    const ephemeral = isEphemeralToolPolicy(toolPolicy); // popover / read-only surface
    // Bind one opaque identity outside model text. Ephemeral surfaces do not
    // inherit a previous foreground request, even with overlapping children.
    const scope = ephemeral ? undefined : diagnostics;
    const launchEnv: Record<string, string> = scope ? {[CHAT_CONTEXT]:JSON.stringify(scope)} : {};
    // Only resolve allowed roots when they'll actually be used (non-ephemeral); the
    // tool-free popover path discards --add-dir, so skip the realpath I/O there.
    // v0.28.0: an image-bearing turn (image parts written by contentToCliText this
    // call) gets the scoped chat_images dir on --add-dir and Read removed from the
    // claude denylist; text-only turns keep the hardened no-Read denylist verbatim.
    const hasImage = this._chatImagePaths.length > 0;
    const imageRunDir = hasImage ? this._chatImageRunDir : null;
    const addDirs = ephemeral ? [] : this.allowedRoots().flatMap((r) => ["--add-dir", r]);
    if (!ephemeral && imageRunDir) addDirs.push("--add-dir", imageRunDir);
    let base: { command: string; args: string[]; env?: Record<string, string>; stdin?: string };
    switch (p) {
      case "antigravity": {
        this.syncAgyMcpConfig();
        // Headless agents otherwise infer a coding task from note-edit prose.
        // Describe the actual chat contract without pretending this instruction
        // removes native tools; permissions and the OS sandbox still enforce scope.
        const chatPolicy =
          "Obsidian chat. Follow the requested format. No shell, scripts, file writes or log/transcript recovery. " +
          (ephemeral
            ? "Only supplied context and attached images. No workspace search, retrieval or network. "
            : "Use supplied evidence first. Read requested files and attached images natively. Use Incurator/fetch MCP only for missing evidence within the knowledge policy. ") +
          "Report gaps without retrying denied tools.\n\n";
        const effort = getLaunchEffort(p, model, this.settings);
        // v0.23.0: NO blanket permission-skip / trust-workspace bypass. agy ignores
        // its own --sandbox (P0), so containment is the OS sandbox (wrapWithOsSandbox).
        base = {
          command: "agy",
          args: [
            "--print-timeout", `${Math.max(30, this.settings.antigravityPrintTimeoutSec || 300)}s`,
            // Keep --sandbox: in headless mode it auto-proceeds without the permission
            // prompt that would otherwise HANG (P0). It does NOT actually contain agy
            // (P0) — the OS sandbox (wrapWithOsSandbox) does. NO blanket skip / trust.
            "--sandbox",
            ...(scope && isolateAgy ? ["--no-server"] : []),
            "--disable-slash-commands",
            "--input-format", "stream-json",
            "--output-format", "stream-json",
            ...(diagnosticLog ? ["--log-file", diagnosticLog] : []),
            ...addDirs, // empty in ephemeral (tool-free popover) mode
            ...(model ? ["--model", model] : []),
            ...(effort ? ["--effort", effort] : []),
          ],
          // One JSON line and EOF carry the entire turn without argv size
          // limits. In this mode agy ignores -p and expects message.content.
          stdin: JSON.stringify({ event: "user", message: { content: chatPolicy + prompt } }) + "\n",
          env: launchEnv,
        };
        break;
      }
      case "claude": {
        const claudeMcpPath = this.syncClaudeMcpConfig(scope);
        // claude has no deny-without-prompt dir sandbox → control via the TOOL SURFACE.
        // Popover: --tools "" (no tools). Sidechat: disable native fs/shell tools, keep
        // only the DB-scoped MCP curator tools (the plugin edit-loop handles vault edits).
        const toolArgs = ephemeral
          ? ["--tools", ""]
          : hasImage
            ? ["--disallowedTools", "Bash", "Write", "Edit", "WebFetch"]
            : ["--disallowedTools", "Bash", "Read", "Write", "Edit", "WebFetch"];
        // claude controls reads via the tool surface + --add-dir (no blanket
        // permission bypass here, so an out-of-add-dir Read would prompt/deny).
        // When Read is enabled for an image turn, confine --add-dir to JUST the
        // scoped image dir instead of the broad allowed roots (vault + Zotero),
        // so the v0.23.0 no-vault-read hardening still holds for image turns.
        const claudeAddDirs =
          !ephemeral && hasImage && imageRunDir
            ? ["--add-dir", imageRunDir]
            : addDirs;
        const effort = getLaunchEffort(p, model, this.settings);
        const claudeEffortArgs = effort ? ["--effort", effort] : [];
        base = {
          command: "claude",
          env: launchEnv,
          args: [
            "--mcp-config", claudeMcpPath,
            "-p", prompt,
            "--model", model,
            ...claudeEffortArgs,
            ...toolArgs,
            ...claudeAddDirs, // image turns: scoped image dir only (Read is enabled)
            "--output-format", "stream-json",
            "--verbose",
            "--include-partial-messages",
          ],
        };
        break;
      }
      case "openai":
      case "deepseek":
      case "ollama": {
        this.syncCodexMcpConfig();

        const extraEnv: Record<string, string> = launchEnv;
        if (provider === "deepseek") {
          extraEnv["OPENAI_API_BASE"] = "https://api.deepseek.com/v1";
          extraEnv["OPENAI_API_KEY"] = this.settings.deepseekApiKey || process.env.DEEPSEEK_API_KEY || "";
        } else if (provider === "ollama") {
          const host = this.settings.ollamaHost || "http://localhost:11434";
          extraEnv["OPENAI_API_BASE"] = `${host.replace(/\/$/, "")}/v1`;
          extraEnv["OPENAI_API_KEY"] = "ollama";
        }

        const effort = getLaunchEffort(p, model, this.settings);
        const codexEffortArgs = effort
          ? ["-c", `model_reasoning_effort=${JSON.stringify(effort)}`]
          : [];
        base = {
          command: "codex",
          args: [
            "--profile", "obsidian",
            "exec",
            "-m", model,
            // The working directory is a cache under the development repo.
            "-c", "project_doc_max_bytes=0",
            // Do not mix the legacy sandbox preset with the native profile.
            // Reject unsupported configuration instead of losing read denials.
            "--strict-config", "--ephemeral",
            "-c", 'approval_policy="never"',
            ...this.codexPermissions(ephemeral, imageRunDir),
            ...(scope ? this.codexChatOverride(launchEnv[CHAT_CONTEXT]) : []),
            "--skip-git-repo-check",
            "--json",
            ...codexEffortArgs,
            ...(outputFile ? ["--output-last-message", outputFile] : []),
            preferStdin ? "-" : prompt,
          ],
          env: extraEnv,
          stdin: preferStdin ? prompt : undefined,
        };
        return base; // Native Codex containment only; never nest the OS wrapper.
      }
      default:
        throw new Error(`Provider "${p}" does not support CLI mode.`);
    }
    try { return this.wrapWithOsSandbox(base, p); }
    catch (error) { this.cleanupChatConfig(base.args); throw error; }
  }

  /**
   * Device-local cache base for plugin CLI byproducts (codex output, generated MCP
   * config, temp images). Lives in the project's gitignored `.cache/` — matching the
   * backend's `<repo>/.cache/vision_render` — NOT under `~/` or the OS temp dir.
   */
  private cliCacheBase(): string {
    const configured = expandPath((this.settings.incuratorRepoPath || "").trim());
    if (configured) return join(configured, ".cache", "cli");
    throw new Error("Incurator CLI cache requires incuratorRepoPath.");
  }

  private cliTempDir(): string {
    const dir = join(this.cliCacheBase(), "tmp");
    if (!existsSync(dir)) mkdirSync(dir, { recursive: true });
    return dir;
  }

  /**
   * Remove a per-call chat image run dir (v0.28.0). Best-effort; called in the
   * CLI/stream finally on success, error, AND abort so no temp image survives a
   * completed send. See PLUGIN_SCHEMA §2.1.3.
   */
  private cleanupChatImageDir(dir: string | null): void {
    if (!dir) return;
    try {
      rmSync(dir, { recursive: true, force: true });
    } catch {
      /* best-effort: a missing dir or racing cleanup is fine */
    }
  }

  /**
   * Sweep crash-leftover chat image dirs on startup (v0.28.0). Uses cliCacheBase()
   * (no mkdir side effect); a missing dir is a no-op.
   *
   * The sweep is PER RUN DIR and age-guarded. `cliCacheBase()` is scoped to the
   * Incurator repo, not to a vault, so a second vault opening in another Obsidian
   * window shares this directory — deleting it wholesale would destroy an
   * in-flight image payload belonging to the other vault mid-send. Only run dirs
   * older than the longest a single CLI turn can legitimately live are removed;
   * anything younger might still be someone's active request (PLUGIN_SCHEMA
   * §2.1.3).
   */
  private sweepStaleChatImages(): void {
    // Generous upper bound on one CLI turn: the longest configurable
    // Antigravity print-timeout, plus slack. A measured turn is ~8-12s, and the
    // per-request `finally` already removes its own dir on success, error, and
    // abort — this sweep only exists for crash leftovers.
    const maxAgeMs = 60 * 60 * 1000;
    // `cliCacheBase()` throws when no repo path is configured; that is a normal
    // state (nothing was ever written), so it must not escape a startup sweep.
    let root: string;
    let entries: string[];
    try {
      root = join(this.cliCacheBase(), "chat_images");
      entries = readdirSync(root);
    } catch {
      return; // no repo path, missing root (the common case), or unreadable
    }
    const now = Date.now();
    for (const entry of entries) {
      const dir = join(root, entry);
      try {
        if (now - statSync(dir).mtimeMs < maxAgeMs) continue;
        rmSync(dir, { recursive: true, force: true });
      } catch {
        /* best-effort per entry: a racing cleanup must not abort the sweep */
      }
    }
  }

  private _cliCwdCreated: string | null = null;
  private _cliCwdResolved = "";
  private getCliCwd(): string {
    const dir = this.cliCacheBase();
    if (this._cliCwdCreated !== dir) {
      // Only stat/mkdir when the resolved path changes (settings edit), not every call.
      if (!existsSync(dir)) mkdirSync(dir, { recursive: true });
      // Return the REAL path: macOS firmlinks /var→/private/var and a repo may sit
      // under a symlink, so the cwd/output-file/sandbox-rule all need the canonical
      // form to agree (otherwise Seatbelt's subpath rule won't match the write).
      try { this._cliCwdResolved = realpathSync(dir); } catch { this._cliCwdResolved = dir; }
      this._cliCwdCreated = dir;
    }
    return this._cliCwdResolved;
  }

  // --- CLI tool-scope sandbox (v0.23.0; SYSTEM_BEHAVIOR §… popover tool scope) ---

  /** Realpath-resolve + dedupe a set of path candidates, dropping empties. */
  private resolveRoots(candidates: string[]): string[] {
    const out: string[] = [];
    // Obsidian supplies literal filesystem names. Trimming a trailing space
    // or expanding "$HOME" can grant writes to a completely different vault.
    for (const p of candidates) {
      if (!p) continue; // SECURITY: drop empty/undefined BEFORE use (never --add-dir "")
      try {
        out.push(realpathSync(p));
      } catch {
        out.push(p); // path may not exist yet; pass the literal (still scoped)
      }
    }
    return Array.from(new Set(out));
  }

  /**
   * Roots the CLI tools may READ/reference (vault + Zotero library + its `storage/`),
   * surfaced to Antigravity/Claude via `--add-dir`. Codex builds separate WRITE
   * grants because its --add-dir is writable. Reads are allowed broadly by the OS sandbox
   * regardless; this is the visibility set, NOT the writable set.
   */
  private allowedRoots(): string[] {
    const z = expandPath((this.settings.zoteroBasePath || "").trim());
    return this.resolveRoots([
      this.vaultRoot,
      z,
      z ? join(z, "storage") : "",
    ]);
  }

  /**
   * Roots the sandboxed CLI may WRITE to: the vault (the agent's editable knowledge
   * space) only. The Zotero library is an EXTERNAL read-only reference — granting it
   * write would let a prompt-injected agent corrupt/delete the user's research data,
   * and it's unnecessary (the agent only reads PDFs). `getCliCwd()` is added by the
   * caller for the CLI's own operational files.
   */
  private sandboxWriteRoots(): string[] {
    return this.resolveRoots([this.vaultRoot]);
  }

  /** The CLI can search hidden files even when the plugin supplies no Knowledge.
   * Enforce the boundary at shell execution on every turn. A unique profile
   * avoids merging unrelated writable roots from an identically named profile. */
  private codexPermissions(ephemeral: boolean, imageRunDir: string | null): string[] {
    const profile = `incurator_${randomUUID()}`;
    const cwd = this.getCliCwd();
    // Codex includes cwd implicitly. Reopen only the current image run under
    // the otherwise private image cache. External PDFs require no write grant.
    const vaults = this.sandboxWriteRoots();
    const roots = imageRunDir ? [...vaults, imageRunDir] : vaults;
    const workspace = roots.map(root => `${JSON.stringify(root)}=true`).join(",");
    const deny = (paths: string[]) => paths.map(path => `${JSON.stringify(path)}="deny"`).join(",");
    // Match both the primary file and sync/atomic variants. Denying the
    // entire .curator tree would also hide real notes and collection indexes.
    const privateFiles = [
      ".curator/sessions.json", ".curator/session-evidence", ".curator/runtime", ".stversions",
      ".curator/.stversions", ".obsidian",
    ];
    // Codex expands workspace-relative globs after prepending the raw root.
    // Escape the literal prefix ourselves or a vault named "[2026]" will
    // silently miss every conflict copy. Keep only the suffix as a glob.
    const literal = (path: string) => path.replace(/[*?[\]{}]/g, "\\$&");
    const patterns = [
      ...vaults.flatMap(vault => [
        join(literal(vault), ".curator", "*sessions*"),
        join(literal(vault), ".obsidian*", "**"),
      ]),
      join(literal(cwd), "codex-output-*"), join(literal(cwd), "agy-*.log"),
    ];
    // A device may choose its own config name or link the plugin elsewhere.
    // Re-resolve both each launch. A narrower workspace grant inside a private
    // directory would reopen it, so reject that overlap before spawning.
    const configDirs = this.resolveRoots(vaults.flatMap(vault => [
      resolvePath(vault, this.obsidianDirs?.configDir ?? ".obsidian"),
      this.obsidianDirs?.pluginDir ? resolvePath(vault, this.obsidianDirs.pluginDir) : "",
    ]));
    for (const dir of configDirs) {
      for (const root of [...roots, cwd]) {
        const path = relative(dir, root);
        if (!isAbsolute(path) && path !== ".." && !path.startsWith(`..${sep}`)) {
          throw new Error("Obsidian configuration overlaps a Codex workspace root.");
        }
      }
    }
    // Nested "." means an exact directory even if its name contains glob
    // syntax. A glob covering the whole cache would block the active run too.
    const privateDirs = new Set([...configDirs, ...this.resolveRoots([
      dirname(cwd), join(cwd, "chat_images"),
      join(homedir(), ".codex"), process.env.CODEX_HOME || "",
    ])]);
    // Keep profile configuration in argv. The CLI and concurrent vaults
    // share the obsidian settings file, so it must never carry turn state.
    const access = ephemeral ? "read" : "write";
    const filesystem = [
      '":root"="read"', "glob_scan_max_depth=6",
      `":workspace_roots"={"."="${access}",${deny(privateFiles)}}`,
      deny(patterns),
      ...Array.from(privateDirs, dir => `${JSON.stringify(dir)}={"."="deny"}`),
    ];
    return [
      "-c", `default_permissions="${profile}"`,
      "-c", `permissions.${profile}.workspace_roots={${workspace}}`,
      "-c", `permissions.${profile}.filesystem={${filesystem.join(",")}}`,
    ];
  }

  private _bwrapPath: string | null | undefined;
  /** In-process PATH lookup for `bwrap` — no subprocess (never blocks the UI). */
  private resolveBwrap(): string {
    if (this._bwrapPath !== undefined) return this._bwrapPath || "";
    this._bwrapPath = null;
    for (const dir of (process.env.PATH || "").split(":")) {
      if (!dir) continue;
      const candidate = join(dir, "bwrap");
      if (existsSync(candidate)) {
        this._bwrapPath = candidate;
        break;
      }
    }
    return this._bwrapPath || "";
  }

  /**
   * OS-sandbox the CLI command. agy MUST be contained this way (its own --sandbox is
   * ineffective); Claude uses it as defense-in-depth. Codex uses native containment
   * and never calls this wrapper. The
   * macOS profile is passed INLINE via `sandbox-exec -p` (no temp file → no
   * multi-vault / concurrent-call collision). Returns the wrapped command, or refuses
   * (throws) when agy can't be sandboxed.
   */
  private wrapWithOsSandbox(
    base: { command: string; args: string[]; env?: Record<string, string>; stdin?: string },
    provider: LLMProvider,
  ): { command: string; args: string[]; env?: Record<string, string>; stdin?: string } {
    // macOS firmlinks `/var`→`/private/var`, so a Seatbelt `(subpath ...)` only matches
    // the REAL resolved path. getCliCwd() and sandboxWriteRoots() already return
    // realpath'd paths; home and the CLI temp dir are resolved here too.
    const realOr = (p: string): string => {
      try { return realpathSync(p); } catch { return p; }
    };
    // Writable set = the vault + the CLI's own operational dir (logs/output files).
    // Zotero is deliberately NOT here (read-only reference; reads are allowed anyway).
    const cwd = this.getCliCwd();
    const roots = [...this.sandboxWriteRoots(), cwd];
    if (base.env?.[CHAT_CONTEXT]) {
      // The Python backend needs just the active vault's machine DB and
      // lifetime locks. Never grant the entire repository or home cache.
      const repo = dirname(dirname(cwd));
      for (const dir of [sessionLockDirectory(), vaultMachineCacheDir(repo, this.vaultRoot),
        join(repo, ".cache", "runtime", "prompt-owners")]) {
        mkdirSync(dir, { recursive:true, mode:0o700 });
        if (!lstatSync(dir).isDirectory()) throw new Error("Linked chat diagnostics directory");
        roots.push(realpathSync(dir));
      }
    }
    // Both CLIs walk up from .cache/cli and inject developer instructions
    // into Obsidian requests. Never mask vault files or symlink targets.
    const repo = dirname(dirname(cwd));
    const developerFiles = repo === realOr(expandPath(this.settings.incuratorRepoPath.trim()))
        && !this.resolveRoots([this.vaultRoot]).includes(repo)
      ? ["AGENTS.md", provider === "claude" ? "CLAUDE.md" : "GEMINI.md"]
          .map(name => join(repo, name))
          .filter(file => lstatSync(file, { throwIfNoEntry: false })?.isFile())
      : [];
    if (provider === "claude" && developerFiles.length) {
      // Claude treats each absolute path as a glob. Quote its metacharacters.
      const claudeMdExcludes = developerFiles.map(file => file.replace(/[*?[\]{}()!+@]/g, "[$&]"));
      base.args.push("--settings", JSON.stringify({ claudeMdExcludes }));
    }
    const plan = buildSandboxPlan({
      platform: process.platform,
      allowedRoots: roots,
      developerFiles,
      home: realOr(homedir()),
      tmpdir: realOr(this.cliTempDir()),
      sandboxExecPath: process.platform === "darwin" ? "/usr/bin/sandbox-exec" : "",
      bwrapPath: process.platform === "linux" ? this.resolveBwrap() : "",
      provider,
    });

    if (plan.unavailable) {
      // agy's own --sandbox is INEFFECTIVE (P0), so without the OS sandbox it has no
      // containment → refuse. Claude retains its tool denylist, so it degrades
      // to that weaker flag-based posture with a warning. Codex never enters
      // this wrapper: its native sandbox remains responsible for tool execution.
      if (provider === "antigravity") {
        throw new Error(
          `Antigravity (agy) cannot be safely sandboxed here, so it is blocked from tool ` +
          `use. ${plan.reason ?? ""} Switch the provider to Claude/Codex/Ollama, or install ` +
          `the sandbox tool.`
        );
      }
      logger.warn(
        `OS sandbox unavailable (${plan.reason ?? process.platform}); ` +
        `${provider} runs under its own flag-based containment only (weaker posture).`
      );
      return base;
    }
    return {
      command: plan.prefix[0],
      args: [...plan.prefix.slice(1), base.command, ...base.args],
      env: base.env,
      stdin: base.stdin,
    };
  }

  private processMcpServer(server: any): any {
    const replaceVars = (str: string) => str.replace(/\{VAULT_ROOT\}/g, this.vaultRoot);
    
    const processedEnv: Record<string, string> = {};
    for (const [k, v] of Object.entries(server.env || {})) {
      if (k === CHAT_CONTEXT) continue;
      processedEnv[k] = typeof v === 'string' ? replaceVars(v) : String(v);
    }

    return {
      command: server.command,
      args: (server.args || []).map((a: string) => replaceVars(a)),
      env: processedEnv,
    };
  }

  private codexChatOverride(context: string): string[] {
    // Strict config rejects a section with only env and no command. Only
    // address an installed server, never enable a tool via a metadata flag.
    let registered = this.settings.mcpServers.some(s => s.enabled && s.name === "incurator" &&
      /(?:^|[\\/])wiki(?:\.exe)?$/i.test(s.command) && s.args?.includes("mcp"));
    if (!registered) {
      const config = join(process.env.CODEX_HOME || join(homedir(), ".codex"), "config.toml");
      if (existsSync(config)) {
        const text = readFileSync(config, "utf8");
        // An inline array (notably args = ["mcp"]) can precede command.
        // Stop at the next table so a sibling's command cannot qualify.
        const block = text.split(/(?=^[ \t]*\[)/m).find(section =>
          /^[ \t]*\[mcp_servers\.(?:"incurator"|'incurator'|incurator)\]/.test(section));
        registered = !!block && /^\s*command\s*=\s*["'](?:[^"'\n]*[\\/])?wiki(?:\.exe)?["']/mi.test(block);
      }
    }
    return registered ? ["-c", `mcp_servers.incurator.env.${CHAT_CONTEXT}=${JSON.stringify(context)}`] : [];
  }

  private cleanupChatConfig(args?: string[]): void {
    if (!args) return;
    const flag = args.indexOf("--mcp-config");
    const path = flag < 0 ? undefined : args[flag + 1];
    if (!path || !/claude_mcp-[0-9a-f-]+\.json$/.test(path) || dirname(path) !== this._cliCwdResolved) return;
    try { rmSync(path, {force:true}); }
    catch { logger.warn("Could not remove a temporary Claude configuration"); }
  }

  private syncClaudeMcpConfig(scope?: ChatDiagnosticContext): string {
    const mcpServers: Record<string, unknown> = {};
    for (const server of this.settings.mcpServers) {
      if (server.enabled) {
        const config = this.processMcpServer(server);
        if (scope && server.name === "incurator" && server.args?.includes("mcp")) {
          config.env[CHAT_CONTEXT] = JSON.stringify(scope);
        }
        mcpServers[server.name] = config;
      }
    }
    const claudeMcpPath = join(this.getCliCwd(), scope ? `claude_mcp-${randomUUID()}.json` : "claude_mcp.json");
    writeFileSync(
      claudeMcpPath,
      JSON.stringify({ mcpServers }, null, 2), {mode:0o600}
    );
    return claudeMcpPath;
  }

  private syncCodexMcpConfig(): void {
    const codexDir = join(homedir(), ".codex");
    if (!existsSync(codexDir)) {
      mkdirSync(codexDir, { recursive: true });
    }
    const tomlPath = join(codexDir, "obsidian.config.toml");
    
    let tomlContent = "";
    for (const rawServer of this.settings.mcpServers) {
      if (!rawServer.enabled) continue;
      const server = this.processMcpServer(rawServer);
      tomlContent += `[mcp_servers.${rawServer.name}]\n`;
      tomlContent += `command = ${JSON.stringify(server.command)}\n`;
      tomlContent += `args = ${JSON.stringify(server.args)}\n`;
      if (server.env && Object.keys(server.env).length > 0) {
        tomlContent += `[mcp_servers.${rawServer.name}.env]\n`;
        for (const [k, v] of Object.entries(server.env)) {
          tomlContent += `${k} = ${JSON.stringify(v)}\n`;
        }
      }
      tomlContent += "\n";
    }
    writeFileSync(tomlPath, tomlContent);
  }

  private syncAgyMcpConfig(): void {
    const geminiDir = join(homedir(), ".gemini");
    mkdirSync(geminiDir, { recursive: true });

    const mcpServers: Record<string, unknown> = {};
    for (const server of this.settings.mcpServers) {
      if (server.enabled) {
        mcpServers[server.name] = this.processMcpServer(server);
      }
    }

    // Auto-inject the built-in fetch MCP server so the headless agy CLI can
    // fetch URLs without needing a shell `curl` permission grant. The script
    // is written to a deterministic path under ~/.gemini/incurator/ and only
    // injected when the user has not configured a server with the same key.
    if (!(INCURATOR_FETCH_MCP_KEY in mcpServers)) {
      const incuratorDir = join(geminiDir, "incurator");
      mkdirSync(incuratorDir, { recursive: true });
      const fetchScriptPath = join(incuratorDir, "fetch_mcp_server.js");
      const existingScript = existsSync(fetchScriptPath) ? readFileSync(fetchScriptPath, "utf-8") : "";
      if (existingScript !== FETCH_MCP_SERVER_SCRIPT) {
        writeFileSync(fetchScriptPath, FETCH_MCP_SERVER_SCRIPT);
      }
      mcpServers[INCURATOR_FETCH_MCP_KEY] = {
        command: "node",
        args: [fetchScriptPath],
      };
    }

    const settingsPath = join(geminiDir, "settings.json");
    const manifestPath = join(geminiDir, "incurator", "managed_mcp_servers.json");
    let previouslyManaged: string[] = [];
    try {
      const parsed = JSON.parse(readFileSync(manifestPath, "utf-8"));
      if (Array.isArray(parsed)) previouslyManaged = parsed.filter((n) => typeof n === "string");
    } catch { /* first run, or unreadable — nothing of ours to prune */ }
    const managedNow = Object.keys(mcpServers);
    const retired = previouslyManaged.filter((name) => !managedNow.includes(name));

    /** Keep what we do not manage, drop what we retired, apply what we have. */
    const reconcile = (current: Record<string, unknown> | undefined) => {
      const next: Record<string, unknown> = { ...(current ?? {}) };
      for (const name of retired) delete next[name];
      Object.assign(next, mcpServers);
      return next;
    };

    let existing: Record<string, unknown> = {};
    try {
      existing = JSON.parse(readFileSync(settingsPath, "utf-8"));
    } catch { /* file missing or malformed — start fresh */ }

    const merged = {
      ...existing,
      admin: {
        ...(existing.admin as Record<string, unknown> | undefined ?? {}),
        mcp: { enabled: true },
      },
      // Reconcile, do NOT replace. This write used to be a wholesale overwrite,
      // which was harmless only while agy ignored this file. It does not: the
      // backend registers the `incurator` server here (and in the two registry
      // paths), and every plugin turn silently deleted it, leaving the model
      // with no vault-search tool at all. Measured on a real session — the
      // assistant fell back to shelling out to `rg`, which `command(wiki)`
      // correctly refused, and the turn produced nothing.
      mcpServers: reconcile(existing.mcpServers as Record<string, unknown> | undefined),
    };

    writeFileSync(settingsPath, `${JSON.stringify(merged, null, 2)}\n`);

    // ...and again where agy ACTUALLY reads its MCP registry.
    //
    // `~/.gemini/settings.json` is not that place. Measured: with the fetch
    // server written there and nowhere else, `agy mcp list` reported "No MCP
    // servers configured" and agy answered "that MCP server and tool are not
    // available in my current environment". Driving `agy mcp add` and diffing
    // the tree shows the CLI writes `~/.gemini/config/mcp_config.json` (and
    // mirrors into `~/.gemini/antigravity/mcp_config.json`); registering there
    // is what made the tool appear in `agy mcp list` and become callable.
    //
    // This was never fetch-specific. The `incurator` server — the whole curator
    // tool surface `command(wiki)` exists to spawn — was registered the same
    // wrong way, so headless agy has never had those tools either.
    // Which names WE put there last time. Needed because neither merging nor
    // replacing is correct on its own:
    //
    //   - replace wholesale -> deletes servers the user added with `agy mcp add`
    //   - merge only        -> a server the user DELETES or disables in the
    //                          plugin is never removed from the file agy reads,
    //                          so it stays registered and callable forever,
    //                          `env` credentials and all
    //
    // The second failure only became reachable when this registry started being
    // written at all: `settings.json` did replace wholesale, but agy never read
    // it, so nothing was live. Recording our own names is what makes the
    // difference expressible -- prune exactly what we registered and no longer
    // have, keep everything else untouched.
    for (const registry of [
      join(geminiDir, "config", "mcp_config.json"),
      join(geminiDir, "antigravity", "mcp_config.json"),
    ]) {
      try {
        mkdirSync(dirname(registry), { recursive: true });
        let current: Record<string, unknown> = {};
        try {
          current = JSON.parse(readFileSync(registry, "utf-8"));
        } catch { /* missing or malformed — start fresh */ }
        writeFileSync(
          registry,
          `${JSON.stringify({
            ...current,
            mcpServers: reconcile(
              current.mcpServers as Record<string, unknown> | undefined
            ),
          }, null, 2)}\n`
        );
      } catch (e) {
        logger.warn(`Could not register MCP servers in ${registry}:`, e);
      }
    }

    try {
      mkdirSync(dirname(manifestPath), { recursive: true });
      writeFileSync(manifestPath, `${JSON.stringify(managedNow, null, 2)}\n`);
    } catch (e) {
      // Losing the manifest costs a future prune, not correctness of this write.
      logger.warn("Could not record which MCP servers Incurator manages:", e);
    }

    syncAgyHeadlessReadPermission(geminiDir);
  }

  private messagesToCliPrompt(messages: LLMMessage[]): string {
    // Reset per-call image state; contentToCliText (below) lazily fills these as
    // it writes image parts to the scoped chat_images dir for this invocation.
    this._chatImageRunDir = null;
    this._chatImagePaths = [];
    return messages
      .map((message) => {
        const content = this.contentToCliText(message.content);
        const label =
          message.role === "system"
            ? "System"
            : message.role === "assistant"
              ? "Assistant"
              : "User";
        return `${label}:\n${content}`;
      })
      .join("\n\n---\n\n")
      // PDF text extraction can embed null bytes (\0) which are valid in JS
      // strings but fatal in C-strings passed to OS execve via spawn().
      // Strip them here — the single funnel for all CLI prompts.
      .replace(/\0/g, "");
  }

  private contentToCliText(content: string | LLMContentPart[]): string {
    if (typeof content === "string") return content;
    return content
      .map((part) => {
        if (part.type === "text") return part.text;
        
        try {
          // v0.28.0: write each image to a per-call chat_images run dir under the
          // (OS-sandbox-covered) CLI cwd and reference it by path, so a vision CLI
          // reads it directly. buildCliCommand scopes Read for image-bearing turns.
          if (!this._chatImageRunDir) {
            this._chatImageRunDir = join(
              this.getCliCwd(),
              "chat_images",
              `${Date.now()}-${Math.random().toString(36).slice(2)}`
            );
            mkdirSync(this._chatImageRunDir, { recursive: true });
          }
          let ext = part.mimeType.split("/")[1] || "png";
          if (ext === "jpeg") ext = "jpg";
          const filepath = join(this._chatImageRunDir, `img_${this._chatImagePaths.length}.${ext}`);
          writeFileSync(filepath, Buffer.from(part.data, "base64"));
          this._chatImagePaths.push(filepath);
          // Mirror the backend describe_image_via_cli phrasing so the vision CLI
          // opens the file (scoped Read enabled for image turns in buildCliCommand).
          return `Read the image file at ${filepath} to see the attached image/crop, then use it to answer.`;
        } catch (e) {
          return `[Attached image ${part.mimeType} omitted from CLI fallback (save failed: ${e instanceof Error ? e.message : String(e)})]`;
        }
      })
      .join("\n");
  }

  private cleanCliOutput(provider: LLMProvider, stdout: string): string {
    const trimmed = stdout.trim();
    if (provider !== "openai") return trimmed;

    const lines = trimmed
      .split(/\r?\n/)
      .filter((line) => {
        const value = line.trim();
        return (
          value.length > 0 &&
          value !== "codex" &&
          value !== "tokens used" &&
          !/^[\d,]+$/.test(value) &&
          !value.startsWith("202")
        );
      });

    return lines.join("\n").trim();
  }

  /**
   * Edit text using the LLM — returns only the modified text.
   */
  async editText(
    originalText: string,
    instruction: string,
    onChunk?: (chunk: StreamChunk) => void
  ): Promise<string> {
    const messages: LLMMessage[] = [
      {
        role: "system",
        content: `You are an expert text editor embedded in Obsidian. The user will give you a piece of text and an editing instruction.

RULES:
- Apply the instruction to the text and return ONLY the modified text.
- Do NOT include any explanation, preamble, or markdown code fences.
- Preserve the original formatting (markdown, indentation) unless the instruction says otherwise.
- If the instruction is unclear, make your best judgment.`,
      },
      {
        role: "user",
        content: `Original text:
\`\`\`
${originalText}
\`\`\`

Instruction: ${instruction}`,
      },
    ];

    if (onChunk && this.settings.streamingEnabled) {
      return this.streamChat(messages, onChunk);
    }
    return this.complete(messages);
  }
}
