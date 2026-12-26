# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

### PR #220 review, Plan 17 P4
- “current_synthesis_nodes returns [] but global fallback returns BOTH old report and SYN text via _search_hits.” Check the lookup between graph changes and index refresh, including empty skeletons, interrupted inference, persisted fused identities and hydrate=False.
- “After edit and rebuild two live reports: one empty with current dep, one obsolete dep with 'oldprose'. _report_items returns only the stale replica!” Include a matching first row and a conflicting peer.
- “In-memory two-peer test pushed an initial 2020 QTR, finalized via _update_context_trace_after_synthesis with ['PTR-A'], then _lw_upsert returned 'skipped' and peer retained [].” Preserve ordinary feedback creation time and advance synthesis finalization.
