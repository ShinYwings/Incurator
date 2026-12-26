# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

## 24 P4b policy review
- Research can run exploration with exploration_enabled:false and fails randomly under global-only policy. Real temporary curate.yml reasoning.allowed_modes:[explore] + exploration_enabled:false, test_natural_evidence.paths, graph_hit(...relation=True), mock DerivedQuery('signed displacement', True, 'lookup') then plugin_api.fetch_context(... knowledge_mode='research'). PYTHONHASHSEED=1 returns error source-section, seed=2 and 3 executes explore. With [global] only, 1/2 error, 3 returns global.
