# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

### Plan 20 PR #223 derived display review
Confirmed 98/100 P2 introduced regression at natural.py:457–463 and evidence.py:838–846. Derived Korean query, rank 1 unchecked KU quoting/citing one of eight real native displays, rank 2 graph entity with its own separate display, rank 3 independent directly ranked L1 display. Real build_evidence + synthetic search hits: before a66162bf rank-3 L1 appeared position 4/4; now graph promotion + 9 new native items push it to position 13/13. plugin/src/context/providerContextFormat.ts:312 sends only first 12, so direct evidence is lost. Guard the extra 11th-slot exception if any ranked display is not already protected, or protect the prefix through last ranked display on derived too. New translated=True guard alone does not cover this native branch.

One confirmed low-severity diagnostics regression, 95/100 at evidence.py:852–861: Korean raw question with zero matches in the Korean index and English translation Kernel shift model, original rank1 Kernel overview, English paragraph+display, real build_evidence records {'original_language_items': 2} despite items coming solely from translated=True. Preserve that field for original-language supplements only.
