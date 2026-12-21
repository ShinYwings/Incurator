/** Search gets a short subject from the current selection. The literal
 * question still drives routing, reference resolution and the conversation. */
export const RETRIEVAL_SELECTION_CHARS = 600;

// A selection may span a page. Keep it safe for --query and avoid ending
// the UTF-16 prefix between the two halves of a supplementary character.
function hint(text: string): string {
  return text.trim().slice(0, RETRIEVAL_SELECTION_CHARS).replace(/\0/g, " ").replace(/[\uD800-\uDBFF]$/, "");
}

export function buildRetrievalQuery(selectedText: string, question: string): string {
  return [hint(selectedText), question.trim()].filter(Boolean).join("\n\n");
}

// Match the whole utterance. A short question or a leading "그럼" alone
// cannot distinguish a reference from a new topic such as "그럼 손실함수는?".
export function isReferentialFollowup(question: string): boolean {
  const q = question.trim();
  if (!q || q.length > 80) return false;
  const plain = q.replace(/[?？!.]+$/, "").trimEnd();
  const ko = plain.replace(/\s+/g, "").replace(/^(?:그럼|그러면|그렇다면),?/, "");
  return /^(?:왜요?|그?(?:근거|이유|증거)(?:는|[는가]뭐야)?)$/.test(ko)
    || /^[이그][건게거](?:뭐야|무슨뜻이야|어떤개념이야)$/.test(ko)
    || /^(?:[이그](?:부분|내용|거)[을를]?)?좀?더?(?:자세히)?설명해(?:줘|주세요)?$/.test(ko)
    || /^(?:why|how so|what about (?:this|that)|what does (?:this|that) mean)$/i.test(plain)
    || /^what(?:'s| is) (?:the evidence for )?(?:this|that)$/i.test(plain)
    || /^(?:(?:can|could) you )?explain (?:this|that)(?: in more detail)?$/i.test(plain);
}

/** Only the immediately preceding user's topic can guide a local reading
 * window. A missing source on both turns must never count as a match. */
export function markdownFollowupQuestion(
  question: string,
  currentPath?: string,
  previous?: { question: string; filePath?: string }
): string {
  if (!currentPath || previous?.filePath !== currentPath || !isReferentialFollowup(question)) return question;
  return hint(previous.question) || question;
}

/** Hangul particles attach to a noun. Keep at least two characters to
 * prevent a single syllable from attracting unrelated passages. */
export function withoutKoreanParticle(token: string): string {
  const stem = token.replace(/(?:에서|으로|은|는|이|가|을|를|에|의|과|와|로)$/u, "");
  return stem.length >= 2 ? stem : token;
}
