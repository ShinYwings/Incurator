# Critique of the source and provider proposals

2026-12-21 | Request-budget reviewer

## 1. Vulnerabilities & Flaws

The source plan can read every range and still lose the answer if the final
Markdown fitter treats findings as optional excerpts. A 600-byte balance
after the current question, instructions and images cannot hold a 1,200-byte
summary. Splitting old turns alone does nothing when only one long current
attachment or a growing continuation causes the overflow.

Safety's `complete()` drops termination metadata at `parseFullResponse`.
An output cut off after a plausible first paragraph could count as success.
A one-byte decrease per reduction is progress on paper but can cost thousands
of calls. Conversely a short terminal fragment can produce a longer useful
finding and should not fail a test intended for reduction rounds.

## 2. Suggested Alternatives

Use one packing and reduction loop for history and document ranges, with
independent labels. Calculate final space first. Move whole older exchanges
into the read pass until findings can fit. Split oversized source text even
in a single turn. Reject infeasible fixed material before billing a read.
Reserve a contiguous place for the result and check the final request again.
Keep Claude's argv ceiling separate from the model estimate and measure the
assembled CLI prompt. Never apply Claude's ceiling to stdin-only providers.

Use tool-free `streamChat` and reject explicit truncation, errors, empty
outputs and aborts. Apply a reduction bound only when another pass is
needed. Combine consecutive results, require a substantial decrease per
level or a fit in the final space, and stop with an explicit explanation
if a single oversized result cannot be reduced. Do not discard a suffix
or repeat the same input indefinitely. Test a near-full current question,
one giant older reply, growing Continue and a reducer that echoes its input.
