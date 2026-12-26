# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

### Plan 18, PR #221 review
- “Synthetic New.md with 600-char registered current paragraph and matching span stored under missing Old.md produced evidence_status='ok', locator Old.md#Example, locator_status='exact', correct full New.md text.” Preserve the verified current locator through source-section, search index, global fallback and context verification. Never reassign a source or widen a workspace.
- “UPDATE compiler_generations SET status='staged' (or UPDATE knowledge_units SET generation_id='GEN-pending-peer'). Rebuild publishes 1 report, generate_report_prose succeeds, audit [], and materializer indexes graph_relation + community_report while omitting the staged unit. Same outcome if the unit is also explicitly failed and generation pending.” Keep incomplete peer evidence distinct from evidence disproved by an authoritative record. Avoid premature permanent rejection of pending claims.
- Two-peer partial sync without claim_supports caused the receiving rebuild to advance a stale revision. Importing the missing evidence could not recover that row and a reverse sync propagated the invalidation to the healthy source.
- “Put 390 chars of prose ending with $$gradient = alpha + beta$$ inside a text fence, separated by blank lines. Seed its old heading_section hash + preview (matching unchanged full source).” An exact text match cannot promote a code sample to a live formula. Carry the verified heading or cite file only.
- A mocked accelerated float32 vector at the overflow boundary passed the batched norm operation and failed the one-dimensional writer check, skipping the CPU retry.
