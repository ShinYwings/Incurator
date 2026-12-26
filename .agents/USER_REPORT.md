# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

- PR #228 review. A long graph passage of 1600 characters with a fresh page 4 locator loses it to a contained 1200-character hit on a stale page 2. Preserve fresh locator on the shorter slice.
- Local CI found a frozen evaluation hash on retrieval/engine.py. Keep the frozen engine and its recorded evaluation unchanged.
