# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

- PR #231 → plans/28c_budget.md. The new complete-preview branch can silently drop the qualification under a valid constrained budget. In test_qualifier_keeps_only_verified_longer_ranked_context, _RULE costs 31, _EXCEPTION 27, full 51 by _estimate_tokens. limit_tokens=100 leaves 75. Previously both fit (58). Current pair costs 82, so _apply_budget omits the condition and removes the link. Keep the verified compact excerpt for a budget fallback if the full preview would be omitted. Add both admission sizes using this existing fixture.
