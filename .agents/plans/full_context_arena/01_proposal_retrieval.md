# Retrieval proposal for whole Markdown questions
Date 2026-12-21 | Agent persona — Markdown and source selection

## 1. Core Logic & Implementation

**Recognize the request before selecting a source.** Use the literal current
question only, preserving its text. A whole-document reading request needs
both an analysis action and a scoped document in the same clause. Accept
“이 노트 전체를 분석해줘”, “첨부한 md 파일 전부 요약해줘”, “문서 전반의
모순을 찾아줘”, “처음부터 끝까지 읽고 근거를 정리해줘”, “Analyze the entire
note”, “Summarize this document”, and “Review all attached Markdown files”.
An unqualified summary of a named document covers that document. An explicit
selection-only summary stays local. Treat an unambiguous request for a full
selection as scoped to that selection. Keep the established edit route for
“전체 링크 삭제해줘” and “rewrite the whole note”. Reject “전체 손실은?”,
“How do I summarize a whole note?”, “문서 전체 말고 이 부분만”, code or
quoted examples, filenames alone and prior instructions. A bare “전체” or
“all” cannot authorize sending the rest of every open document.

**Capture one immutable revision.** In ChatSidebarView.handleSend retain
the already included pending Markdown file refs before pendingForSend clips
them at 50,000 or contextLimit. Keep the original bounded snapshots in the
session. Use capturePromptContext.openTabs, never top-level fileContent as
a fallback, since the latter can point to a disabled tab. Derive the full
source of a pin during refreshPinnedContextRef from the same captured draft
or readCurrentVaultFileContent that supplies its normal window. An open
unsaved editor wins over disk for its file. Native attachments without a
vault path retain their own original text and ordinal. Never collapse two
distinct files by basename. Deduplicate identical same-path same-revision
bodies, and do not treat a historical attachment or excerpt as current.

1. Prefer an exact requested included path, or a unique matching filename.
   “Attached”, “pinned” and “all open” restrict the eligible set. A singular
   “this note” targets the active included Markdown. A generic singular
   request can target a unique explicit file or sole eligible document.
   Where a selection is the subject, respect its source path and scope.
   If a named file is unavailable, omitted or ambiguous, request a specific
   included source instead of substituting another one. Never read new
   filesystem paths, follow links or widen a range-only chip implicitly.
2. For Quick Query, only the popup's verified Markdown source can supply
   “this whole note”. The 8,000-character capturedSelection in
   quickQueryPopover.ts is not proof of the full text. A PDF, unrelated
   current pane or unverified origin cannot supply a Markdown source.
3. Determine completeness from the actual provider copy. Send once if all
   requested bodies fit verbatim with the question and history. Otherwise
   read every target in source order in bounded tool-free calls. Derive
   the content allowance after instructions, question, labels, wrappers
   and output reserve. Check the final serialized request at each stage.
   Prefer the last heading or paragraph break in the latter half, then
   newline, then a safe Unicode boundary even in one very long code line.
   Preserve whitespace, CRLF and exact source offsets. Walk forward with
   a single cursor, no repeated slicing of the entire remaining suffix.
4. Label each unit with source identity, ordinal and original range. Verify
   concatenated units reproduce the source exactly before claiming complete
   coverage. Ask each pass for question-relevant observations, verbatim
   support, boundaries and exceptions. Reduce ordered results hierarchically
   if needed, enforcing progress. Preserve the literal request and focus
   in the final answer. Failed or cancelled units cannot count as read.
   Report progress, extra calls and partial coverage explicitly. Keep
   intermediate results ephemeral and abort after a session change.
5. H2 forbids silently dropping older turns. Keep the durable transcript
   and in-budget replay intact. Process all over-window history in turn
   order, with roles, question, prior user corrections, outstanding tasks
   and exact supporting quotes preserved. Label history separately from
   Markdown evidence. Never infer a new whole-note task from old dialogue.

## 2. Pros & Cons

This covers the unsaved editor and real attachments without a vault index,
stored schema or new permissions. It costs extra calls only on overflow or
missing whole-document coverage. Summaries can lose nuances, so disclose
the use of multiple passes and never promise exhaustive model recall.
Lexical intent rules miss paraphrases. Prefer explicit scope over an
unrelated full send. Test Korean and English positive and negative prompts,
two same-basename files, a hidden tab, edited pin, native attachment,
source switch, cancel and failed middle unit. Use synthetic start, middle
and end sentinels, cross-boundary evidence and direct byte-limit assertions
on requests. Verify the original editor, chips and saved history are intact.
