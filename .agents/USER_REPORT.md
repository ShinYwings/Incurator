# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

- v0.82.11 audit [plan](plans/11_lean_input.md). One real Hydrogen turn exposed 10,705 input, 40 output, 38 thinking and 0 cached in both step_update and result. Stream and completion each recorded 21,410 / 80 / 0. Verify partial and zero terminal fields, equal independent steps, fragmented EOF, missing and malformed usage, Codex progress vs terminal.
