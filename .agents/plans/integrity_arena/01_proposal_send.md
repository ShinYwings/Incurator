# Sidebar Send proposal
2026-12-27 · UI and transport

## Core logic
The current Send clears a mutable composer after an asynchronous save and
persists an empty, non-streaming placeholder. Commit the captured user message
once before consuming only its unchanged draft and captured chips. Persist
tab inventories with the same rule. Roll back an unsuccessful start in both
view and session snapshot and preserve identity for same-question retries.
Omit the placeholder write. Keep explicit failure and stopped states and allow
final persistence errors to surface to the user.
Pass the owning abort signal through the context client into the child
collector. Cancel the owned process and make canceled results ineligible to
publish a trace or reach the model. Keep stdout and stderr UTF-8 decoder
states separate under the existing combined byte cap.

## Risks and checks
Edits during bundle checks, a switch away and back, and errors while saving
materialized refs must not replace a newer draft or strand a streaming bubble.
A backend that ignores abort needs an independent cancellation race. Test
interleaved one-byte output, stop before and during lookup, late success after
Stop, normal errors, duplicate retries and the existing history and pin rules.
