# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

### PR #220 P4 residual cases
- A fresh fetch with an expected ID from a stale action immediately conflicted. Derive the same ID on both paths without storing raw paths.
- A build without SQLite JSON1 raised during lexical-only materialization. Keep the shared readiness test portable and exercise such a connection directly.
