# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

PR #224 review → plans/21_knowledge_latency.md
Confirmed P2 (97/100) model_startup.py:92 begin() leaks RuntimeError from pool.submit, which aborts plugin_api/context.py:59 before derivation. Simulated eligible config + patched threading.Thread.start raising RuntimeError("can't start new thread"): ordinary fetch returns valid negative empty pack and calls derive once; with plugin_command() returns {ok:false,error:"Context fetch error: can't start new thread"} and zero calls. Catch only scheduling RuntimeError, leave pending unset and preserve synchronous path. Add matching positive and veto cases to test_plugin_model_startup.py.
