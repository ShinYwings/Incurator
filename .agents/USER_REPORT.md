# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

### Plan 18 P5c, PR #221, 2026-12-26
- “Add a verified primary-page KU (third hit) to the same no-punctuation fallback fixture. Its normal source display S1 makes direct nonempty. Unset returned [A,S1,B,K,…], fallback returned [A,S1,C,D,B,K,…].” A 1,613-char display is also clipped before that check.
- “Real HybridEngine on a temporary DB, stub only fusion.rrf_fuse = [FusedHit('removed-by-reindex',.8,1), FusedHit(valid_paragraph,.6,2)], limit=1, no models. Without reserve [] as expected. With reserve the ordinary rank-two paragraph becomes visible, while trace.fused only names missing rank one.”
- “A malformed projection in a hidden KU has provenance.source_span_ids = null or [{}].” Also test a primary display containing a blank line.
