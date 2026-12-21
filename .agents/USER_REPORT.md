# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

- PR #215. Plan 12_grounded_questions.md. A second session could reuse A's
  selection and workspace through an interactive trace or a late response.
  Attach results only to the same terminal turn. Prevent invalidated sends.
- PR #215. Selection in A, switch to B before mousedown on A's floating
  trigger. The popup can bind A's text to B. Bind before focus can move.
- PR #215. Workspace query "Plucker", matching line "Plücker KNOWN_ANSWER "
  followed by 120 repetitions of "words ". The clipped BM25 snippet's added
  "..." is absent from the source. Never discard this normalized match.
