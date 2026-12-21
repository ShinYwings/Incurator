# Request budget proposal for complete notes and long conversations

2026-12-21 | Provider and conversation specialist

## 1. Core Logic & Implementation

H2 reversed the last-N history window in PR #203. An active session had
205,948 counted characters. Preserve every stored turn, attachment and ID.
Leave the existing provider replay byte-for-byte intact when it fits.
Never pick a prefix, tail or relevance subset and imply the rest was read.
When the model cannot read the entire input in one call, give every eligible
source span a primary read, then combine the findings for this question only.
Explicitly tell the reader when that happened and what it costs.

### Bound the actual call

1. Resolve the model window using the sidebar's existing `contextLimit()`.
   Share the UTF-8 cost calculation from `markdownBudget.ts`. Charge roles,
   separators, all text parts, images, evidence, question and instructions.
   Keep the existing output/overhead reserve. Distinguish conservative byte
   estimates from true provider token counts. Dimensions of vision inputs
   and external provider instructions cannot be inferred from wire bytes.
   Count an image as an image, never split base64 or feed it to a text model.
2. Check complete `LLMMessage[]` before streaming. `fitMarkdownPassages`
   currently returns early with no notes and guarantees a 1,024-byte
   allowance even if history alone exceeds the budget. Its 96,000-byte
   excerpt maximum also prevents complete reading of larger notes on large
   models. Use the final message check irrespective of Markdown presence.
   Preserve existing ordinary in-budget prompts including tool policy,
   selected lines, response language and edit affordances.
3. A whole-note request needs the exact included editor, pin or attachment
   snapshot before passage fitting and before the 50,000-character file
   snapshot in `handleSend`. Keep it request-local. If the entire source plus
   the rest of the turn fits, insert it directly exactly once. Never mistake
   an excerpt, an older saved file body or a same-named tab for the source.
   Leave edits on their exact source path. Never offer generated findings as
   editable SEARCH lines.

### Read in order and bound the synthesis

1. Pin the current literal question, original system instruction, selection
   and necessary evidence. Preserve as many complete recent exchanges as fit
   alongside an allowance for earlier findings. Keep earlier turns ordered
   by speaker and turn number. Include the historical attachment labels and
   available content. Respect existing exclusions and private reasoning
   filtration. Keep duplicate-reference targets intelligible if split across
   calls. Separate history from current documents so superseded directions,
   quoted instructions and generated answers cannot become current commands.
2. Pack the remaining ordered text into maximal fitting groups. Prefer whole
   exchanges, sections and lines. For a single huge message or line, split
   at Unicode-safe offsets with no gaps, even through a heading or code block.
   Keep stable source, turn and character or line ranges outside model output.
   Verify the ordered union equals the complete input. Check each fully
   rendered intermediate call including its instructions, identifiers and
   literal question. Fail clearly if the fixed material itself cannot fit.
3. Run sequential reads with the same provider using `streamChat` with
   `toolPolicy: "none"`, `expectedLocalPdfDocumentId: null` and an owner
   signal. `complete()` returns only text and hides terminal metadata.
   Keep nonempty answer text only. Reject aborted, filtered, failed,
   truncated or tool-calling reads. Ask for supporting quotes and locations,
   previous decisions and corrections, constraints and unresolved conflicts.
   Keep an explicit no-match result as a completed range. Neither persist
   intermediate outputs nor pass them through tool, diff or editing handlers.
4. If all findings still exceed the final allowance, group consecutive results
   into bounded reduction calls. Require progress at every level, remeasure
   actual outputs and guard against a provider that ignores length instructions.
   Never silently slice the tail from a reply. On failure stop with the failed
   range and progress visible. Claim only that all ranges were processed,
   never that a lossy synthesis guarantees exact recall.
5. Attach bounded findings as quoted context, keep the user's actual question
   last and stream the final answer normally. Recheck all automatic and manual
   continuation prompts since they append the growing answer and a new user
   instruction. Retain an exact continuation seam. Use the request-local
   history through the chosen assistant reply. Preserve indivisible edit
   syntax and tool-call/result relationships or report the precise blocker.

### Ownership and validation

Show multi-call progress, extra cost and Stop before the first read. An
owner signal opts out of `LLMClient.abort()`'s foreground controller at
`LLMClient.ts:1161–1180`. Explicitly abort the owner's controller on Stop,
switch, deletion and view close. Recheck the captured session array, turn,
provider/model and abort state before and after awaits. Aborted streams may
return empty strings. Never advance to the next group or publish to a new
session. Knowledge off authorizes no new external retrieval or index.

Record mock provider calls in tests. Assert unchanged in-budget replay, complete
ordered coverage of distant Korean facts and a later contradiction, huge single
lines with supplementary characters, both overflow sources together, every
intermediate and continuation bound, and intact saved sessions. Test empty,
truncated, non-shrinking and failed outputs, oversized fixed input, cancellation
during a read and between reads, and a session switch followed by a new send.

## 2. Pros & Cons

One orchestration path covers whole notes, long chats and both together.
The durable history and existing single-call behavior stay intact. No new
database, index, summary cache or permission is needed. More requests cost
time and money. Every range being read does not make the result lossless.
Conservative input estimates may trigger extra calls. Cross-range evidence
requires careful location attribution and preservation of contradictory facts.
