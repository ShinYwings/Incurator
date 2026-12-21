# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

- PR #216. Actual LLMClient.ts:1331 awaits this.beforeProviderLaunch() (main.ts:1346 asynchronously hashes bundle) then reads mutable settings at :1341/:1505. Changing model/provider during that await can send a whole-note chunk to the replacement provider before the reader throws.
