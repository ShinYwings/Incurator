# Plan 31a. Preserve original ranks under a small budget

1. Objective. Address review in USER_REPORT.md at 881c56fb. Keep assistant
   sections from consuming partial slots or influencing a failed rerank.
2. Non-goals. No changes to global RRF, lexical mode, caps or public API.
3. Quality gates. Synthetic red tests for omitted groups, missing and failed
   models, genuine cues, bounded rerank and baseline identity. Repeat real
   device evaluation when scoring changes.
4. Arena. Vector proposed reserving full groups around the demoted leader
   and separate bonus-free contributions. Latency showed the leader can
   change and one reserved slot must remain even for member leaders. The
   initial size-only guard cannot handle the union or failed reranking.
5. Decision. Use one free slot plus the union of whole groups fitting both
   caps. Keep raw fusion and chunk hints for restoration, preserve current
   contributions and give new members no rank-one bonus. Missing and failed
   models must return base ordering and trace. Never retry neural scoring.
6. Stop if policy, coverage, raw diagnostics or retrieval contracts change.
7. Execute in the same release. Adjust specs, run failing tests, implement
   and verify on both machines. Archive with 31 before merge.
