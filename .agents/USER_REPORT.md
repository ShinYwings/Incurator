# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

### Plan 20 follow-up review and translated questions
P3 (95/100), db/_entities.py:2060–2074: a linked legacy report with relation_ids=[chr(0xD800)] survives a real A→B db_sync.export_knowledge/import_knowledge (two inserts, zero rejected). Its escaped unpaired Unicode surrogate passes str + strip, then binding the batched ids raises UnicodeEncodeError and blocks healthy global results. Prior a66162bf^ listing returned both rows. Also a deeply nested malformed JSON array hits RecursionError before inspection, pre-existing case.

With successful query derivation, a translated question can find only graph evidence while missing the actual L1 equation. A translated section heading plus paragraph can supply three independent terms in an otherwise untranslated note. A second case has an exact equation in an unchecked unit and a separately proven eight-display native section, suppressed by the presence of a second evidence item. Do not turn an unchecked claim into verified evidence. A file-only fallback or stale metadata cannot authorize a section.
