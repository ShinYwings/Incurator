# Critique on Budget Proposal
Date: 2026-12-21 | Agent Persona: Red team and schema guardian

## 1. Vulnerabilities & Flaws

- Explicit Markdown ranges are unbounded in main.ts. Leaving every explicit
  line selection verbatim defeats the budget for Cmd+A followed by a line
  reference, and may duplicate the same editor body. Conversely, replacing
  ref.content with a reduced slice while keeping the original lineStart and
  lineEnd means the user could review replacement of the entire range from
  incomplete input. Legacy diff code uses stored line endpoints against the
  current editor. An ordinary question and a requested line edit differ here.
- A pending multi-megabyte file reaches persistCurrentSession twice before
  materialization if only the late attachment assembly is changed. An error
  during materialization would already have written that payload to disk.
  A ready hidden pin must still use the selected editor revision, and an
  excluded whole pin must also suppress the matching automatic tab.
- A byte allowance calculated only on the current turn excludes historical
  explicit Markdown pins, even though projectAttachments replays every
  distinct revision. Old long pins can again consume the entire window.
  The fixed system ceiling and 80 headings can defeat a body-only cap.
- Capturing a partial exposure under a full-body owner is especially easy
  when the note fits contextLimit() but exceeds its smaller share of the
  current turn. A pointer to that exposure hides missing pin evidence.
  A pointer to a historical attachment is similarly misleading if its owner
  is now just an excerpt.

## 2. Suggested Alternatives

Project current and historical explicit Markdown evidence onto the provider
request. Keep every question, reply, file identity, and stored selection.
Preserve a normal selection intact. For oversized reading-only line ranges,
state that the excerpt is partial and that L12–L890 is the original selection
range. Never present the excerpt as contiguous replacement text or infer
source positions by searching a repeated substring. Keep the range metadata
unaltered. Keep editing turns exact for explicit ranges and preserve the
existing read-only edit suppression. Only claim a full original as present
when it appears intact in the final payload. Include omission detail on
references to reduced evidence.

Test an enabled and excluded pin, a same-source old revision, an unsaved
distant match, an explicit Cmd+A range and the next edit turn. Inspect both
the serialized provider payload and the pre-materialization saved record.
