# User Report

This document is a **plain Inbox (backlog) log** that records bugs reported by the user, required features, ideas, etc., in chronological order without any filtering.

Agents must check this document and triage the received items into the `To-Do (Queuing)` area or `Icebox` area of `.agents/ROADMAP.md`. Once the triage is complete, **immediately delete** the item from this document.

---

## 📝 User Inbox

*(triaged to ROADMAP.md on 2026-09-21; original report preserved verbatim there)*

## 24 P4f: corpus coverage
A twenty-page reference with verified parser text yielded only 134 indexed
spans, none from pages 1–14. Replaying layout inference reproduced all 134
stored hashes. With no TOC, two bibliography years looked like headings.
Layout inference then lost the preamble and attributed a multi-page body to
the first page. Multiple headings on one page can also emit empty entries.
A vector rebuild cannot recover missing source text. No production rewrite.
