# Critique on Retrieval Proposal
Date: 2026-12-21 | Agent Persona: Schema guardian and red team

## 1. Vulnerabilities & Flaws

A heading may appear twice before editing, once as a section and once in
a bibliography. After removal of the original section the remaining text
is globally unique. Re-centering its context on the bibliography yields
plausible evidence from the wrong location, even when the file identity
is exact. Uniqueness in a later snapshot cannot establish that the same
passage moved. Searching across sibling files is even less reliable.

A bounded-distance candidate must also be unique across the named buffer.
Counting just the previous and next lines fails when an identical occurrence
remains in a distant section. A substring repeated with overlap also counts
as ambiguous. The original matching line retains its existing precedence.

## 2. Suggested Alternatives

Require immediate adjacency and exact buffer-wide uniqueness for a reading
fallback. Bound eligibility by the available excerpt length. Reject a
blank or oversized fallback before another whole-buffer search. Use the
original first-line position for the exact match even on a multiline
selection. A one-line shift at the end must tolerate an original position
one past the current last line. Keep missing/ambiguous situations on the
ordinary question window. Test deletion leaving a lone distant copy,
an adjacent copy plus a distant duplicate, and a valid adjacent copy
also mentioned in another file.
