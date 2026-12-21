# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

- P2 99/100 residual at noteWindow.ts:174 `bulk = ... && (suffix || ...)`. Drop only the `## After` section from the prior SEARCH case, making `## Body` the last section. The fitting 3424-char selection starts at 1918 in a 4096 budget. origin/master sends the full selection, c3f9d107 again loses TARGET_EXACT_SEARCH_LINE because *any* suffix is treated as bulk. Preserve legacy head behavior for oversized selections and unheaded bulk suffix cases, but let a fitting suffix in a multi-section note keep its full source.
- P2 99/100 residual priority issue markdownBudget.ts:28,88–98. No highlight + 13 distinct prior same-file revisions can remove the entire live tab while keeping stale copies. In-memory Send with `a.content='live '.repeat(500)+'방사휘도 TAIL_ANSWER'`, no selection, prior 13 ASCII `history `.repeat(2000) turns with distinct 'old '.repeat(750)+i same-path pins (original total <272k bytes), question `방사휘도에 대한 결론은?`. The only live input is `[Markdown omitted for space]`. Give each live and current enabled pin a minimal reserved question window such as 160 bytes after current selections, before historical refs. Current hidden pins need the same treatment.
- P3 99/100 test-scale only at markdownBudget.ts:82. `note.source.length <= contextLimit` checks UTF-16, while the live window at line 107 is in bytes. With contextLimit=256 (existing test fixture), `source='가'.repeat(180)+'TAIL_ANSWER'`, one exact pin and an unselected live tab, fitMarkdownPassages emits `[See live tab]` but the live tab lost TAIL_ANSWER. Verified in memory. Use `Buffer.byteLength(note.source) <= contextLimit` for grouping.
- Local shape check only. A question can refer to an explicit Markdown line range after the editor selection has cleared. Anchor its context at the captured file and line without treating old ranges as new selections. Keep many long outlines from filling system input independently.
