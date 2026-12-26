# Retrieval response to interface review

Prioritize the measured corpus bottleneck. Defer expander construction
changes and candidate SQL batching unless a separate profile justifies
them. A lazy builder must preserve the engine's expansion-used flag, warning
and client ownership on every fallback. Record cold client wall time,
derivation, model loading, retrieval, final serialization and answer latency
separately from maintenance contention.

The synthetic single-input CPU-to-Metal minimum cosine was 0.99945.
Using 32 inputs on both devices gave 0.99934. Even CPU single versus CPU
batch gave 0.99972. A large raw component difference alone cannot diagnose
sequence confusion. On the independent 64-chunk paired probe CPU took
47.93 seconds and Metal 3.98 seconds. Top-one and top-five sets agreed
on twelve queries. The top twelve shared 140 of 144 entries. This is a
measured ranking change and does not establish full-corpus answer parity.

Restrict acceleration to the known default corpus GGUF on capable Apple
Silicon. Keep queries on CPU, the token cutoff, pooling, normalization and
serial rerank unchanged. On failure release Metal and retry the uncommitted
batch once on CPU. Stay on CPU thereafter. Verify the observed embedding
dimension against a real query. Check cardinality, finiteness, nonzero norm
and blob size, including same-size corrupt fixtures. Confirm resumable
coverage after a partial provider failure separately from dimension errors.
Qualify all twelve original prompts, equations, sources and final answers
after the last graph update. Retain CPU rollback if quality regresses.
