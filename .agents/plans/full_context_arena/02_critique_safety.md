# Critique on the budget and retrieval proposals
Date: 2026-12-21 | Agent persona: Provider and lifecycle reviewer

## 1. Vulnerabilities & Flaws

- Sidebar Send currently awaits setup and persistence before setting
  `isGenerating`. A second Send or A → B → A activation can let a stale
  prepare, stream or finally block act on the new turn. A signal-owned call
  escapes the global abort path. A cancelled stream may still return text
  and emit done. A final synthetic done can mask an earlier truncation.
- A model-sized packet can exceed Claude's single prompt argument at
  launch, including after HTTP authentication fallback. Streaming may
  include formatted reasoning in returned text.
- Charging image cost does not preserve a historical image moved into a
  text packet. The CLI writes an image path and asks the model to read it,
  which a restricted intermediate call may be unable to do. Popup fitting
  can also silently shorten evidence after the coverage check.

## 2. Suggested Alternatives

Claim an owner before the first await. Invalidate it on Stop, activation,
deletion or close. Check owner identity and signal at every async boundary,
chunk callback and cleanup. Guard popup removal independently. Accumulate
terminal errors across all chunks, strip reasoning and reject aborted text.
Test Stop during preparation and a stale callback after a replacement Send.

Check the serialized Claude prompt in UTF-8 including labels at launch and
on fallback. Keep stdin transports independent. Preserve image-bearing
parts on their original capable path with speaker and turn identity.
Report a fixed-input failure before processing text if they cannot fit.
Reserve final popup findings before fitting optional excerpts and assert
that the resulting provider packet still contains them.
