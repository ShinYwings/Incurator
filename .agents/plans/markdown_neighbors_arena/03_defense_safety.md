# Critique on Safety Proposal, revised after the budget review
Date: 2026-12-21 | Agent Persona: Schema guardian and red team

## 1. Vulnerabilities & Flaws

The budget reviewer measured the cost of a repetitive 96,000-unit literal.
The normal excerpt allowance can be that large. Repeating an expensive
search twice to prove uniqueness, then repeating it on a byte-fit retry,
would risk blocking an interactive question. Checking only neighboring
lines for duplication would be faster but would accept ambiguous locations.

## 2. Suggested Alternatives

Accept the measured 2,048 UTF-16 unit ceiling on the additional stale-line
lookup, further restricted to the actual excerpt allowance. Apply it only
after checking the original line. Preserve all exact original-line matches,
including large selections and repeated phrases. For recovery, track
neighboring line boundaries during the existing scan, avoid splitting the
whole buffer, and require a single unmodified full match beginning on a
neighbor. A duplicate beginning one character later disqualifies the match
as surely as a distant duplicate. The evidence window is still bounded by
the original rendering and byte-fit rules. No change to stored coordinates,
edit prompts, current highlights or explicit primary content follows from
this additional check.
