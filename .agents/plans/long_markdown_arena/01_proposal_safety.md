# Safety Proposal: Bound captured Markdown evidence at provider assembly
Date: 2026-12-21 | Agent Persona: Red team and schema guardian

## 1. Core Logic & Implementation

The sidebar's send handler captures enabled tabs at Send. Its final builder
rebuilds automatic text from that snapshot. Automatic bodies get stripped by
sessionData on persistence and are skipped during attachment replay. Explicit
file pins, selections, and line ranges are different. They can survive on
every historical user turn. A change confined to the editor window cannot
prevent a replayed large pin or a Cmd+A selection from exhausting the request.

- Use one request-local allocation for Markdown bodies based on remaining
  capacity after the real question, prior dialogue, system material, non-note
  payloads and response headroom. Allocate after filtering disabled refs and
  deduplicating exact source bodies. Return spare capacity from short files.
  Keep complete user/assistant prose, source identity, and stored chat unchanged.
  Window oversized Markdown evidence on request-local copies, mark gaps and
  keep ordinary selections primary. Preserve exact source lines for SEARCH,
  including indentation, dollar signs and trailing whitespace. Edit targets
  keep the path, scope cue and selection outside the source. A partial result
  must never authorize whole-note replacement. Leave Inline Edit untouched
  because it replaces the selected range with the model's complete output.
- Refresh a visible pin from its captured tab, a hidden enabled pin from the
  current editor or vault. Pass the question before head-clipping a newly
  materialized Markdown pin. File picker/drop currently cuts the first 50,000
  characters before a question exists. For Markdown, consider retaining the
  raw text only in the pending chip, selecting a bounded question-aware excerpt
  before the first save. Do not inflate synced sessions. The typed question
  and all ordinary prior exchanges must survive. A request whose dialogue alone
  exceeds the provider limit needs an actionable diagnosis, never silent
  deletion of old questions to manufacture spare room.
- Fold duplicate pinned text into a pointer only when the same revision at the
  same source has actually been retained. A reduced allowance means the old
  test against contextLimit() alone can wrongly register a partial window in
  visibleBodies. Compare the actual retained window to the exact source before
  adding focus tags. Compare before cutting also for Select All. Never dedupe
  different paths or revisions merely because an excerpt looks identical.
- Bound heading lengths as well as heading counts. buildMarkdownOutline takes
  80 headings but a single long heading can consume the system message or
  displace a useful popup excerpt. The live popup already caps selection to
  8,000 characters before fitting its 36,000-character turn. Preserve its
  existing pinned selection, question, final anchor and local-link behavior.
  Keep the full snapshot for resolving explicit same-document heading links.
  Never obtain incidental links from a disabled tab or enable Knowledge.
- Keep expensive ranking out of renderContextChips and other preview-only
  passes. Use the final provider builder to choose windows, including for
  manual Continue. No schema, backend, permissions, index or vault edits.

Tests should assemble real messages with Knowledge off, two enabled huge tabs,
one excluded tab, an unsaved distant Korean answer, Select All and a pin.
Assert the delivered size, locators, ordinary prior dialogue, focus, end
boundary, no disabled link read and no mutation of stored messages. Add a
same-path partial live window plus older distinct pin, a giant heading and a
selected indented math edit. Ensure the actual popup keeps the selected passage
and obtains its distant question target where space permits. Run existing
contextPreparation coverage for literal dollar signs and pin ownership.

## 2. Pros & Cons

This reuses captured data, preserves user-controlled visibility and avoids
persistent document indices. It distinguishes an oversized note from a chat
that alone cannot fit. An excerpt cannot demonstrate an exhaustive inventory
or the absence of a term in omitted material. Report those limits explicitly.
The model catalogue is in tokens and existing projections use character
lengths. Without the provider tokenizer, any approximate budget needs margin
and must be described as an estimate. Avoid retrying provider tool actions
merely because a request failed.
