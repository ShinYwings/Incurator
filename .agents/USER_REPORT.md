# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

### PR #220 review, Plan 17 P4 replica revival
- “If ALL same-key replicas are retired, rebuild prefers matching hash but upsert prefers lowest id. In-memory fixture retired REP-z with correct hash, retired REP-a with stale hash and 'OLD FACT'. Rebuild revived REP-a with CURRENT hash and 'OLD FACT', leaving correct REP-z retired.” Include a future peer revision.
