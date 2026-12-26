# v0.87.1 Master Implementation Plan

Briefing and independent reviews in coverage_arena. Patch to existing ingestion and retrieval semantics.

## 1. Objective
Restore complete native paper evidence and reduce search overhead. Verify against a disabled baseline on the same desktop.

## 2. Explicit Non-Goals
No new public options, storage contract or prompt. No unrelated library ingestion, inferred image claims, bulk graph rebuild or destructive changes.

## 3. Strict Quality Conditions & Release Gates
Preserve old IDs, metadata and readable text. Compare every registered page hash, all linked identities, native paragraph hashes, both full-text tables, foreign keys, chunk/vector coverage, provider status and preview fallback counts. Rehearse on a backup. Run focused red/green tests, testbed checks, local suites and PR review before release CI.

## 4. Locked Design Decisions (Arena Consensus)
Keep structural sections for navigation. Use physical pages for new PDF evidence and verify existing evidence by exact hash, with legacy reading compatibility and bounded revisioned caching. Retain a valid first occurrence for duplicates. Freeze scoring arithmetic and retrieval breadth. Move vector-only startup work off lexical search. Improve contextual snippets and preserve fallback for citation-only candidates.

## 5. Scope Exclusions & Stop Conditions
Do not ingest unlinked library holdings. Quarantine ambiguous attachment identity, parser drift or unsafe destinations. Do not publish personal artifacts. Preserve active drafts and restore the original settings even on test failure.

## 6. Evidence Ledger
A page-faithful reference extraction finds missed paragraphs, misplaced section labels and an outline beginning after the first page. A separate integrity check detects an inconsistent derived trigram index despite a successful older engine quick check. Inspect both on isolated copies. Quantify retrieval and generation separately.

## 7. Execution Phases
1. Capture pre-change database and settings. Inventory references and source bytes. Confirm gaps in independent assays.
2. Document, test and implement page-local spans, verified locators and retrieval improvements.
3. Rehearse canonical reference registration, repair, materialization, integrity and incremental vectors. Apply verified operations to the live vault.
4. Install matching assets, compare fixed isolated requests, verify source claims, timing and restoration.
5. Review, run gates, publish the patch and retire the plan.
