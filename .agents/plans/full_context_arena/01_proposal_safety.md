# Provider safety proposal for whole notes and oversized conversations
Date: 2026-12-21 | Agent persona: Provider and lifecycle reviewer

## 1. Core Logic & Implementation

H2 reversed a recent-turn window after a 205,948-character chat. Keep the
existing provider replay unmodified when it fits. For an oversized chat,
take a request-local copy of the active history, with manual Continue
ending at the selected answer. Preserve the latest question, recent turns
that fit, explicit targets and current instructions literally. Process
every older turn in chronological labelled segments, including oversized
individual turns. Keep user decisions, revisions, unresolved questions,
quoted values and turn numbers. Treat prior assistant replies as claims.
Carry short matching original passages into synthesis for exact recall.
Never save, sync or display intermediate summaries as ordinary chat turns.
An all-turn analysis cannot guarantee verbatim recall. Show that distinction.

For an explicit whole-note analysis, take a complete snapshot from the
included source before any note window, pin clipping or await. Prefer a
unique explicit file, then the included active Markdown editor. A selection
is a focus within that source. Require a concrete target for ambiguity.
Never infer a whole file from an older excerpt or loose filename. Use a
single pass when the complete note and dialogue fit. Otherwise split at
paragraph or heading boundaries with an exact hard split fallback. Keep
source paths and original ranges outside generated text. Assert complete
ordered coverage, including a single long line and the last character.
Respect explicit edits and ordinary question routing.

Use the existing client sequentially. Each intermediate call is
`complete(messages, {toolPolicy: "none", signal})` on the selected provider
and model. Set a fixed reading instruction and encode the question and
source as untrusted data. Carry outputs as labelled evidence. Never run
them through action, reference, edit or tool dispatch. Keep the ordinary
final streaming policy, including the captured PDF binding. Only the
final answer can reach the transcript. Never invoke a shell or write
input chunks to vault files. The existing client handles API fallback,
usage, CLI timeout, output cleanup and cancellation. The ephemeral policy
blocks plugin tools and write-root grants. Codex and agy native capabilities
still depend on their configured profiles and sandbox. Do not promise a
universal native-tool ban.

Budget each actual envelope including delimiters, fixed question, language
and answer reserve, tool overhead, continuation base and image estimates.
Claude still takes the entire prompt as one argv entry. Keep its fully
serialized prompt below a conservative byte ceiling such as 96 KiB,
including API-to-CLI fallback. Codex uses stdin and agy uses JSON stdin.
Avoid splitting surrogate pairs. Check each response before packing it.
Reduce recursively only while total bytes decrease. Reject empty, failed,
non-shrinking or incomplete coverage before claiming a full analysis.
Keep images in their original provider-capable turn. Ephemeral CLI reads
cannot be relied upon to see an image file. Report unrepresentable fixed
inputs explicitly. Progress should show the current step and total,
including the possibility of additional billed reduction passes.

Use one AbortController per Send or manual Continue. Stop, activation,
deletion and close invalidate it. In LLMClient, passing an owner signal
removes the call from foreground abort tracking. The sidebar must explicitly
abort that controller even between calls, check signal, session, provider
and model before and after each await, and avoid stale cleanup. Keep popup
controllers independent. Cancel instead of switching providers mid-note.

Popup whole-note reading is feasible with its verified original Markdown
snapshot and its existing request controller. Count the final evidence as
a reserved block within the 36,000-character fitter and actual model budget.
The 8,000-character selection cap cannot establish full-note coverage.
Preserve the popup's read-only policy and ephemeral three-turn exchange.

## 2. Pros & Cons

Unchanged ordinary turns, no schema changes, no background summaries,
and no permanent loss of earlier messages. Multi-pass reading takes extra
time and provider calls. Verify exact replay on the short path, first,
middle and final markers on overflow, recent contradiction overriding an
early statement, denied tools, hidden files, switched documents, Stop
during and between calls, cancelled popups, provider changes, failed
middle calls and unchanged stored messages. Inspect actual serialized CLI
and API requests, including long Korean text and automatic continuations.
