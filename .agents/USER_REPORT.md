# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

### Plan 30b — PR #234 review of Unicode aliases

- The new spelling branch can follow a changed reference stub on a local
  source and mark its external passage fresh at the wrong Markdown file.
  A changed heading with identical text may keep the obsolete exact anchor.
- Search can present a preview as fresh and exact at the old spelling even
  after hydration correctly rejected another owner or distinct inode.
  Preserve external references, ordinary same-path and PDF semantics.
- Short Markdown paragraphs, equations and code with a Unicode spelling
  change were missing from materializer verification, leaving inconsistent
  provenance across the same source. Preserve preview and ranking inputs.
