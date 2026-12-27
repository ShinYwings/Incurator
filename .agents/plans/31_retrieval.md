# v0.88.2 Master Implementation Plan

2026-12-28. Approved following the independent proposals and critiques
in 31_retrieval_arena. Intake at 5d660220.

## 1. Objective
Recover mathematical source evidence for Korean vector queries, reduce
cross-encoder latency and reconcile the scoped L3 results on both hosts.

## 2. Explicit non-goals
No schema, public API, model identity, embedding rebuild, note rewrite,
unrelated roadmap change, provider request or benchmark-specific mapping.

## 3. Strict quality conditions
Preserve existing Search hits and ordering on the regression suite and
CAGL page pairs. Measure full wall time within the retrieval process and
the ranker separately. Verify that no vector fallback silently intervened.
Check both replicas, both native bundles, CI and DB synchronization.

## 4. Locked decisions
Use dense support to reach formulas in their own indexed context with
bounded selection and family checks. Never call lexical search in vec.
Keep the original reranker candidate count. Preserve all source scope
checks, require content proof and withhold uncertain anchors in L3.

## 5. Exclusions and stops
Do not relax a policy, migrate data, modify runtime settings or drop
candidate coverage to improve a number. Reject unsupported provider
optimizations. Escalate any product trade-offs.

## 6. Evidence ledger
Both current schema 15 replicas have identical search bodies. A moved
source can still exclude an L3 candidate. A raw cosine search can rank
the explanation far above its display. Linux currently uses CPU even
with a working GPU. Keep preexisting user files on both hosts. Validate
in isolated snapshots. Retain previous installations for rollback.

## 7. Execution phases
1. Measure current behavior and establish independent replay keys.
2. Document scope, ranking and provider behavior. Reproduce with red tests.
3. Implement isolated fixes. Run focused tests, lint and type checks.
4. Verify repeatability, source provenance, timing, full local gates and
   CLI testbed smoke. Invoke the project review and resolve findings.
5. Release, verify hosted checks, merge, install and confirm readiness.
