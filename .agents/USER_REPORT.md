# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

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
