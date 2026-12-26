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


## Review return from USER_REPORT.md

- PR #228 review, Plan 25. A one-page no-outline PDF with Methods, First paragraph, Results, Final result assigns the last paragraph to Methods. With a preamble all headings become Page 1. Test blank-delimited headings and a paragraph spanning multiple boundaries.
- PR #228 review, Plan 25. A matched multi-page code fence containing a display can incorrectly promote the display and swallow the prose after the closing fence. Preserve physical page fragments, code classification and post-fence prose. Never extend an unmatched opener across the book.

### Corrective pass

1. Preserve physical text and evidence identity while protecting ambiguous headings and code.
2. No rewriting pre-existing evidence or inferred delimiters. Keep historical reads and ranking inputs.
3. Require same-page, duplicate bookmarks, cross-page code and unclosed fence tests. Confirm native coverage, traces and full local gates.
4. Index reviewer proposed a unique page-and-hash map. Retrieval reviewer identified the duplicate bookmark and continuation-page counterexample. Require matching section proof, suppress ambiguous jump targets while retaining stable scoring inputs. Match cross-page blocks only in compatible page ranges.
5. Stop propagation at an unmatched boundary. Exclude speculative transcriptions.
6. Reproducers above plus direct, indirect and rejected locator fixtures.
7. Amend specs, reproduce in tests, implement, check and repeat review.

- PR #228 review. On path mismatch a locator can retain a former PDF path now occupied by another source. Never use that stale path as fallback.

The navigation pass must use the current registered source for a file-only fallback and omit all unproved locators. Cover this via a real path-mismatch assertion.

- PR #228 review. A long graph passage of 1600 characters with a fresh page 4 locator loses it to a contained 1200-character hit on a stale page 2. Preserve fresh locator on the shorter slice.
- Local CI found a frozen evaluation hash on retrieval/engine.py. Keep the frozen engine and its recorded evaluation unchanged.

The verified source must own the slice locator. Red test the crossover and retain graph proof even on file-only fallback. Reject import changes to evaluated code. Keep the indexed inner join and measure it again without changing ranking.

- PR #228 review. Method in a request for paper title, venue, year or grouped numeric references does not justify demoting citations. Cover both Korean and English.

Prioritize explicit reference intent over method cues. Reproduce in both languages, preserve fallback and verify with the existing method suite.

- PR #228 review. "What is the meaning of Plucker?" can anchor to "is the ... of" in unrelated opening prose, displacing a normalized Plücker match far down the page.

Concentration of distinct words must not outweigh the only content match. Align with tokenizer policy, fold accents without altering excerpt offsets, red/green all three modes. Compare against the paired adjacent-table cases.
