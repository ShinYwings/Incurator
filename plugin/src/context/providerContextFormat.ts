/**
 * Pure formatting helpers for the LLM provider-context block.
 *
 * Extracted from chatSidebar so they can be unit-tested and reused without a
 * sidebar instance. All functions here are stateless — they take their data
 * (and the few needed settings) explicitly and return strings.
 */
import type {
  CuratorContextItem,
  CuratorContextPack,
  CuratorQueryResult,
  PdfOutlineItem,
  PdfRagHit,
  PdfWindowPage,
} from "../types";
import type { IncuratorHit } from "../agent/incuratorClient";

export function truncateForProviderContext(text: string, maxLength: number): string {
  if (text.length <= maxLength) return text;
  return `${text.slice(0, maxLength)}\n[...truncated]`;
}

export function escapeAttribute(value: string): string {
  return value.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
}

export function formatPdfWindow(
  pages: PdfWindowPage[],
  project?: (page: PdfWindowPage, excerpt: string) => string
): string {
  return pages
    .map((page) => {
      // Reuse a span only after the original cut. Removing a prefix before
      // clipping would expose an extra page tail and lose its clipping marker.
      const text = truncateForProviderContext(page.text, 3000);
      return `### Page ${page.pageNum}\n${project ? project(page, text) : text}`;
    })
    .join("\n\n");
}

/** Outline entries one prompt can carry. */
const OUTLINE_LIMIT = 80;

/**
 * Render a document outline, windowed around where the reader actually is.
 *
 * Taking the first 80 entries is invisible on a paper, which never has 80. On a
 * 600-page book it hands a reader sitting on page 400 the table of contents for
 * pages 1-100 — the part of the book they are not in — so every structural
 * question they ask is answered from front matter.
 *
 * When the outline overflows and the current page is known, the top-level
 * entries are kept in full (they are the book's shape, and there are few of
 * them) and the remaining budget is spent on the entries nearest the reader.
 * Order is preserved throughout, because an outline read out of order is worse
 * than a short one.
 */
export function formatOutline(
  outline: PdfOutlineItem[],
  currentPage?: number
): string {
  let shown = outline;
  if (outline.length > OUTLINE_LIMIT && currentPage && currentPage > 0) {
    const topLevel = outline.filter((i) => (i.level ?? 0) <= 0);
    const keep = new Set<PdfOutlineItem>(topLevel.slice(0, OUTLINE_LIMIT));
    const rest = outline
      .filter((i) => !keep.has(i))
      .map((i, idx) => ({ i, idx, d: Math.abs((i.pageNum ?? 0) - currentPage) }))
      .sort((a, b) => a.d - b.d)
      .slice(0, OUTLINE_LIMIT - keep.size);
    for (const r of rest) keep.add(r.i);
    shown = outline.filter((i) => keep.has(i));
  }
  return shown
    .slice(0, OUTLINE_LIMIT)
    .map((item) => {
      const indent = "  ".repeat(Math.max(0, item.level));
      const page = item.pageNum ? ` p.${item.pageNum}` : "";
      return `${indent}- ${item.title}${page}`;
    })
    .join("\n");
}

export function formatRagHits(hits: PdfRagHit[], topK: number): string {
  return hits
    .slice(0, topK)
    .map((hit) => {
      const section = hit.sectionTitle ? ` (${hit.sectionTitle})` : "";
      return `- p.${hit.pageNum}${section} score=${hit.score}: ${truncateForProviderContext(hit.snippet, 700)}`;
    })
    .join("\n");
}

export function formatIncuratorHits(hits: IncuratorHit[]): string {
  return hits
    .map((hit) => {
      const where = [hit.path, hit.pageNum ? `p.${hit.pageNum}` : ""]
        .filter(Boolean)
        .join(" ");
      const label = hit.title || where || "hit";
      const score = typeof hit.score === "number" ? ` score=${hit.score}` : "";
      return `- ${label}${where && label !== where ? ` (${where})` : ""}${score}: ${truncateForProviderContext(hit.snippet, 700)}`;
    })
    .join("\n");
}

const VAULT_LOCATOR_KINDS = new Set(["vault_markdown", "vault_pdf", "promoted_wiki"]);
const USABLE_LOCATOR_STATUSES = new Set(["exact", "fallback_file"]);

function locatorString(locator: Record<string, unknown>, key: string): string {
  return typeof locator[key] === "string" ? locator[key].trim() : "";
}

function safeVaultRelpath(value: string): string | null {
  if (
    !value ||
    value.startsWith("/") ||
    value.includes("\\") ||
    value.includes("\n") ||
    value.includes("\r") ||
    value.includes("[") ||
    value.includes("]") ||
    value.includes("|") ||
    value.includes("#") ||
    /^[a-z]:/i.test(value) ||
    /^[a-z][a-z0-9+.-]*:\/\//i.test(value) ||
    value.split("/").some((part) => part === "..")
  ) {
    return null;
  }
  const wikilinkPath = value.replace(/\.md$/i, "");
  return wikilinkPath && !wikilinkPath.endsWith("/") ? wikilinkPath : null;
}

/**
 * Convert a confirmed ContextService vault locator into an exact Obsidian
 * wikilink target. Ambiguous, external, and unsafe locators fail closed.
 */
export function formatVaultLocatorWikilink(
  locator: Record<string, unknown> | null | undefined
): string | null {
  if (!locator) return null;
  const sourceKind = locatorString(locator, "source_kind");
  const locatorStatus = locatorString(locator, "locator_status");
  if (!VAULT_LOCATOR_KINDS.has(sourceKind) || !USABLE_LOCATOR_STATUSES.has(locatorStatus)) {
    return null;
  }
  if (locatorString(locator, "external_uri")) return null;

  const rawRelpath = locatorString(locator, "relpath");
  if (
    (sourceKind === "vault_pdf" && !/\.pdf$/i.test(rawRelpath)) ||
    (sourceKind !== "vault_pdf" && !/\.md$/i.test(rawRelpath))
  ) {
    return null;
  }
  const relpath = safeVaultRelpath(rawRelpath);
  if (!relpath) return null;
  if (locatorStatus === "fallback_file") return `[[${relpath}]]`;

  if (sourceKind === "vault_pdf") {
    const page = locator.page_number;
    const anchor = typeof page === "number" && Number.isInteger(page) && page > 0
      ? `#page=${page}`
      : "";
    return `[[${relpath}${anchor}]]`;
  }

  const blockId = locatorString(locator, "block_id").replace(/^\^/, "");
  if (blockId && /^[A-Za-z0-9-]+$/.test(blockId)) {
    return `[[${relpath}#^${blockId}]]`;
  }
  const heading = locatorString(locator, "heading").replace(/^#/, "");
  const safeHeading = heading && !/[\r\n[\]|]/.test(heading) ? heading : "";
  return `[[${relpath}${safeHeading ? `#${safeHeading}` : ""}]]`;
}

// A derived item can carry a representative locator. Attribute only an
// original whose own ID, source state and exact PDF page agree.
function zoteroPdfExcerpt(item: CuratorContextItem): string | null {
  const loc = item.locator;
  if ((item.kind !== "source_span" && item.kind !== "search_hit") ||
      !/^SPAN-[0-9a-f]{8}$/.test(item.record_id) || item.source_span_ids?.length !== 1 ||
      item.source_span_ids[0] !== item.record_id || item.truth_state !== "source_supported" ||
      item.freshness_state !== "ok" || !item.detail?.trim() ||
      loc?.source_kind !== "vault_pdf" || loc.locator_status !== "exact") return null;
  const {source_id, page_number, external_uri, relpath} = loc;
  if (typeof source_id !== "number" || !Number.isSafeInteger(source_id) || source_id <= 0 ||
      typeof page_number !== "number" || !Number.isSafeInteger(page_number) || page_number <= 0 ||
      typeof external_uri !== "string" || typeof relpath !== "string") return null;

  // The URI authenticates the reference type only. The stub can be
  // renamed, so its leaf identifies the reference, never a formal title.
  const key = /^zotero:\/\/open-pdf\/library\/items\/([A-Z0-9]{8})$/.exec(external_uri)?.[1];
  if (!key || !relpath.startsWith("04_Resources/") || !/\.md$/i.test(relpath) ||
      /[\p{C}\p{Zl}\p{Zp}<>`?:]/u.test(relpath) ||
      relpath.split("/").some(part => !part.trim() || part.startsWith("."))) return null;
  const label = safeVaultRelpath(relpath)?.split("/").pop()?.trim();
  if (!label || label.includes(key)) return null;
  return `pdf_excerpt: reference_label="${escapeAttribute(label)}" indexed_page_number=${page_number}`;
}

export function formatCuratorQueryResult(result: CuratorQueryResult, query: string): string {
  const trace = result.trace;
  const attrs = [
    `query="${escapeAttribute(query.slice(0, 120))}"`,
    result.input_language ? `input_language="${escapeAttribute(result.input_language)}"` : null,
    result.english_query ? `english_query="${escapeAttribute(result.english_query.slice(0, 120))}"` : null,
    result.route ? `route="${escapeAttribute(result.route)}"` : null,
    result.trace_id ? `trace="${escapeAttribute(result.trace_id)}"` : null,
  ].filter(Boolean).join(" ");
  let text = `<incurator_query_trace ${attrs}>\n`;
  if (trace) {
    const concepts = trace.matched_concepts.slice(0, 5).join(", ") || "none";
    const sources = trace.source_paths.slice(0, 3).join(", ") || "none";
    text += `concepts=${concepts}; sources=${sources}; latency_ms=${trace.latency_ms}; l3_complete=${trace.l3_complete}`;
  } else {
    text += "No backend evidence pack was returned.";
  }
  text += `\n</incurator_query_trace>`;
  return text;
}

function formatEvidenceDetail(item: CuratorContextItem, detail: string): string {
  if (detail.length <= 1600) return detail;
  // retrieval/evidence.py appends a distant equation to its own L1 passage.
  // Check the complete excerpt before the ordinary cut. Python bounds count
  // code points, each of which can occupy two UTF-16 units in this string.
  if ((item.kind === "source_span" || item.kind === "search_hit") &&
      /^SPAN-\S+$/.test(item.record_id) &&
      item.source_span_ids?.length === 1 && item.source_span_ids[0] === item.record_id &&
      detail.length <= 2 * (1200 + 900) + 3) {
    // The equation itself may contain another line with just an ellipsis.
    const tail = /\n…\n((\${1,2})(?:\\.|(?!\n[ \t]*\r?\n)[^\\$])+\2)$/u.exec(detail);
    if (tail && tail.index > 0 && [...detail.slice(0, tail.index)].length <= 1200 &&
        [...tail[1]].length <= 900) return detail;
  }
  return truncateForProviderContext(detail, 1600);
}

// A failed fetch can contain private diagnostics. Share only its outcome.
export const KNOWLEDGE_UNAVAILABLE =
  "<incurator_lookup_status>Automatic Knowledge lookup unavailable for this answer. " +
  "Matching notes may still exist. Cite only supplied or independently verified sources.</incurator_lookup_status>";

// Only fixed grounding guidance belongs in the prompt. Runtime diagnostics
// (for example a private exception path) stay on the original trace.
const GROUNDING_WARNINGS = new Set([
  "Note reference unavailable or ambiguous. Specify its registered path and heading.",
  "No exact indexed expression found. Other results are related evidence only.",
  "No complete indexed passage matches the requested reference.",
  "Matching notation occurs in multiple sources. Keep their definitions separate.",
  "no synthesis or community reports; falling back to search",
  "no retrieval: not a knowledge question",
  "no primary source passage in selected evidence",
  "Discovery: exploration unavailable, using local retrieval",
]);

// Share the initial ceiling with the CLI request. Older builds can return
// more items and a smaller provider window can still fit fewer.
export const INITIAL_EVIDENCE_ITEMS = 12;

export function formatCuratorContextPack(pack: CuratorContextPack, query: string): string {
  const {status, text} = prepareCuratorContextPack(pack, query);
  return [status, text].filter(Boolean).join("\n");
}

export function prepareCuratorContextPack(pack: CuratorContextPack, query: string) {
  const warnings = pack.warnings ?? [];
  const status = warnings.some(w => w.startsWith("search unavailable:")) ? KNOWLEDGE_UNAVAILABLE
    : warnings.some(w => w.startsWith("vector_failed:"))
      ? "<incurator_lookup_status>Vector search failed. Other supplied evidence may still be used.</incurator_lookup_status>"
      : "";

  const snapshotId = typeof pack.snapshot?.snapshot_id === "string" ? pack.snapshot.snapshot_id : "";
  const budgetUsed = typeof pack.budget?.used_tokens === "number" ? pack.budget.used_tokens : undefined;
  const budgetLimit = typeof pack.budget?.limit_tokens === "number" ? pack.budget.limit_tokens : undefined;
  const attrs = [
    `query="${escapeAttribute(query.slice(0, 120))}"`,
    pack.route ? `route="${escapeAttribute(pack.route)}"` : null,
    pack.trace_id ? `trace="${escapeAttribute(pack.trace_id)}"` : null,
    pack.pack_id ? `pack="${escapeAttribute(pack.pack_id)}"` : null,
    snapshotId ? `snapshot="${escapeAttribute(snapshotId)}"` : null,
    budgetUsed !== undefined && budgetLimit !== undefined
      ? `budget="${budgetUsed}/${budgetLimit}"`
      : null,
  ].filter(Boolean).join(" ");

  const lines: string[] = [`<incurator_evidence_pack ${attrs}>`];

  // The persona and the lens are rendered INTO the prompt, not merely carried on
  // the response object. v0.75.0 added both to the backend pack and stopped
  // there, so the claim that "the assistant knows the voice the vault was set up
  // for" was false: this formatter is the only thing the model ever sees, and it
  // read neither. Backend tests asserting the dict shape could not catch that.
  const persona = pack.persona;
  if (persona && (persona.text || persona.output_intent)) {
    const bits = [
      persona.text,
      persona.verification_philosophy
        ? `Verification: ${persona.verification_philosophy}.`
        : "",
      persona.output_intent ? `Write for a ${persona.output_intent}.` : "",
    ].filter(Boolean);
    lines.push(`vault_persona: ${bits.join(" ")}`);
  }

  const policy = pack.policy;
  if (policy) {
    const filters = policy.applied_filters ?? [];
    if (filters.length === 0) {
      // Say "nothing narrowed" outright. Saying nothing would leave the model to
      // infer it from the evidence, which is the ambiguity this release removes.
      lines.push(
        `curation_lens: workspace ${policy.workspace_id || "default"} — no filters applied; ` +
        `the evidence below was not narrowed`
      );
    } else {
      const rendered = filters
        .map((f) => `${f.filter}=${Array.isArray(f.value) ? f.value.join(", ") : String(f.value)}`)
        .join("; ");
      lines.push(
        `curation_lens: workspace ${policy.workspace_id || "default"} — ${rendered}`
      );
      if (policy.excluded?.length) {
        lines.push(`lens_excluded: ${policy.excluded.join(", ")}`);
      }
    }
    // Distinctions the user recorded as ones the vault must not collapse. They
    // sit under `declared` because the answering path does not enforce them, so
    // the model is told what was asked for without being told it was applied.
    const avoid = (policy.declared as { avoid_merges?: string[] } | undefined)?.avoid_merges;
    if (avoid?.length) {
      lines.push(`keep_distinct (requested, not enforced): ${avoid.join(" | ")}`);
    }
  }

  const items = pack.items ?? [];
  const total = items.length;
  // Capture item boundaries here. Markdown inside an excerpt can itself
  // contain headings or tags and cannot safely be parsed back into items.
  const boundaries = [lines.length];
  for (const item of items.slice(0, INITIAL_EVIDENCE_ITEMS)) {
    const label = [item.kind, item.record_id].filter(Boolean).join(" ");
    const summary = item.summary || item.title || item.claim || label;
    const detail = item.detail || "";
    lines.push(`### ${summary}`);
    if (label) lines.push(`id: ${label}`);
    // A resolved source link does not validate a compiled claim or its formula.
    const states = [
      item.truth_state && `truth=${item.truth_state}`,
      item.freshness_state && `freshness=${item.freshness_state}`,
      item.support_state && `support=${item.support_state}`,
      item.formula_state && `formula=${item.formula_state}`,
    ].filter(Boolean);
    if (states.length) lines.push(`state: ${states.join(" ")}`);
    if (item.source_span_ids?.length) {
      const spans = item.source_span_ids;
      const more = spans.length > 8 ? ` (+${spans.length - 8} more)` : "";
      lines.push(`source_spans: ${spans.slice(0, 8).join(", ")}${more}`);
    }
    const vaultLinkTarget = formatVaultLocatorWikilink(item.locator);
    if (vaultLinkTarget) {
      lines.push(`vault_link_target: ${vaultLinkTarget}`);
    } else {
      const excerpt = zoteroPdfExcerpt(item);
      if (excerpt) lines.push(excerpt);
    }
    if (item.expansion_handle || item.verification_handle) {
      lines.push(
        `handles: expansion=${item.expansion_handle || "none"} verification=${item.verification_handle || "none"}`
      );
    }
    if (detail) lines.push(formatEvidenceDetail(item, detail));
    boundaries.push(lines.length);
  }
  const footer: string[] = [];
  if (pack.next?.length) footer.push(`omitted_expansion_handles: ${pack.next.length}`);
  const guidance = warnings.filter(w => GROUNDING_WARNINGS.has(w));
  if (guidance.length) footer.push(`warnings: ${guidance.join("; ")}`);
  footer.push("</incurator_evidence_pack>");

  const fit = (room: number): string => {
    if (status && !total && !guidance.length) return "";
    for (let count = boundaries.length - 1; count >= 0; count--) {
      const excerpt = lines.slice(0, boundaries[count]);
      if (total > count) {
        excerpt.push(`prompt_coverage: partial (${count}/${total})`, `omitted_pack_items: ${total - count}`);
      }
      const text = excerpt.concat(footer).join("\n");
      if (text.length <= room) return text;
    }
    return "";
  };
  return {status, text: fit(Infinity), fit};
}
