# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

### Plan 18 hydration verification
- Four failed long-span hydrations on reindex. One moved paragraph passes full source and span verification. Three heading/code spans still occur as exact unambiguous blank-line delimited blocks in unchanged parsed Markdown, although the current structural split differs. Do not authorize changed documents or guess a missing passage from a preview.
