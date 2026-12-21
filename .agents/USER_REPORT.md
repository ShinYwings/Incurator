# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

- PR #216. In-memory 02d6654f repro, budget 4096: assistant #1 = 6000 plain chars, #2 unrelated, #3 repeats #1; final sequence system → user → assistant “unrelated reply” → user → assistant “[Identical to assistant reply #1 above.]” → current user with condensed findings. It now points at the unrelated reply. Preserve exact in-budget dedup, but ensure overflow uses unsquashed text or rebuild pointers only inside surviving groups. Same risk for historical user attachment pointers.
