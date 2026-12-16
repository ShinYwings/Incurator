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
