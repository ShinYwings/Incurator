# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

- PR #233 deployment rehearsal. An existing Linux schema 14 database fails
  with “Unexpected schema 14 layout for ingest_jobs”. All 21 column
  descriptors match. The four added job bookkeeping columns come after
  finished_at, ending with retry_count, input_tokens, output_tokens,
  estimated_cost_usd. No foreign key errors. Support valid historical
  upgrades without relaxing malformed layout rejection. Plan 09b.
