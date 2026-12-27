# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

### PR #233 review (2026-12-27)
- A newer same-ID peer session can replace the selected record during
  deletion of an unrelated chat. The stale view then overwrites the peer.
- A session missing its messages array can erase known diagnostics. A
  live, unresolved manual link cannot recover an incoming complete prompt
  after retention. A later source can leave a stale empty ID projection.
- Failed first-open DDL can leave an empty stamp that cannot be reopened.
  See plan 09a.
