### Plan 30c — alias failure isolation

- YAML date 2026-02-30 can escape the local Markdown alias parser. It
  must not drop unrelated materialized bodies or fail a context request.
- Historical prose now inside a fenced code block must not regain prose
  or math eligibility. Bound code overrides conservatively and verify
  that code never becomes verified prose after a parser change.
- Normalized text strips YAML indentation. A valid multi-line value
  can then look invalid. Nested metadata.type can mask a top-level
  reference or turn a local note into an apparent reference. Inspect raw
  frontmatter from the same revision. Test nested example fences.

A historical equation can match only the body inside a new code fence,
not the entire code span. Do not use such a preview as a math candidate.
