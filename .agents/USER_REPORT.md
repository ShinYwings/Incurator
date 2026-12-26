# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

PR #225 review → plans/22_knowledge_answer_time.md
PR #225 finding 95/100. SEARCH_ENGINE_SCHEMA.md:703–707 requires positive classification for the new warm-up. retrieval/model_startup.py:116–118 unconditionally arms it on take(config), including provider outage. Synthetic plugin_api.fetch_context with valid prepared pair and DerivedQuery(..., status='fallback') for either scraped True or False yielded request.verdict=None, warm_allowed=True. Preserve honest fallback retrieval + prepared pair while allowing read-ahead only for confirmed derived positive. Alternatively document explicitly that fallback retrieval was intended if you choose that policy. Add a fallback case to the startup test.
