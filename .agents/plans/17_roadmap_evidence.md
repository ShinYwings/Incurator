# v0.85.2 evidence

Rollback anchor 233165a1 on fix/fast-knowledge. Schema 14. No DDL planned.
Existing relay and roadmap edits retained. Untracked output.md untouched.
Existing complex_math_backprop vault confirmed by ResNet brief, workspace
and PDF. The private snapshot predates the paused operational work.

- A restricted global fallback returned an ungrounded item and exposed excluded
  IDs in diagnostics. Local retrieval of the same raw reference was scoped.
- Retirement during L3 generation left one live report again. A same-identity
  dependency change retained prose and its old run. A stale vector still
  ranked first despite zero input coverage.
- In-memory client dropped the singular verification response. A simulated
  overlapping expansion spent 140 of 100 tokens and recorded only one action.
- The isolated initial hybrid profile took 18.13 s including cold model setup.
  Forty serial rank calls and one embedding took 12.73 s under profiling.
  Measurements exclude external derivation and answer generation.

## Primary sources and applicability

[Qwen3 Embedding](https://arxiv.org/abs/2506.05176) distinguishes retrieval
embeddings from passage reranking. Retain both stages and the existing
instruction. The [llama-cpp-python API](https://llama-cpp-python.readthedocs.io/en/latest/api-reference/)
and locally installed binding 0.3.31 support ordered lists with independent
per-sequence token limits. Compare scores with the installed GGUFs before
adopting an optimization. [SQLite isolation](https://www.sqlite.org/isolation.html)
explains why a later independent write cannot protect a prior read. Acquire
the writer before a short read-modify-write or recheck after inference.

## Domain decisions and executable checks

- A. Retrieval. Compare serial and batched first logits on forty synthetic
  formatted inputs. Native batching changed ordering (maximum logit delta
  0.00070247), so retain serial scoring. A CPU embedding context of 512
  instead of 32768 preserved all 4096 tested components exactly. Metal
  embedding changed them. Keep CPU for embedding. Run model-free lexical
  mode and require source policy in native fallback and trace projection.
- B. Graph. Recheck current inputs inside BEGIN IMMEDIATE before updating
  a live REP or replacing a synthesis layer. Read stamped layers only when
  layer_is_current(reports, count) passes. Do not rewrite historical formats.
- C. Context. Acquire BEGIN IMMEDIATE before root lookup and budget admission.
  Roll back a staged insight if its event fails. Keep long-running inference
  outside the transaction. Match handle, root and snapshot on the client.
  Verify the source epoch inside the write transaction for child reads.

## Findings closed during PR review

Reviewers reproduced and rechecked these failures independently of the author.

| Reproduction | Correction and verification |
|---|---|
| A rebuild invalidated an L3 report, yet the old text and its L4 summary still matched through FTS. | Compare the ranked content and grounding with current rows in one snapshot, including when hydration is disabled. Public hits and persisted evidence and fusion diagnostics omit both obsolete identities. Fresh controls remain visible. |
| A same-key peer supplied a conflicting report or two retired copies. | Select the same replica for validation and publication. A future-dated peer retirement was superseded, the matching report was reused, and a second rebuild was a no-op. |
| A peer received the initial trace and skipped its later answer. | Read the latest actions and advance the completed answer's synchronization revision. The two-device replay accepted the update. |
| A conflict returned a snapshot id that the next fetch rejected. | Compute both tokens from a digest of the same invariant scope and observed source epoch. Round-trip verified. Older records without a digest require a fresh fetch. |
| SQLite without JSON1 failed on the lexical indexing path. | Register the same portable validation predicate on the connections that need it. A fixture without JSON functions accepted a valid record and rejected corrupt provenance. |

The GraphRAG paper describes community summaries as inputs to corpus-level
answers. A stale summary affects downstream synthesis as well as direct
search. [Edge et al.](https://arxiv.org/abs/2404.16130)
The BEIR evaluation reports a compute cost for reranking across heterogeneous
tasks. Measure local lexical and hybrid workloads separately and check
ordering, since a faster scoring implementation can change what survives a
cutoff. [Thakur et al.](https://arxiv.org/abs/2104.08663)
SQLite allows only one writer at a time. Reserve it before inspecting a
shared budget, then release it before any expensive inference.
[SQLite transaction control](https://www.sqlite.org/lang_transaction.html)

## Release validation

The ResNet testbed returned five lexical MCP hits. The PDF workflow refused
an insufficient expansion budget, expanded the same handle with sufficient
budget, rejected a repeated spend and verified the retrieved span against
its PDF locator. The root log retained each accepted action in order.
The focused graph, frozen-harness, external PDF and Zotero suite passed
55 tests. No live external library or vault operations were necessary.

The review command was invoked twice on PR #220. Both attempts returned
a login requirement. The recorded waiver for this repository applied.
Three independent reviewers inspected the change across the five review
lenses. The CLI did not complete the review. The above fixes cover their
reproductions. No consumed D2 evaluation was rerun. The two re-armed
fingerprints have the prior digests and non-impact rationale in the record.

Release code head 620a177a. Backend 2375 passed, six skipped, four expected
failures and three passing subtests. Ruff and mypy passed. Plugin Vitest
1713 passed, three skipped. TypeScript, production build, testbed status
and the version checks passed. Native CPU embedding on four synthetic inputs
took 2.793 s with the previous context and 0.910 s with the smaller cache.
Forty serial reranking calls took 4.155 s and 3.978 s respectively. Load was
excluded. Single microbenchmarks do not establish a hybrid latency gain.
End-to-end user-vault timing and generated answer checks remain unverified.
