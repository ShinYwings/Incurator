# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

- P2, 99/100 concrete SEARCH regression plugin/src/context/noteWindow.ts:141. Reproduced old vs HEAD with `selection='B'.repeat(2600)+'TARGET_EXACT_SEARCH_LINE'+'C'.repeat(800)`, `note='# Intro\n'+'A'.repeat(1900)+'\n## Body\n'+selection+'\n## After\n'+'D'.repeat(12000)`, `budget=4096`, question omitted for edit. Before, the full ## Body fits and TARGET is retained. Now at<=budget/2 returns head despite selection crossing the edge. Both the file and 80+80 cue lose TARGET. For edits use the early head only if no match, an oversized bulk selection, or the entire selection ends within the head. A fitting straddling selection should get a centered exact window. Preserve existing oversized offset tests.
- P2 99/100 reproduced current selection loss at markdownBudget.ts:27,65–78. With 13 distinct 44k historical pins and 13 × 16k prior ASCII questions (under the 272k byte context), a current 2.5k live tab with selection `FocusSample` is sorted first, gets 73 bytes, and is replaced by `[Markdown omitted for space]`.
