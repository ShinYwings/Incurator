# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

- PR #215, plan 12_grounded_questions.md. “모델 구조를 변경하면서 성능이 왜 떨어졌어?” and “학습률을 변경하면서 어떤 현상이 나타났어?” both flip false→true, re-enabling whole-draft edit context for plain reading questions.
- PR #215, plan 12_grounded_questions.md. Query 'Plucker Schon', source '## Plücker\n' + 'draft '.repeat(1200) + '\nPlücker Schön KNOWN_ANSWER...'. 1a6656bc and d3b1a965 retain KNOWN_ANSWER, 99bb5d6c loses it. Same failure for a truly clipped line ending in 'words '.repeat(120) versus 1a6656bc.
