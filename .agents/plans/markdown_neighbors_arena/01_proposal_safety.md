# Safety Proposal: Recover neighboring text only as reading evidence
Date: 2026-12-21 | Agent Persona: Schema guardian and red team

## 1. Core Logic & Implementation

The sidebar already selects a reference from the latest included user
message by exact vault-relative path, only when a live editor highlight is
absent. Preserve that gate. The original one-based line is authoritative
whenever the whole literal still starts on that line, even if it occurs on
other lines too. Preserve the exact content of the primary block and its
stored line endpoints.

If that location misses on a reading turn, check for the full nonblank
literal on one immediately adjacent line of this same captured editor
buffer. Require exactly one occurrence in the whole buffer, counting
overlapping occurrences. Compare the start of a multiline literal to the
line boundaries. Keep the newline handling consistent with the existing
line lookup. Allow a missing last line after a deletion to point back by
one line, never by more. Reject invalid lines, distant matches, changed
case, formatting substitutions and ambiguous repeats. Never search an
excluded tab or another document for an alternative location.

The returned offset only places the supporting excerpt. Never write it to
a ref, the composer, a session, a diff or an editable range. Keep the
existing question-only fallback on rejection. Preserve the original
editing and unconstrained highlight paths.

## 2. Pros & Cons

Exact text plus one-line proximity handles the observed incident without
conflating a repeated phrase in a different section with the current
reference. It cannot prove arbitrary moves. Larger changes may need a
fresh selection. Test both directions, same-line precedence, off-path
copies, overlapping duplicates, whitespace, the end of the document and
unchanged line coordinates. Verify that a deictic question obtains nearby
detail and still carries one primary focus.
