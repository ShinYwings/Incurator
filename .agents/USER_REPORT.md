# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

- PR #216, plan 13_full_context.md. Send “이 노트 전체를 분석해줘” on A, defer bundle verification, switch to B in the same session then resolve. Recorded 6 calls, zero with A's FIRST_10 and multiple with PRIVATE_B_99.
- PR #216, plan 13_full_context.md. In-memory real Send with A and forced terminal truncation left the last answer truncated after auto rounds, last provider request contained LAST_30. Switched to B and clicked manual Continue: 1 call, 0 reads, A's last fact absent, PRIVATE_B_99 present.
- PR #216, plan 13_full_context.md. Sends complete note for “이 노트 전체를 읽을 필요 없이 여기만 요약해줘”, “이 노트 전체를 요약하는 방법이 뭐야?” and “Please explain just the second paragraph, not the whole note.” With A active and B included, “Summarize all of the open notes” or “전체 열린 문서를 분석해줘” silently processes only A. “Summarize the entire note in B/Other.md.bak” returns B/Other.md.
