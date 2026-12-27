/**
 * Consulting the active workspace's notes at answer time (v0.57.0).
 *
 * The reader's own project notes are the raw material for duty 2 — "remind me
 * what I already wrote". Measured on the reporting vault: 137 markdown files on
 * disk, 36 ingested, and **75 of the gap are research notes inside one
 * workspace**. Duty 2 could not be true while those were invisible.
 *
 * They are deliberately NOT ingested (plan 05 §4.7, user decision).
 * `01_Workspaces` is the Artist Space: project studios holding `curate.yml`,
 * agent scaffolding, and notes bound to one project. Promoting that into a
 * vault-wide DAG mixes project-local working state into shared knowledge, which
 * is the separation the vault topology exists to maintain.
 *
 * So this is a retrieval path, not an ingestion one. Nothing here writes to the
 * DAG, to `state.sqlite`, or to `.curator/`. The index lives in memory for the
 * session and is rebuilt from the files themselves.
 *
 * **Bulk build, never per-call rebuild.** §4.7 rejected an ephemeral vault-wide
 * index precisely because it would copy `upsertPage`'s rebuild-per-call shape,
 * measured elsewhere at 331x the bulk path (26,881 ms against 81 ms for a
 * 673-page document). This builds once per workspace with `upsertDocument` and
 * reuses it until the workspace's files actually change.
 */
import { PdfDocumentIndexService, STOP_WORDS } from "./pdfDocumentIndex";
import { selectNoteWindow } from "./noteWindow";
import { withoutKoreanParticle } from "./questionContext";
import { WORKSPACES_DIR } from "./workspaceScope";
import { INITIAL_EVIDENCE_ITEMS } from "./providerContextFormat";
import type { CuratorContextPack, KnowledgeMode } from "../types";

/** One note available for consultation. */
export interface WorkspaceNote {
  /** Vault-relative path, e.g. `01_Workspaces/Proj/Research Notes/svd.md`. */
  path: string;
  text: string;
  /** Last-modified epoch ms, used to notice edits without re-reading files. */
  mtime: number;
}

export interface WorkspaceNoteHit {
  path: string;
  score: number;
  snippet: string;
  /** One-based source lines for each verbatim portion, before omission markers. */
  lines?: string;
}

/**
 * The subset of the vault this module needs, so the selection rules can be
 * tested without an Obsidian app.
 */
export interface WorkspaceVaultPort {
  /** Vault-relative markdown paths with their mtimes. */
  list(): Array<{ path: string; mtime: number }>;
  read(path: string): Promise<string>;
}

/**
 * Paths inside a workspace that are machinery rather than the reader's notes.
 *
 * `.agents/` is the agent's own scaffolding — plans, relay state, reports.
 * Feeding it back as "notes you wrote" would have the assistant quoting its own
 * bookkeeping at the reader. Measured on the reporting vault: 13 of the
 * workspace's 88 markdown files are under `.agents/`, plus its `CLAUDE.md`.
 */
export function isConsultableNote(relpath: string): boolean {
  const p = relpath.replace(/\\/g, "/");
  if (!p.toLowerCase().endsWith(".md")) return false;
  const parts = p.split("/");
  if (parts.some((seg) => seg === ".agents" || seg === ".obsidian" || seg === ".curator")) {
    return false;
  }
  const name = parts[parts.length - 1];
  // Agent rule files are instructions to a tool, not the reader's thinking.
  if (name === "CLAUDE.md" || name === "AGENTS.md" || name === "GEMINI.md") return false;
  return true;
}

/** Notes belonging to `workspaceRelpath`, machinery excluded. */
export function notesInWorkspace(
  entries: Array<{ path: string; mtime: number }>,
  workspaceRelpath: string
): Array<{ path: string; mtime: number }> {
  if (!workspaceRelpath) return [];
  const prefix = `${workspaceRelpath.replace(/\/+$/, "")}/`;
  return entries.filter((e) => e.path.startsWith(prefix) && isConsultableNote(e.path));
}

/**
 * A cheap fingerprint of the workspace's files.
 *
 * Rebuilding the index costs a read of every note; recomputing this costs
 * nothing beyond the listing the vault already has. Any create, delete, rename,
 * or edit changes it.
 */
export function workspaceSignature(
  entries: Array<{ path: string; mtime: number }>
): string {
  return entries
    .map((e) => `${e.path}:${e.mtime}`)
    .sort()
    .join("|");
}

interface CachedIndex {
  signature: string;
  /** Index page number -> note path. The BM25 service is page-shaped. */
  paths: string[];
  service: PdfDocumentIndexService;
}

const cache = new Map<string, CachedIndex>();

/** Drop a workspace's cached index. Exported for tests and for vault reloads. */
export function forgetWorkspaceIndex(workspaceRelpath: string): void {
  cache.delete(workspaceRelpath);
}

/** How many notes a single consultation may return. */
export const WORKSPACE_NOTE_TOP_K = 4;

/** A name can occur only in other notes' prose. Resolve it against the
 * listing first, including unreadable duplicates, then use cached pages. */
function namedPages(
  entries: Array<{ path: string }>, workspace: string, paths: string[], question: string,
): { pages: number[]; topic: string } {
  if (!/\.md/i.test(question)) return { pages: [], topic: question };
  const names = new Map<string, string | null>();
  const prefix = workspace.normalize("NFC").replace(/\/+$/, "") + "/";
  for (const { path } of entries) {
    const full = path.normalize("NFC");
    const relative = full.slice(prefix.length);
    const basename = full.slice(full.lastIndexOf("/") + 1);
    for (const name of new Set([full, relative, basename])) {
      names.set(name, names.has(name) ? null : path);
    }
  }

  // Links and embeds have their own resolver. Compare whole names including
  // spaces, keeping the longest match before looking up a readable page.
  // Scan and remove references in the same NFC coordinates. Masking
  // ignored links must preserve every subsequent UTF-16 offset.
  const original = question.normalize("NFC");
  const text = original
    .replace(/!?\[\[[^\[\]\n]*\]\]|!?\[[^\[\]\n]*\]\([^\n)]*\)|\b[a-z][\w+.-]{0,31}:\/\/\S+/giu, link => "\n".repeat(link.length))
    .replace(/\\/g, "/");
  const references: Array<{ end: number; name: string; after: number }> = [];
  for (const suffix of text.matchAll(/\.md(?:에서|으로|은|는|이|가|을|를|에|의|과|와|로)?(?=$|[\s,;:!?…'"`”’)]|\.(?![\p{L}\p{N}_]))/giu)) {
    const end = suffix.index! + 3;
    let match = "";
    for (const name of names.keys()) {
      if (name.length <= match.length || !text.endsWith(name, end)) continue;
      const start = end - name.length;
      if (start === 0 || /[\s,;:('"“‘`]/.test(text[start - 1])) match = name;
    }
    if (!match) continue;
    // A legal filename may itself contain ".md ". Defer page lookup
    // until a longer reference has replaced any overlapping shorter ones.
    const start = end - match.length;
    while (references.length && references.at(-1)!.end > start) references.pop();
    // "Other/long title.md" cannot silently resolve to "title.md".
    // A separate quoted name or a new question ends that path context.
    const before = text.slice(references.at(-1)?.end ?? 0, start);
    const quote = /(?:^|\s)(["'`])$/u.exec(before)?.[1];
    if (/\/[^\n/?]*$/u.test(before) && !(quote && quote === text[end])) continue;
    references.push({ end, name: match, after: suffix.index! + suffix[0].length });
  }
  const pages = new Set<number>();
  let topic = "";
  let cursor = 0;
  for (const { name, end, after } of references) {
    const path = names.get(name);
    const page = path ? paths.indexOf(path) : -1;
    if (page < 0) continue;
    pages.add(page);
    topic += original.slice(cursor, end - name.length) + " ";
    cursor = after;
  }
  return { pages: [...pages], topic: (topic + original.slice(cursor)).trim() };
}

// The note window considers a bounded set of words. Keep the final
// question before any lengthy introduction or selected text.
function finalParagraphFirst(query: string): string {
  const split = query.lastIndexOf("\n\n");
  return split < 0 ? query : query.slice(split + 2) + "\n" + query.slice(0, split);
}

function bodyTerms(query: string): string {
  // Preserve the original word as well as the detached Korean stem.
  return query.normalize("NFC").replace(/[\p{L}\p{N}]+/gu, word => {
    const stem = withoutKoreanParticle(word);
    return stem === word ? word : word + " " + stem;
  });
}

/** A table can split the requested labels across rows. Keep the tightest
 * concentration of distinct question words in a single source excerpt.
 * Repeating a label cannot inflate the score. Match on the original text
 * so Unicode normalization never changes the offsets used to cut a quote. */
function nearbyTerms(text: string, question: string, line: string): string {
  if (text.length <= SNIPPET_LIMIT) return "";
  const tokens = /[\p{L}\p{N}\p{M}]{2,}/gu;
  // Fold accents like the index, then recompose Hangul before stripping
  // particles. Common function words cannot outvote an actual BM25 hit.
  const stem = (word: string) => /^[a-zA-Z0-9]+$/.test(word)
    ? word.toLowerCase()
    : withoutKoreanParticle(word.normalize("NFKD").toLowerCase().replace(/[\u0300-\u036f]/g, "").normalize("NFC"));
  // The date can identify a note while matching unrelated log metadata.
  const topic = question.replace(/\d{4}년|\d{1,2}월\s*\d{1,2}일|\d{4}-\d{2}-\d{2}/gu, " ");
  const terms = new Set((topic.match(tokens) ?? []).slice(0, 64).map(stem).filter(word => !STOP_WORDS.has(word)));
  if (terms.size < 3) return "";
  const recent = new Map<string, number>();
  let best = "";
  let score = Math.max(2, new Set((line.match(tokens) ?? []).map(stem).filter(w => terms.has(w))).size);
  for (const match of text.matchAll(tokens)) {
    const term = stem(match[0]);
    if (!terms.has(term)) continue;
    const end = match.index! + match[0].length;
    // Insertion order now gives the oldest last occurrence first.
    recent.delete(term);
    recent.set(term, match.index!);
    let start = end;
    for (const [word, position] of recent) {
      if (end - position > 360) recent.delete(word);
      else { start = position; break; }
    }
    if (recent.size > score || (recent.size === score && end - start < best.length)) {
      score = recent.size;
      best = text.slice(start, end);
    }
  }
  return best;
}

const filenameDate = (path: string) => /\/(\d{4}-\d{2}-\d{2})(?!\d)[^/]*$/.exec(path)?.[1];

/** A dated experiment may rank just below several copies of a popular
 * method. Promote user-requested dates among actual content hits. Otherwise
 * protect the leader and pair a recent run with an undated reference only
 * within a bounded relevance band. Keep retrieval scores unchanged. */
function comparisonOrder<T extends { pageNum: number; score: number }>(
  ranked: T[], paths: string[], question: string,
): T[] {
  if (ranked.length < 2) return ranked;
  const date = (hit: T) => filenameDate(paths[hit.pageNum]);
  const requested = new Set<string>();
  for (const match of question.matchAll(/(?:^|[\s("'“])(?:(\d{4})-(\d{2})-(\d{2})(?!\d)|(?:(\d{4})년\s*)?(\d{1,2})월\s*(\d{1,2})일)/gu)) {
    const year = match[1] ?? match[4];
    const month = (match[2] ?? match[5]).padStart(2, "0");
    const day = (match[3] ?? match[6]).padStart(2, "0");
    requested.add((year ? year + "-" : "") + month + "-" + day);
  }
  if (requested.size) {
    const matches = ranked.filter(hit => {
      const iso = date(hit);
      return iso && (requested.has(iso) || requested.has(iso.slice(5)));
    });
    return [...new Set([...matches, ...ranked])];
  }
  // A requested recent experiment can be outranked by many older reports.
  // Widen only the date slot, never the score band or reference selection.
  const recentRequested = /(?:^|[^\p{L}\p{N}])(?:최근[에의]?|최신의?|latest|recent)(?=$|[^\p{L}\p{N}])/iu.test(question);
  const close = (recentRequested ? ranked : ranked.slice(0, 16)).filter(hit => hit.score >= ranked[0].score / 2);
  const preferred = new Set([ranked[0]]);
  const recent = close.filter(date).sort((a, b) => date(b)!.localeCompare(date(a)!))[0];
  const reference = close.slice(0, 16).find(hit => !date(hit));
  if (recent) preferred.add(recent);
  if (reference) preferred.add(reference);
  return [...new Set([...preferred, ...ranked])];
}

/** Shared method vocabulary can locate a project implementation far from
 * its experiment. Use one paper's original passages, never the surrounding
 * generated descriptions, and never feed this vocabulary back into BM25. */
function focusComparisonPassage(
  pack: CuratorContextPack | null, subject: string, opening: string, candidates: Array<{hit: WorkspaceNoteHit; note: string}>,
): void {
  if (!pack?.ok) return;
  const originals = pack.items?.slice(0, INITIAL_EVIDENCE_ITEMS).filter(item =>
    (item.kind === "source_span" || item.kind === "search_hit") &&
    item.truth_state === "source_supported" && item.freshness_state === "ok" &&
    /^SPAN-[0-9a-f]{8}$/.test(item.record_id) && item.source_span_ids?.length === 1 &&
    item.source_span_ids[0] === item.record_id && item.locator?.source_kind === "vault_pdf" &&
    item.locator.locator_status === "exact" && Number.isSafeInteger(item.locator.source_id) &&
    Number(item.locator.source_id) > 0 && Number.isSafeInteger(item.locator.page_number) &&
    Number(item.locator.page_number) > 0 && item.detail?.trim());
  if (!originals?.length || new Set(originals.map(item => item.locator!.source_id)).size !== 1) return;

  // Require independent matches on both sides. A repeated title term,
  // number or acronym alone cannot steer the excerpt away from the query.
  const tokens = /[\p{L}\p{M}\p{N}]{2,}/gu;
  const stem = (word: string) => withoutKoreanParticle(word.normalize("NFC").toLowerCase());
  const topic = new Set((opening.match(tokens) ?? []).slice(0, 64).map(stem).filter(w => !STOP_WORDS.has(w)));
  const text = originals.map(item => item.detail!.slice(0, 1600)).join(" ");
  const originalWords = new Set((text.match(tokens) ?? []).map(stem));
  const paper = new Set([...originalWords].filter(w =>
    w.length >= 4 && /^\p{L}+$/u.test(w) && !STOP_WORDS.has(w) && !topic.has(w)));
  if (topic.size < 2 || paper.size < 4) return;

  // Count each term once inside a sliding source window. Compare with the
  // existing excerpt so a weak match cannot displace a stronger one.
  // Keep room for both omission markers and preserve original offsets.
  let best: {hit: WorkspaceNoteHit; note: string; start: number; end: number} | undefined;
  let gain = 0;
  let tied = false;
  for (const {hit, note} of candidates) {
    if (note.length <= SNIPPET_LIMIT) continue;
    const baseline = new Set((hit.snippet.match(tokens) ?? []).map(stem).filter(w => topic.has(w) || paper.has(w)));
    // A named operation may appear only once. Keep terms shared by the
    // original excerpt, the question and the paper even if a different
    // passage shares more vocabulary with the paper overall.
    const direct = [...baseline].filter(w => topic.has(w) && originalWords.has(w));
    const recent = new Map<string, number>();
    let subjects = 0;
    for (const match of note.matchAll(tokens)) {
      const word = stem(match[0]);
      if (!topic.has(word) && !paper.has(word)) continue;
      const end = match.index! + match[0].length;
      if (!recent.delete(word) && topic.has(word)) subjects++;
      recent.set(word, match.index!);
      for (const [key, start] of recent) {
        if (end - start <= SNIPPET_LIMIT - 100) break;
        recent.delete(key);
        if (topic.has(key)) subjects--;
      }
      if (subjects < 2 || recent.size - subjects < 4 || recent.size - baseline.size < gain ||
          direct.some(w => !recent.has(w))) continue;
      // Overlapping windows can describe the same observation. A distinct
      // passage with the same evidence gain might reverse its conclusion.
      const start = recent.values().next().value!;
      if (recent.size - baseline.size === gain) {
        if (best && (best.hit !== hit || start >= best.end)) tied = true;
        continue;
      }
      tied = false;
      gain = recent.size - baseline.size;
      best = {hit, note, start, end};
    }
  }
  if (!best || tied) return;
  const sourceRanges: Array<{start: number; end: number}> = [];
  const snippet = selectNoteWindow(best.note, {
    budget: SNIPPET_LIMIT, question: "", selection: best.note.slice(best.start, best.end), sourceRanges,
  });
  // A project may give an operation its own name. Keep adjacent words
  // literally present in both question and excerpt, even when absent
  // from the paper. Check the final window, including its margins.
  const words = (s: string) => s.normalize("NFC").toLowerCase().match(tokens) ?? [];
  // A unit need not be known. Protect quantities actually observed in the
  // original evidence, independent of output length requests elsewhere.
  const before = words(best.hit.snippet), after = words(snippet);
  const retained = new Set(after.map(stem));
  const requested = new Set(words(subject).map(stem));
  if (before.map(stem).some(w => /^\d/u.test(w) && requested.has(w) && !retained.has(w))) return;
  // In a Korean compound the particle attaches to the final noun. Keep
  // the modifier literal so two clauses cannot become a compound.
  const phrases = (terms: string[]) => {
    const pairs = new Set<string>();
    for (let i = 1; i < terms.length; i++) {
      const left = terms[i - 1], right = terms[i];
      if (STOP_WORDS.has(left) || STOP_WORDS.has(right)) continue;
      pairs.add(left + " " + (/\p{Script=Hangul}/u.test(left) ? stem(right) : right));
    }
    return pairs;
  };
  const previous = phrases(before), next = phrases(after);
  for (const pair of phrases(words(opening).slice(0, 64))) {
    if (previous.has(pair) && !next.has(pair)) return;
  }
  best.hit.snippet = snippet;
  best.hit.lines = sourceLines(best.note, sourceRanges);
}

/** Source ranges arrive in document order. Walk newlines only once and
 * count the last included character, so a trailing LF adds no empty line.
 * Searching for the rendered text would mislocate repeated tables. */
function sourceLines(text: string, ranges: Array<{ start: number; end: number }>): string {
  let line = 1;
  let next = text.indexOf("\n");
  const lineAt = (offset: number) => {
    while (next !== -1 && next < offset) {
      line++;
      next = text.indexOf("\n", next + 1);
    }
    return line;
  };
  return ranges.map(({ start, end }) => `${lineAt(start)}-${lineAt(end - 1)}`).join(",");
}

/**
 * Search the active workspace's notes for material bearing on `query`.
 *
 * Returns `[]` when there is no active workspace — a conversation outside a
 * project consults nothing, rather than falling back to the whole vault, which
 * would reintroduce exactly the vault-wide index §4.7 rejected.
 */
export async function searchWorkspaceNotes(
  vault: WorkspaceVaultPort,
  workspaceRelpath: string,
  query: string,
  topK: number = WORKSPACE_NOTE_TOP_K,
  originalQuestion: string = query,
  mode?: KnowledgeMode,
  evidencePending?: Promise<CuratorContextPack | null>,
): Promise<WorkspaceNoteHit[]> {
  if (!workspaceRelpath || !query.trim() || topK < 1) return [];

  const entries = notesInWorkspace(vault.list(), workspaceRelpath);
  if (entries.length === 0) return [];

  const signature = workspaceSignature(entries);
  let cached = cache.get(workspaceRelpath);
  if (!cached || cached.signature !== signature) {
    cached = await buildIndex(vault, workspaceRelpath, entries, signature);
    cache.set(workspaceRelpath, cached);
  }

  const { service, paths } = cached;
  const resolved = namedPages(entries, workspaceRelpath, paths, originalQuestion.trim());
  const named = resolved.pages.slice(0, topK);
  // Only the trailing user question names a file. Keep the preceding
  // selection hint for content search, after the user's own subject.
  const input = query.trim();
  const suffix = originalQuestion.trim();
  const hint = input.endsWith(suffix) ? input.slice(0, input.length - suffix.length).trim() : "";
  const subject = finalParagraphFirst(resolved.topic);
  // Only passage clustering uses the opening question. Keep trailing
  // instructions and later questions available to ranking and fallback.
  const opening = subject.split(/[?？]|[.!。！](?=\s)/, 1)[0];
  const topics = [subject, hint].filter(Boolean);
  const terms = bodyTerms(query);
  const question = finalParagraphFirst(query);
  const compare = mode === "research" || mode === "discovery";
  const body = service.search(workspaceRelpath, terms, {
    topK, priority: named.length || compare ? {
      pages: named,
      snippetQueries: topics.map(bodyTerms),
      rankOthers: compare ? ranked => comparisonOrder(ranked, paths, resolved.topic) : undefined,
      lineTerms: compare && /\p{Script=Hangul}/u.test(terms) ? bodyTerms : undefined,
    } : undefined,
  });
  const hits = named.map(pageNum =>
    body.find(hit => hit.pageNum === pageNum) ?? { pageNum, score: 0, snippet: "", snippetQuery: undefined }
  );
  hits.push(...body.filter(hit => !named.includes(hit.pageNum)).slice(0, topK - named.length));
  const candidates: Array<{hit: WorkspaceNoteHit; note: string}> = [];
  const numeric = /(?:^|[^\p{L}\p{N}\p{M}_])\d+(?![\p{L}\p{N}\p{M}_])/u;
  // A unit can touch its quantity. Require a unit boundary to avoid
  // interpreting a model or dimensional identifier as a measurement.
  const quantity = /(?:^|[^\p{L}\p{N}\p{M}_])\d+(?:[kmcdunµμp]?(?:m|s|g|hz|rad|pa|v|w)|px|개|건|도|회|번|명|장|초|분|시간)(?:에서|으로|은|는|이|가|을|를|에|의|과|와|로)?(?![\p{L}\p{N}\p{M}_])/iu;
  const allowComparison = compare && evidencePending && !numeric.test(subject) && !quantity.test(subject);
  const excerpts = hits
    .map((hit, index) => {
      // A clipped preview ends in synthetic dots. Recover the index's
      // spelling match on the original line instead of anchoring on a
      // possibly unrelated prefix. NFKD offsets cannot index the source.
      const text = service.getPage(workspaceRelpath, hit.pageNum)?.text;
      const focusTerms = hit.snippetQuery ?? terms;
      // Explicit filenames already have their own topic and hint priority.
      const cluster = mode && text && !named.includes(hit.pageNum) ? nearbyTerms(text, opening, hit.snippet) : "";
      let anchor = cluster || hit.snippet;
      let lineStart: number | undefined;
      if (text && anchor.endsWith("...") && !text.includes(anchor)) {
        const prefix = anchor.slice(0, -3);
        anchor = "";
        const fold = (s: string) => s.normalize("NFKD").replace(/[\u0300-\u036f]/g, "");
        const literal = new Set(focusTerms.toLowerCase().match(/[\p{L}\p{N}\p{M}]+/gu));
        const wanted = new Set([...literal].map(fold));
        // Count even blank lines. A repeated term in an earlier heading
        // cannot stand in for the line that matched the ranked preview.
        let lineNumber = 0;
        for (const [line] of text.matchAll(/[^\n]*\n|[^\n]+$/g)) {
          lineNumber++;
          if (!line.trimStart().startsWith(prefix)) continue;
          for (const [word] of line.matchAll(/[\p{L}\p{N}\p{M}]+/gu)) {
            // The window already ranks literal words and skips stop words.
            // Reserve this extra anchor for a spelling it cannot see.
            const lower = word.toLowerCase();
            if (!literal.has(lower) && wanted.has(fold(lower))) {
              anchor = word;
              lineStart = lineNumber;
              break;
            }
          }
          if (anchor) break;
        }
      }
      // Protect a numerical cluster from losing its result or table header
      // to a remote word. In prose, the opening may name two distant terms.
      // Digits inside an identifier do not establish a measurement.
      const measured = numeric.test(cluster);
      const focus = cluster ? (measured ? "" : opening) : undefined;
      const sourceRanges: Array<{ start: number; end: number }> = [];
      const snippet = text ? selectNoteWindow(text, {
        budget: SNIPPET_LIMIT, question: focus ?? (hit.snippetQuery ? topics.join("\n") : question),
        selection: anchor, lineStart, sourceRanges,
      }) : hit.snippet;
      const excerpt = {
        path: paths[hit.pageNum] ?? "",
        score: hit.score,
        snippet,
        lines: text && sourceLines(text, sourceRanges),
      };
      // Keep the first ordinary result, named files and dated runs intact.
      // Retain the exact snapshot used for the original excerpt.
      if (allowComparison && index > named.length && text && !filenameDate(excerpt.path)) {
        candidates.push({hit: excerpt, note: text});
      }
      return excerpt;
    })
    .filter((hit) => hit.path);
  if (candidates.length && evidencePending) focusComparisonPassage(await evidencePending, subject, opening, candidates);
  return excerpts;
}

async function buildIndex(
  vault: WorkspaceVaultPort,
  workspaceRelpath: string,
  entries: Array<{ path: string; mtime: number }>,
  signature: string
): Promise<CachedIndex> {
  const paths: string[] = [];
  const pages = [];
  for (const entry of entries) {
    const text = await vault.read(entry.path).catch(() => "");
    if (!text.trim()) continue;
    // The BM25 service indexes "pages"; a note is one page and its index is its
    // page number. Reusing it means one measured-fast implementation rather
    // than a second scorer to keep correct.
    paths.push(entry.path);
    pages.push({ pageNum: paths.length - 1, text });
  }
  const service = new PdfDocumentIndexService();
  // Bulk build — the 81 ms path, not the 26,881 ms per-page loop.
  service.upsertDocument(workspaceRelpath, pages);
  return { signature, paths, service };
}

/** Characters of each note included in the block. */
const SNIPPET_LIMIT = 1200;

/**
 * Render consulted notes as a context block.
 *
 * The note tells the model these are the reader's OWN words, because that
 * changes what a correct answer looks like: quoting the reader back to
 * themselves is duty 2 working, and presenting their draft thinking as
 * established fact is not.
 */
export function buildWorkspaceNotesBlock(hits: WorkspaceNoteHit[]): string {
  if (hits.length === 0) return "";
  const body = hits
    .map((hit) => {
      const text = hit.snippet.length > SNIPPET_LIMIT
        ? `${hit.snippet.slice(0, SNIPPET_LIMIT)}…`
        : hit.snippet;
      const location = hit.lines ? ` lines="${escapeAttribute(hit.lines)}"` : "";
      return `<note path="${escapeAttribute(hit.path)}"${location}>\n${text}\n</note>`;
    })
    .join("\n");
  return (
    `<workspace_notes note="Attribute their working notes to the reader. Drafts are not established fact.">\n${body}\n</workspace_notes>`
  );
}

function escapeAttribute(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/"/g, "&quot;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

/** Re-exported so callers do not need a second import for the folder name. */
export { WORKSPACES_DIR };
