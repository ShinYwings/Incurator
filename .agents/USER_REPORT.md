# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

## 24 P4c negative cases
- _reserve_originals and missing-primary check count an image-only parser artifact as primary text. Reproduced test_natural_evidence.paths, sid=span(paths, '**==> picture [185 x 12] intentionally omitted <==**', kind='paragraph'), graph_hit(paths,[sid],relation=True), ContextService(paths).context_fetch(QueryRequest(question='Model',english_query='Model',intent='lookup',knowledge_mode='discovery'),max_items=2). Sole item is literal placeholder with truth_state='source_supported', freshness='ok', no missing-primary warning, though classify_span_loss(body) reports image_only. Same issue for _span_items' [unreadable region] description.
- checkedLauncher caches a mismatch as successfully checked. Same launcher returning 0.86.0 then updated to 0.87.0 yields two consecutive mode fetches ok:false and only one version call, until explicit checkBackendVersion or reload.
- Set Settings → Incurator Backend disabled, Knowledge Discovery still selected. Actual buildLLMMessages returns 'Discovery mode' with neither evidence, unavailable marker nor Off wording (also Search/Research). Popup passes same guidance with undefined evidence.
