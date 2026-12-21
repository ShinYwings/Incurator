import type { ContextRef, OpenTabContext } from "../types";

type Source = OpenTabContext | ContextRef;

// Scope belongs to the document. "Entire conversation", a technical term
// like "전체 손실", and a question about how to summarize are ordinary Q&A.
function requestsDocument(q: string, named: boolean): boolean {
  if (/\b(?:pdf|do not|don't|explain how|how (?:to|do|can|should|would)|best way to)\b/.test(q)
    || /\b(?:not|without|skip)\s+(?:\w+\s+){0,3}(?:whole|entire|full)\b/.test(q)
    || /말고|하지\s*마|해야\s*하는\s*경우|방법을?\s*알려|(?:하는|읽는)\s*(?:방법|법)/.test(q)
    || /전체(?:가|는)?\s*아니|(?:분석|검토|요약|정리|전체)(?:은|는|이|가|도)?\s*필요(?:가)?\s*없/.test(q)
    || /(?:읽|보|하)지\s*않|(?:을|할|볼)\s*필요(?:가)?\s*없/.test(q)) return false;
  if (!/\b(?:read|analy[sz]e|analysis|review|summari[sz]e|summary|overview|check|scan|compare|find|search|explain)\b|읽|분석|요약|정리|검토|확인|찾아|비교|설명|점검/.test(q)) return false;
  if (named && /(?:\.md(?:를|을)?\s*(?:전체|전부|전반|요약|분석)|\b(?:entire|whole|full|review|summari[sz]e|analy[sz]e) [^\s]+\.md\b|\.md in full)/.test(q)) return true;
  return /(?:노트|문서|파일|마크다운|\bmd)(?:들)?(?:을|를)?\s*(?:내용\s*)?(?:전체|전부|전반|통째|처음부터\s*끝까지)/.test(q)
    || /(?:모든|전체|전부)\s*(?:열린|첨부한|고정한)?\s*(?:마크다운|md)?\s*(?:파일|노트|문서)/.test(q)
    || /(?:노트|문서|파일)의?\s*(?:모든|전체)\s*내용/.test(q)
    || /(?:노트|문서|파일)[을를]?\s*요약(?:해\s*(?:줘|주세요))?[.!?]*$/.test(q)
    || /\b(?:whole|entire|full|all|both)\s+(?:(?:of|this|the|my|these|current|active|open|attached|pinned|markdown|md)\s+)*(?:notes?|files?|documents?|markdown|md)\b/.test(q)
    || /\b(?:note|file|document)\s+(?:in full|as a whole|from start to finish|in its entirety)\b/.test(q)
    || /\b(?:summari[sz]e|review|analy[sz]e) (?:this|the|my) (?:current |attached |pinned )?(?:markdown )?(?:note|file|document)[.!?]*$/.test(q);
}

// Continue needs the same intent check even if the original tab is gone.
function requestScope(question: string) {
  // Scope and verbs must come from outside quotes. Use an opaque
  // filename for intent and keep the original path only for matching.
  const raw = question.toLowerCase()
    .replace(/(\x60{3}|~~~)[\s\S]*?(?:\1|$)/g, " ")
    .replace(/\[\[([^\]\n]+\.md)\]\]/g, '"$1"');
  const quoted = /["'“‘\x60][^"'”’\x60\n]+["'”’\x60]/g;
  const q = raw.replace(quoted, quote => /\.md.$/.test(quote) ? "target.md" : " ").trim();
  const paths = raw.replace(quoted, quote => /\.md.$/.test(quote) ? quote.slice(1, -1) : " ");
  const named = /\S\.md/.test(q);
  const implicit = /^(?:전체|전부)\s*(?:내용)?[을를]?\s*(?:분석|요약|검토|정리)(?:해\s*(?:줘|주세요))?[.!?]*$/.test(q);
  if (!implicit && !requestsDocument(q, named)) return;
  const many = /\b(?:all|both)\s+(?:(?:of|the|my|these|open|attached|pinned|markdown|md)\s+)*(?:notes|files|documents)\b/.test(q)
    || /(?:모든|(?:모든|전체|전부)\s*(?:열린|첨부한|고정한))\s*(?:마크다운|md)?\s*(?:파일|노트|문서)|(?:파일|노트|문서)들\s*(?:전체|전부)/.test(q);
  return { q, paths, named, implicit, many };
}

export function asksWholeMarkdown(question: string): boolean {
  return Boolean(requestScope(question));
}

/** Only the current, included pre-window snapshots are eligible. Retain the
 * exact object so the caller can replace its excerpt without parsing labels. */
export function wholeMarkdown(
  question: string, tabs: OpenTabContext[], refs: ContextRef[]
): { label: string; text: string; origin: Source }[] {
  const scope = requestScope(question);
  if (!scope) return [];
  const { q, paths, named, implicit, many } = scope;

  const open = tabs.filter(tab => tab.viewType === "markdown" && tab.content !== undefined);
  const files = refs.filter(ref => ref.type === "file" && ref.sourceViewType !== "auto" &&
    ref.includeInPrompt !== false && !ref.imageBase64 && /\.md$/i.test(ref.filePath || ref.label));
  if (!open.length && !files.length) return [];
  if (implicit && (tabs.length !== open.length || refs.length !== files.length)) return [];

  // A named exception is not a positive target. Falling back to a normal
  // excerpt here could still send the very file the user excluded.
  if ((many || named) && (/\b(?:except|excluding|exclude|apart from|other than)\b|제외|빼\s*고/.test(q)
    || /\b(?:not|without)\s+(?:the\s+)?\S+\.md\b/.test(q))) {
    throw new Error(/[가-힣]/.test(q)
      ? "제외할 파일은 문맥 칩에서 끄고 분석할 파일만 지정해 주세요."
      : "Turn off excluded files in the context chips and name only the files to read.");
  }
  const active = tabs.find(tab => tab.isActive);
  const attached = files.filter(ref => !ref.isPinned);
  const label = (s: Source) => s.filePath || s.label.replace(/^📄\s*/, "");

  // A scoped request never falls back to an unrelated tab. A path suffix
  // inside another folder is not an explicitly named basename.
  const scoped = /\battached\b|첨부/.test(q) ? attached
    : /\bpinned\b|고정|핀으로/.test(q) ? files.filter(ref => ref.isPinned)
    : /\bopen\b|열린|열려/.test(q) ? open : undefined;
  let candidates: Source[] = scoped ?? [...files, ...open];
  if (named) {
    const mentions = (name: string) => {
      const lower = name.toLowerCase();
      const at = paths.indexOf(lower);
      if (at < 0 || (at && /[\p{L}\p{N}_./-]/u.test(paths[at - 1]))) return false;
      // A Korean particle may touch the filename. A second extension,
      // subpath or longer basename still names a different file.
      return /^(?:[을를은는의만와과]|에서?)?(?:$|[\s,;:!?)\]]|\.(?:\s|$))/.test(paths.slice(at + lower.length));
    };
    candidates = candidates.filter(s => mentions(label(s)) || mentions(label(s).split("/").pop()!));
  } else if (!many && !implicit && (!scoped || scoped === open)) {
    // "This document" can be the sole attachment without an editor.
    // "Current" explicitly requires the included active editor.
    const current = /\b(?:current|active)\b|현재|지금/.test(q);
    const thisNote = /\bthis\b|이\s*(?:마크다운|md|문서|파일|노트)/.test(q);
    if (!current && !thisNote && !scoped && attached.length) candidates = attached;
    else if (active && active.viewType !== "markdown") return [];
    else if (current || active || (thisNote && tabs.length)) candidates = open.filter(tab => tab.isActive);
  }

  // A live draft overrides a stale attachment of that path. Native drops
  // without a vault path remain distinct even with identical names or text.
  const unique = new Map<string | Source, Source>();
  for (const s of candidates) {
    const key = s.filePath || s;
    if (!unique.has(key)) unique.set(key, s);
  }
  if (!unique.size || (!many && unique.size !== 1)) {
    const names = [...unique.values()].map(label).join(", ");
    throw new Error((/[가-힣]/.test(q)
      ? "분석할 마크다운 파일을 포함하고 정확한 경로를 지정해 주세요."
      : "Include the Markdown file to read and specify its exact path.") + (names ? " " + names : ""));
  }
  return [...unique.values()].map(origin => {
    const live = origin.filePath && open.find(t => t.filePath === origin.filePath);
    return { label: label(origin), text: (live || origin).content!, origin };
  });
}
