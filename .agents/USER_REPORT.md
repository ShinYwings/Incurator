# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

- PR #231 → plans/28b_rule.md. The single-citation shortcut ignores grouped numeric citations. “This is not enough to stabilize flux according to [5, 6], although [9] describes the beacon hardware.” is promoted via [9], even though the claim explicitly cites [5, 6]. Reject grouped and range ambiguity and test this counterexample.
