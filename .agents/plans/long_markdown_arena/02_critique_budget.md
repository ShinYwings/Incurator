# Critique on the retrieval proposal
Date: 2026-12-21 | Agent Persona: Provider budget reviewer

## 1. Vulnerabilities & Flaws

A newly refreshed pin or dropped file is a separate body even when the
same file is already in a window. The previous implementation almost
doubled a 274000-character request to 546104 characters on a single visible
pin. Counting distinct paths without charging both payloads would retain that
failure. Sharing an allowance based only on headings also misses the native
and vault file drop paths, which discard everything past 50000 characters
before the question exists. Even one heading of arbitrary length can consume
the system prompt or displace the active Quick Query excerpt.

Literal selection priority risks suppressing question-specific text elsewhere
in the document. A term repeated throughout filler can outrank a precise term
near the end. Selection and omission markers can overrun a small assigned
window. Rendering a partial window as a complete live owner corrupts exact
attachment pointers.

## 2. Suggested Alternatives

Budget actual rendered bodies, collapse only exact authorized duplicates of
the same source and revision, and charge separate projected excerpts when
full-body identity is unavailable. Select before the first saved snapshot of
a Markdown drop or pin. Keep raw attachment text local to the composer.
Bound both heading length and total outline length. Prefer locating a rare
query term over an incidental common term, and recover a second window if
a highlight and a specific question target disagree and both can fit.
Test a captured pin plus two tabs, a giant heading, and a manual attachment
whose sole answer occurs after character 50000. Check the final CLI text for
unbroken markup, correct user question and evidence, hidden-tab exclusion,
and size. Preserve exact edit-target sources and previous conversational text.
