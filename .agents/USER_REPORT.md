# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

PR #225 review → plans/22_knowledge_answer_time.md
PR #225 finding 95/100. SEARCH_ENGINE_SCHEMA.md:703–707 requires positive classification for the new warm-up. retrieval/model_startup.py:116–118 unconditionally arms it on take(config), including provider outage. Synthetic plugin_api.fetch_context with valid prepared pair and DerivedQuery(..., status='fallback') for either scraped True or False yielded request.verdict=None, warm_allowed=True. Preserve honest fallback retrieval + prepared pair while allowing read-ahead only for confirmed derived positive. Alternatively document explicitly that fallback retrieval was intended if you choose that policy. Add a fallback case to the startup test.
PR #225 test portability finding 97/100. backend/tests/test_vector_read_ahead.py:43–45 fakes st_size only in test_hint_never_replaces_authoritative_read. With pytest tmp_path on tmpfs or a separate volume (e.g. TMPDIR=/dev/shm on Linux), all four success/error cases silently skip head because info.st_dev != Path('/').stat().st_dev, then fail len(calls)==2 at :70. Set fields[2] = Path('/').stat().st_dev for the positive fixture and explicitly manufacture a different root device for the volume-negative case. The current Mac shares devices, so local green does not exclude this.
