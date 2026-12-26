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
