# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

- 2026-12-21 “맞아 문맥을 이해하는 방법 및 질문 답변하는 것도 개선 필요하겠어. 이 작업 끝나고 시스템 전체적으로 개선될만한 부분 이 있는지 멀티에이전트 사용해서 체크한다음 개선해줘”
  Audit plan 12_grounded_questions.md. Offline reproductions below.
  - “그럼 그 근거는?” lost the previously found answer. “방사휘도를 변경하면 왜 결과가 달라져?” entered the edit path and sent 637642 bytes.
  - “이게 뭐야? 내가 쓴 관련 노트가 있어?” sent identical searches for two different selections. Relevant long lines and the body below a matched heading were missing from workspace evidence. Quick Query selected edits paid for a search.
  - A historical crop of A with “See p. 17” resolved against the excluded B PDF on an unrelated question. A popup for A's [[#Method]] followed the same heading in B after a tab switch.
  - A ranked hit ending in a unique answer had neither its answer in the search snippet nor in evidence delivered for synthesis.
