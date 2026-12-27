# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

- 2026-12-28, [31b](plans/31b_source_spelling.md) review of PR 235.
  "On a case-sensitive Linux vault with a moved source registered and physically present solely as NFD `현재.md`, `_markdown_spelling` correctly returns the sole NFD filename, which the new check rejects." Verify using its one proven spelling. "Distinct NFC and NFD files must still be rejected."
- Same review, "Include the canonical registered NFC / physical NFD-only direction as well, and ensure an occupied NFD spelling of former NFC path still vetoes the move." Embedded NUL in old path must not abort unrelated requests.
- Same review, "A custom repo using the actual cache filename also bypasses the guard." Check configured path and repo before selecting new prefix reuse or GPU support on Linux. Existing Metal selection remains unchanged.
- PR 235 follow-up to 31a. "Local Korean translation fallback supplies `_equation_reserve=[]`, expanding a real 8-result query to 16 internally. Dense sections spend the private page and then get truncated by the visible cutoff." Keep the public cutoff for dense group admission when fetching a private reserve.
