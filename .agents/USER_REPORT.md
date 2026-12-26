# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

### PR #223 review — Plan 20, linked legacy report closure
P2 97/100, reproduced via isolated GraphFakeClient fixture. New search.py:425–440 rejects a relation-linked legacy report after its claim fails, but synthesis.py:120–128 global_evidence_rows and current_synthesis_nodes still consume db/_entities.py:2071–2078, which admits every report with blank support_hash. In the new test_plan_c_live_integration.py:418 setup give linked full_content='degradation', leave compiled row a skeleton, generate one stamped SYN, materialize then UPDATE claim_supports SET support_status='failed'. Local lex suppresses linked REP yet still serves SYN, global returns both stale REP and SYN. This is an incomplete closure of the PR's new linked-report check, not a ranking regression. Batch validate all relation_ids OR support_hash reports before L4 hashing/global selection, preserving standalone rows. Also 94/100 a malformed compiled relation_ids='[{}]' makes the new global path and mixed local SYN query throw TypeError unhashable dict despite new candidate guard. Keep raw inspection intact, filter bad row types before building ID sets in the shared serving path.

P2 97/100 cross-route gap in new global_evidence_rows and _validated_layer (pipeline/synthesis.py:112–127). The reused db.list_community_reports only checks support for a nonempty support_hash (db/_entities.py:2073–2078). A *linked* legacy report with relation_ids=['REL-missing'], real source span, nonempty prose and no hash still serves globally, along with a stamped L4 built from it. In-memory reproduction returned ['synthesis','community_report'] even with zero relation rows. Giving the same report a nonempty support_hash immediately hid both. This was a preexisting read gap, now inconsistent with the PR's explicit supported-snapshot contract. Keep legacy standalone rows, validate linked legacy reports as well for serving. Audit compatibility of existing legacy tests before changing the shared db reader (test_reemit_projections.py:78 and test_synthesis_audit.py:88 seed uncompiled reports).
