# Retrieval proposal for preserving the subject of follow-up questions
Date 2026-12-21 | Agent persona — Markdown and workspace retrieval

## 1. Core Logic & Implementation

The synthetic no-send probe used a 300k-character draft with a distant
“## 방사휘도” section and a unique supporting sentence. The sidebar found it
for “방사휘도에 대한 결론은?” (76,820 serialized bytes). “그럼 그 근거는?”
(76,922 bytes) retained the first question in the dialogue but lost its
supporting sentence. Quick Query lost the same passage with previousTurns.
“방사휘도를 변경하면 왜 결과가 달라져?” incorrectly took the edit path.

In a separate selection probe, both workspaceNotesFor and fetchContext
received “이건 어떤 개념이야?” with no mention of the selected “방사휘도”.
The in-memory workspace search returned zero results, then one with the
selection included. A bare “방사휘도” heading also failed an exact token
search for “방사휘도는 어떻게 계산해?”. The winning snippet contained only
the heading, or the first 360 characters of a line whose match lay later.

1. Share Quick Query's existing 600 UTF-16 limit for a current selection
   hint. Clean the hint for process arguments and preserve complete pairs.
   Accept an enabled explicit textual selection or line range, otherwise a
   current included active highlight if no competing explicit primary exists.
   A pinned explicit selection remains primary under isPrimaryUserContext.
   Keep the original question for policy, links, edits, dialogue and labels.
2. Export a brief follow-up matcher requiring the same nonempty full source
   identity before using the immediately preceding user question. Restrict it
   to clear references such as “그럼 그 근거는?” and “그 부분을 좀 더 자세히
   설명해줘”. “그럼 손실함수는?” is a new subject. Apply only to the local
   current Markdown reader for the matching file. Fresh explicit references
   take precedence. Do not recover from assistant prose or a prior selection.
3. Rank current Markdown pins with the current subject when a question refers
   to a selection. A hint is a lexical query, never a new literal selection,
   editable range, link or PDF locator. Keep the current turn budget.
4. Keep the workspace cache, active scope, exclusions, ranking and top four.
   Add bare forms for simple Korean particles on the workspace query side,
   retaining the original tokens. For winning pages use getPage and the
   existing selectNoteWindow with the 1200-character workspace limit to carry
   the match and surrounding explanation. Test page zero, cache reuse,
   matches deep in one line and headings followed by the unique answer.

## 2. Pros & Cons

All measurements concern retrieval and serialized input. They do not measure
the model's answer quality. The change reuses existing limits and does not
rewrite messages, index other workspaces, change schemas or fetch more packs.
A narrow follow-up matcher misses paraphrases, and simple Korean suffixes
cannot resolve every inflection. Unknown or ambiguous document identity must
leave the question alone. The configured backend may send its retrieval query
to a language provider, so enrichment requires current authorized text.
