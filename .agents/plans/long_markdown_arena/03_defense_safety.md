# Critique on Safety Proposal, revised after retrieval review
Date: 2026-12-21 | Agent Persona: Red team and schema guardian

## 1. Vulnerabilities & Flaws

I accept the concerns about identity, focus and clipping. A stored prefix
or bounded excerpt on a newly materialized file represents only that captured
evidence. Two such excerpts cannot establish equality of the entire file.
The active tab represents a different source if a revision changed while
awaiting provider preparation. The exact source identity and raw selection
must survive even if an excerpt is all that fits in the current request.
A later edit cannot safely use a lossy selection in place of a complete one.

## 2. Suggested Alternatives

Use the existing storage allowance for new file attachments. Window an
oversized newly attached Markdown file against the current question before
its first save. A refreshed pin should search the current captured editor
again for every turn. Preserve existing historical attachments. Keep
request-local projections separate. Treat a repeated excerpt as evidence
only for the excerpt. Never claim the unquoted remainder is included. Charge
both owners if in doubt. The old equal-tail/different-path regression test
must still pass.

For a short literal selection and distant question target, prefer two
separate marked passages if space allows, reusing a primary block when
already present. For an oversized selection on a reading turn, search within
the actual selection. Label a projected line reference as a partial reading
excerpt of the originally selected range. Keep its path, line endpoints and
full stored body. For edit turns preserve the full explicit line target.
Do not change live editor offsets, trim literal whitespace or cut the final
wrapper. Include both omission markers in the allocation.
