# Revised request ownership and evidence boundaries

2026-12-21 | Request-budget reviewer

## 1. Vulnerabilities & Flaws

Both critiques hold. A string match inside a finished prompt cannot establish
the right source revision. An old pointer can cross a read boundary. An active
session array alone cannot guard a second Send before setup, and a final
synthetic done event can hide earlier output truncation. Images cannot be
represented by their filenames in an intermediate read.

## 2. Suggested Alternatives

Bind an owner before setup, including the cancellation signal, session array,
provider and target revision. Validate before each launch and after each
await, chunk and cleanup. Only the owner can clear itself. Stop and session
changes abort it directly. Treat any bad terminal event as sticky, remove
reasoning and reject an aborted partial even when text exists.

Keep the ordinary exact-fit path. On overflow use the same ordered text
packer for raw eligible source ranges and replay turns. Select by explicit
scope first. Verify coverage against the captured source and turn indices.
Carry duplicate reference numbers with their earlier targets. Keep image
parts and speaker labels on the final capable path. Account for the final
evidence block and Claude transport ceiling before reading. Check the actual
assembled request after any popup or sidebar fitting. No intermediate result
can be silently cropped. Reject infeasible fixed material before paid reads.
