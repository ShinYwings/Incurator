# v0.82.10 Master Implementation Plan

Date: 2026-12-16
Status: APPROVED — Arena consensus. Update specs before implementing.

## 1. Objective
Restore current provider compatibility and reduce redundant Obsidian input for
open-document and popup questions, especially with Knowledge off.

## 2. Explicit Non-Goals
No prompt-output, schema, setting, provider-key, tool grant, retention,
global installation, user note or history changes. No model discovery per turn.

## 3. Strict Quality Conditions & Release Gates
- Synthetic Gemini and Codex launches must return a final answer.
- Short sidebar and popup fixtures must shrink by at least 50 percent with
  unchanged included document, history, link, question and edit capabilities.
- Validate all local checks, testbed, review and remote CI.

## 4. Locked Design Decisions (Arena Consensus)
See provider_refresh_arena/A_providers.md and B_prompts.md. Compatibility
reviewers verified base plus effort, NDJSON, custom preservation, DeepSeek tool
reasoning and the Codex runtime mismatch. The schema and source-pair review
keeps schema 14 and existing DAG/retrieval algorithms. Correct broken presets
and excess input on current interfaces as a patch independent of v0.83 WIP.

## 5. Scope Exclusions & Stop Conditions
- **Exclusions**: no cross-provider grants, no truncation of history or notes.
- **Stop Conditions**: stop before changing user data or weakening containment.

## 6. Evidence Ledger
- **Current Repository & Schema Reality**: schema 14, installed 0.82.9.
- **Current Dirty Worktree**: output.md belongs to user. Lifetime is separate.
- **Rollback Requirements**: master 912d6fe1 and previous plugin bundle.

## 7. Execution Phases (Follow TDD and CI at each phase)
- **P0 — Research & Measured Baseline**: CLI probes, testbed status, fixtures.
- **P1 — Contract Specification**: English then Korean guides and static specs.
- **P2 — DB Schema**: no changes. Test existing settings in memory.
- **P3 — Core Logic**: red transport and model tests, fix, pytest and ruff.
- **P4 — Integration**: red assembled-turn and launcher tests, fix, review.
- **P5 — Testbed Smoke**: rerun status, external/PDF checks, build and CI.

## Review amendment to P3 and P4, 2026-12-16

From [USER_REPORT.md](../USER_REPORT.md), PR #211, using the objective,
rollback, scope and all gates above. Original cases follow.

- PR #211 review, 2026-12-16 — [10_provider_refresh](plans/10_provider_refresh.md).
  An offline `build_client(...)._body(...)` reproduced both `deepseek-v4-flash`
  and `deepseek-v4-flash-vision-exp` sent unchanged while the catalogue resolves
  to `deepseek-flash`. Resolve the model in the factory, preserve custom names,
  test both aliases and unchanged config.
- PR #211 review, 2026-12-16 — [10_provider_refresh](plans/10_provider_refresh.md).
  Reproduced with `Equation: $$x=1$$ remains.` and selected `$$x=1$$` → only
  payload has `$x=1$` on its own line, with no original line left for exact SEARCH.
  Send one unmodified editor window inside the edit target and carry the
  selection separately (or as offsets).
- PR #211 review, 2026-12-16 — [10_provider_refresh](plans/10_provider_refresh.md).
  The tighter intent regex drops genuine edit requests like `Remove all links
  in this note`, `Delete every image from this Markdown file` and `노트의 모든
  링크 지워줘`. A fresh selection now suppresses `<editable_selection>`,
  `<edit_review_loop>`, and the `every match` target guidance for explicit bulk deletion.
  The prior catalogue defaulted to `medium` for BOTH Flash and V4 Pro, current
  allows `low/high/max` default `high`. Normalize unsupported saved efforts for
  known models only. Exercise the outgoing body as well as the client.

The model and history reviewers separately identified the client mismatch.
The sidebar reviewer checked that fallback and explicit clients use the same
factory. Resolve aliases at construction, leave config and custom models
untouched, and test outgoing effort for both Flash and Pro.
The sidebar reviewer reproduced the corrupted exact match and missing bulk
edit affordance. The provider reviewer challenged the selection design for
whitespace, metadata overhead, literal dollar escapes and excluded tabs.
Keep one raw editor window per target, with path and selection outside the
editable lines. Preserve the current note budget before adding labels.
Match deletion commands but keep neutral link questions free of edit examples.
Red tests then repeat the gates and independent review. No scope expansion.

### Additional fixtures from the same review

- PR #211, [10_provider_refresh](plans/10_provider_refresh.md). Installed Codex
  metadata confirms both `gpt-5.6-sol` and `gpt-5.6-terra` are hidden, still
  declared at 272000 with low through ultra. Offline executing the real
  `getLaunchEffort` gave `""` for each saved `ultra` vs `"ultra"` for 6.2 Sol.
  The dashboard can also overwrite the matching saved slot with an empty
  effort on Apply. Preserve valid effort for these exact legacy IDs.
  `Convert all Markdown image links to HTML.` and `모든 이미지 링크를 상대 경로로 변환해줘` both
  changed true→false. `Why does the Jacobian change sign?` and `How does the
  algorithm fix this error?` both changed false→true.

Verify previous catalogue against CLI metadata. Retain the two older
supported entries as labeled legacy options at the end and test launch.
Cover both conversion commands and neutral mathematical questions in P4.

### Source-budget recheck

- PR #211 [10_provider_refresh](plans/10_provider_refresh.md) recheck. Select-all
  of a 600,000-char note with a 500,000-char limit produced 1,100,158 chars in
  the actual code, including the entire original outside the source. Compare
  with tab.content and bound oversized partial selections or use positions.

For the existing P4 raw edit target, compare select-all with the original.
Long selections already in the window or larger than its budget get a
bounded cue. Keep a short highlight literal and preserve the source and
omission labels. Red tests for select-all and oversized partial highlights.
