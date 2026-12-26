# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

PR #225 review → plans/22_knowledge_answer_time.md
Additional low-severity but reproducible 90/100 discrepancy with ‘no extra reads on expansion’ at vector.py:116. claim_read_ahead is consumed only by _overlap_read. In a mocked prepared HybridEngine.search with expansion_recovery_only=False, state.sqlite at (64 MiB−4096) for raw then 64 MiB after concurrent growth in expander, raw went serial, the expansion launched the sole hint (observed serial calls 1, hints [67108864]). Existing test mocks out both claims so misses this. Consider consuming an outstanding hint when the first ordinary vector_search runs too, or claim in _vector_list at first probe regardless of overlap. Scoring unaffected, so alternatively document as first eligible probe if expanding is intended.
PR #225 additional finding 90/100, backend/src/curator/retrieval/vector.py:87–92. The optional one-second child can outlast embedding. If the encoder fails while it runs, the worker still opens db.connect (including schema setup) and starts an entire discarded vector scan before lexical fallback. PR #224 review guidance explicitly forbids extra DB work after failed embedding. Reproduced with synthetic worker, patched _read_ahead waiting on encoded, and early return from the encoding block, events ['encoder-failed','hint-complete','connect','vector-scan']. Minimal fix inside `if read_ahead and not encoded.is_set():` after `_read_ahead`, `if encoded.is_set(): return None`. Successful encoding then performs one ordinary authoritative read. A failed encode performs none. Test by having fake hint set encoded and asserting no SQL starts in that worker.
