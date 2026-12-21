# v0.85.1 Master Implementation Plan

Date: 2026-12-21
Status: APPROVED — Arena debate concluded. Specs are authored, tests are spec-first.

## 1. Objective

Retry the exact failed L2 sources, exercise all twelve unchanged Korean questions through the active Knowledge path with Astra, and fix demonstrated breaks between mathematical sources and answers. Protect downstream citations and measure time.

## 2. Explicit Non-Goals

No settings change outside the requested Obsidian toggle/model. No manual DB edits, corpus reset, hand-authored answer keys in retrieval, note edits, migration or schema change. No new prompt registry contracts.

## 3. Strict Quality Conditions & Release Gates

Account individually for 26 L2 terminals, global synthesis and every question. Score link, complete expression, assumptions and answer separately. Exercise exclusions, stale inputs, false positives and warm vs cold hydration. Test + lint each phase and run all gates. Release as a patch for defects under existing contracts.

## 4. Locked Design Decisions (Arena Consensus)

A with C's critique. Scope retries using project APIs, refresh changed sources at their existing IDs, do global generation once without deleting its predecessors first. Reuse parsed PDF hydration only when current resolved inputs prove safe. Cache bounded, per-process, never persist it.

B with A's critique. Keep the best passage, validated support and literal precedence. Extend local evidence only under corroborated relevance, using the question as well as its translation. Supply compact, complete Markdown math candidates. Use direct citations over associating unrelated regions. Check against current file structure for drift. Decline uncertain relocations. No foreign roots or unchecked paths.

C with B's critique. Carry lens information and intact cited math into the existing bounded sidebar context. Test the actual serializer with no open notes and an empty history. Revisit instruction text only when actual evidence reveals a reasoning defect.

## 5. Scope Exclusions & Stop Conditions

- **Exclusions**: No repair of unrelated historic jobs or unrelated roadmap work.
- **Stop Conditions**: A changed source invalidates old provenance. Recheck registration. Do not discard checkpoints or bypass validation to mark a failed job successful.

## 6. Evidence Ledger

- **Current Repository & Schema Reality**: v0.85.0 at 8278a9da, schema 14. Arena records under grounding_arena. Baseline in 16_roadmap_evidence.md.
- **Current Dirty Worktree**: Pre-existing output.md and independent lifetime work stay untouched.
- **Rollback Requirements**: Production SQLite backup checked, generated files saved privately. Roll back release code separately from production knowledge. No restoration over new user work.

## 7. Execution Phases (Follow TDD and CI at each phase)

- **P0 — Research & Measured Baseline**: Match jobs, compare normalized source hashes and collect actual requests.
- **P1 — Contract Specification**: Update static specs, then English and Korean guides.
- **P2 — DB Schema**: No schema changes. Verify same identity, missing/current path and parser invalidation fixtures.
- **P3 — Core Logic**: Red tests before PDF hydration, bounded math and locator fixes. Check pytest and Ruff.
- **P4 — Integration**: Red provider fixtures before projection corrections. Re-evaluate via actual profile. Resolve review cases before release.
- **P5 — Testbed Smoke**: Check production and testbed separately, CI, merge, verify installed backend and plugin.

### P4 incident amendment · 2026-12-21

USER_REPORT ground truth preserved in grounding_arena/00_problem.md. Retrieve all candidates within the normal deadline on the user's Apple Silicon hardware. A and B independently advise keeping rank-only acceleration guarded by Darwin arm64, the default Qwen GGUF and the offload capability probe. Missing or throwing probe, or failed GPU initialization, must admit the existing CPU path. A warns of near-tie floating-point differences, so require relevance ordering, not bit equality. B checked a relevant passage at 0.974 vs 0.0046/0.010 and 0.865 vs 0.0079 on a Korean pair. The measured eight-passage sequential Metal path was faster than batched. Keep scalar relevance, cap, model, embedding and deadlines. Test guards and real Knowledge end-to-end. If retrieval still fails, tell the model it did so. No evidence may be invented. Roll back only provider initialization on regression.

### P4b · Cross-process PDF hydration

USER_REPORT P4b. Sampling a fresh host worker after enabling Metal still found it in MuPDF. A prefers a small manifest referencing database bodies. B rejects that as a general solution because whitespace is lost in short bodies, which would force the same expensive decode. Accept B's bounded local span map inside the existing machine PDF cache, preserving the original bytes and source identity checks. No synced or durable records, no serving contract change. Use one replaceable, private file per source with a version, raw byte digest, effective target and parser identity. Check the entire serialized map, all keys and full text, and access on hit. Use atomic writes, tolerate disposable cache failure. Rehearse corruptions and fresh-process reuse before populating via project hydration. A cold command can still be slow.

### P4c verification after A/C review

16_grounding.md. PDF byte edit while reading a valid cache can return the prior body. Unreadable dist metadata must disable reuse. A moved source can lose a collapsed multiline equation, reintroduce an obsolete graph preview, or have a competing NFC owner of an NFD path. Live probe #3 translation retrieved the book but the user's Korean original was absent. Retain a separately grounded native lexical candidate without duplicating model calls.
A requires revalidation after any lookup and on metadata probe failure. C supplied synthetic reproductions. Fix at evidence construction, recheck canonical owner identities and use the fresh exact body before slicing. B proposed the independently corroborated original-language lexical channel. Require source-only local matches under policy, no literal/negative query reinterpretation. Compare a strong Korean hit against the actual translated-only baseline and use strict display-group bounds.

### P4d · Native evidence review

User report triaged to roadmap. B demonstrated that a successful empty translation can mask strong native matches. B also produced a graph conflict with an unavailable original. Retain lookup on successful empty search, reject a stale or contradictory parallel source as a group before promotion. Compare entire passages with collapsed preview whitespace, never term snippets. Distinguish a missing search service. Limit lower-scoring distractors in the second section. Preserve the first verified equation and allow co-relevant sections. Reproduce failures first and rerun affected live questions.

PR #219 plugin regression from USER_REPORT, triaged to ROADMAP. A literal ellipsis line can occur inside an appended equation. Reproduce clipping at 1,600 UTF-16 units with the reviewed 1,200-character passage and 455-character formula. Match the separator and complete terminal equation together. Preserve both code point limits, single-source attribution and ordinary truncation for malformed or oversized input. Verify through formatter tests and sidebar serialization.

PR 219 P4d. A Korean question with 502 distinct two-character terms can exceed the SQLite expression depth in the optional native lookup under a 1000-node limit. Preserve ordinary results. Decline this optional secondary expansion for more than 64 distinct Korean terms. Test with a lexical spy to avoid platform-specific depth defaults. Leave the base lexical engine untouched.

### P4e · Provider warning and evidence boundaries

Independent plugin review cases triaged from USER_REPORT to ROADMAP. Successful packs may report failed search or vector retrieval in diagnostic warnings. Keep safe grounding warnings and any independent evidence. Replace dynamic errors with fixed status text before model submission. Distinguish a failed lookup, a partial vector failure, and a successful empty result. Preserve disabled behavior. Quick Query must fit formatted evidence by complete items with an omission count and closing tag. Check the sidebar for equivalent clipping, preserve existing selection and reference priority, and test the failed-search pack and exact 1,900-character boundary before coding. Roll back only the plugin change on regression.

### P4f · Trace write and exact graph membership

PR 219. A graph subject citing a code span and display was promoted when a duplicate search_document for the display made the count match the citation list. Require exact current membership. A live 27-second query failed with database is locked while publishing projections. Rehearse writer contention during trace recording and preserve failure reporting on unavailability.
C reproduced duplicate reference masking with two graph types. B verified the D2 pins exclude the context service and include DB internals. Root accepts call-site contention handling. Bound the last trace write to three attempts on SQLite BUSY, with one trace identity, one retrieval and the original pack. Keep the same timeout per attempt, allow other errors and sustained contention to surface. Test replay count and a successful durable trace. This guards a plausible collision site. The live exception lacked a stack trace.

### P4g · Live heading validation

PR 219 P4g. Live question 10 gave a correct formula and real file, but Obsidian lists no headings and the locator emitted [[file#file]]. A parser-supplied default title must not establish an anchor.
B suggests validating the live presentation copy at client normalization. C cautions against a heuristic based on s1 or filename and shows that persisted and item-level locators bypass ingestion fixes. A formatter-only check leaves the UI trace inconsistent. Choose client normalization on both plugin entry points with exact vault path and Unicode-normalized cached heading verification. Fall back to the file when the cache cannot substantiate the title. Retain PDF and block precedence. No raw file read, schema changes or mutation of stored context. Require red fixtures, green full local gates, installation, actual answer and review on the same PR.

PR 219 P4g. Same Unicode issue on the outgoing path. Real Obsidian getFirstLinkpathDest resolved only 14 of 15 emitted wikilinks. If exact path metadata is absent and the NFC spelling was verified instead, emit that verified spelling, preserving source records and any original matching filename. Use the exact host path and actual heading spelling in the normalized copy. Test a matching decomposed file as well as an NFC-only host. Recheck all emitted links through Obsidian.
