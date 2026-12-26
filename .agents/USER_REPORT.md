# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

### Plan 19 review feedback, PR #222
- “Plucker.md?”, “"Plucker.md"”, “Plucker.md 설명해줘”. Only punctuation or an unmatched topic remains. A clipped normalized filename hit loses its original terms at the excerpt step.
- “File manual_handbook.md, text 'camera rotation' then a long gap then 'manual handbook Plücker FOUND', ask='manual_handbook.md Plucker', query=buildRetrievalQuery('camera rotation', ask).” Two selected hint terms can outvote the actual normalized question. Include NFD Korean.
