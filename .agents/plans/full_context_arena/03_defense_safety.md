# Defense and revisions for provider safety
Date: 2026-12-21 | Agent persona: Provider and lifecycle reviewer

## 1. Vulnerabilities & Flaws

Both reviews correctly identify hidden completion metadata. An apparently
complete paragraph may be truncated, and one byte of reduction per pass
is insufficient. The retrieval review also identifies a scope error in
the attachment preference and unresolved historical pointers.

## 2. Suggested Alternatives

Use `streamChat` for intermediate reads with `toolPolicy: "none"`, explicit
null PDF binding and the owner signal. Remember any truncation, filtering,
tool call or error across all chunks. Reject aborts even with plausible text
and reject empty visible content after reasoning removal. Describe detected
failures honestly because some transports supply no finish reason.

Require no shrinkage from a first read. In each subsequent reduction, either
fit the final reserved space or require a substantial decrease such as 25%
in total serialized evidence bytes. Halt visibly on failure. Keep explicit
source scope ahead of filename or attachment fallback. Check captured raw
revisions and actual final findings separately. Preserve original turn IDs
throughout ordered reduction and resolve duplicates within the included
history prefix. Test a correction across a boundary and a partial paragraph
followed by synthetic done.
