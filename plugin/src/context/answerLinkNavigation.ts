export type AnswerLinkTarget =
  | { kind: "page"; pageNum: number; pageKind: "physical" | "printed" }
  | { kind: "section"; sectionNumber: string }
  | { kind: "vault"; linkpath: string };

const PAGE_PATTERNS = [
  { re: /(?:^|[#?&])page=(\d{1,5})(?:$|[&#])/i, pageKind: "physical" as const },
  { re: /\b(?:p|pp|page)\.?\s*(\d{1,5})\b/i, pageKind: "printed" as const },
];

const SECTION_PATTERNS = [
  /(?:^|[#?&])section=([A-Z]?\d+(?:\.\d+)*)(?:$|[&#])/i,
  /\b(?:section|sec)\.?\s*([A-Z]?\d+(?:\.\d+)*)\b/i,
  /§\s*([A-Z]?\d+(?:\.\d+)*)/i,
];

const VAULT_BLOCK_LINK_RE = /^([^#\n]+)#\^([A-Za-z0-9_-]+)$/;
const VAULT_BLOCK_LABEL_RE = /^(.+?)\s*>\s*\^([A-Za-z0-9_-]+)$/;

/** Obsidian splits table cells before parsing [[target|label]]. Escape only
 * the alias delimiter in display Markdown. Keep the stored text and native
 * handling of link targets, headings, code and formulas intact. */
export function escapeTableWikilinkAliases(source: string): string {
  if (!source.includes("[[") || !source.includes("|")) return source;
  const lines = source.split("\n");
  let fence = "";
  let tablePrefix: string | null = null;
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const prefix = /^(?: {0,3}>[ \t]?)+/.exec(line)?.[0] ?? "";
    const body = line.slice(prefix.length);
    const marker = /^ {0,3}(`{3,}|~{3,}|\$\$)/.exec(body)?.[1];
    if (fence) {
      if (marker?.startsWith(fence) && body.trim() === marker) fence = "";
      continue;
    }
    if (marker && (marker !== "$$" || body.trim() === "$$")) {
      fence = marker;
      tablePrefix = null;
      continue;
    }
    // An indented code block or a new list, heading or quote ends a table
    // even when the next line itself contains a wikilink with an alias.
    if (!body.includes("|") || /^(?: {4}| {0,3}\t| {0,3}(?:#{1,6}|[-+*]|\d+[.)])\s)/.test(body)) {
      tablePrefix = null;
      continue;
    }
    // Include the header, even when the optional outer pipes are absent.
    if (tablePrefix !== prefix) {
      tablePrefix = null;
      const next = lines[i + 1];
      if (!next?.startsWith(prefix)) continue;
      const divider = next.slice(prefix.length).trim();
      if (!divider?.includes("|") || !divider.replace(/^\||\|$/g, "")
        .split("|").every(cell => /^:?-+:?$/.test(cell.trim()))) continue;
      tablePrefix = prefix;
    }
    if (!line.includes("[[")) continue;
    lines[i] = line.replace(
      /(`+).*?\1|\$\$.*?\$\$|\$[^$]*\$|(?<!\\)\[\[([^\[\]|\\]+)\|([^\[\]|]+)\]\]/g,
      (whole, _code, target, alias) => target ? `[[${target}\\|${alias}]]` : whole,
    );
  }
  return lines.join("\n");
}

export function parseAnswerLinkTarget(
  hrefOrText: string | null | undefined,
  fallbackText = "",
  markdownNote = false
): AnswerLinkTarget | null {
  // Both a note heading and an alias can resemble a PDF page or section.
  // Explicit block links are the only custom navigation for a visible note.
  if (markdownNote) return parseVaultBlockTarget(hrefOrText || "");
  const candidates = [hrefOrText || "", fallbackText || ""].filter(Boolean);
  for (const value of candidates) {
    for (const pattern of PAGE_PATTERNS) {
      const match = pattern.re.exec(value);
      const pageNum = match ? Number(match[1]) : NaN;
      if (Number.isFinite(pageNum) && pageNum > 0) {
        return { kind: "page", pageNum, pageKind: pattern.pageKind };
      }
    }
    for (const pattern of SECTION_PATTERNS) {
      const match = pattern.exec(value);
      if (match?.[1]) {
        return { kind: "section", sectionNumber: match[1].toUpperCase() };
      }
    }
    const vaultTarget = parseVaultBlockTarget(value);
    if (vaultTarget) return vaultTarget;
  }
  return null;
}

function parseVaultBlockTarget(value: string): AnswerLinkTarget | null {
  const decoded = decodeHref(value).trim();
  if (!decoded || /^[a-z][a-z0-9+.-]*:/i.test(decoded)) return null;

  const direct = VAULT_BLOCK_LINK_RE.exec(decoded);
  if (direct?.[1] && direct[2]) {
    const note = direct[1].trim();
    if (note) return { kind: "vault", linkpath: `${note}#^${direct[2]}` };
  }

  const label = VAULT_BLOCK_LABEL_RE.exec(decoded);
  if (label?.[1] && label[2]) {
    const note = label[1].trim();
    if (note && !note.includes("://")) {
      return { kind: "vault", linkpath: `${note}#^${label[2]}` };
    }
  }

  return null;
}

function decodeHref(value: string): string {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}
