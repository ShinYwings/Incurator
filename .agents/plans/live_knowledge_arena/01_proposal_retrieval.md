# Retrieval, latency and CLI verification

## Starting point

The private preflight copy has 30,979 chunks. Of 17,264 ready rows from
the active embedding model, 16,561 match the input, authoritative document
and chunk dependency. The remaining 14,418 chunks would require 451 batches
of at most 32 if materialization preserved every document. This estimate
predates the new graph and the next source read. A fresh count is essential.
The pending inputs contain 5,127,260 characters. The final raw vectors for
these inputs occupy about 56 MiB before SQLite overhead.

## Refresh and recovery

1. Retain the existing Qwen3 GGUF, instruction, last-token pooling, float32
   normalization and 512-token native cap. Preserve existing current vectors
   and the guarded write after each provider batch. A larger Python batch
   changes transaction granularity. Increasing the native token cap changes
   what the model sees on long inputs. Neither is a safe default speed fix.
2. While the initial pass runs, avoid competing native inference and do not
   rematerialize under the encoder. Finish publishing L3 and L4. Re-run the
   normal materializer and incremental embed step once after publication to
   include revised documents. Each failed or interrupted batch can be retried.
3. The CLI can exit successfully when the embedder failed and only lexical
   indexing completed. Inspect warnings, fallback previews, counts of current
   rows for the configured provider/model, a single expected dimension, blob
   length and an actual vector probe. Require a nonempty current count equal
   to the final chunk count and no stale or missing items. Do not rely on
   the status flag, which legitimately reports any usable current vector.
   The existing all-current shortcut can also skip model construction with
   malformed blobs or mixed dimensions. Test a partial failed batch, a clean
   retry and corrupt ready rows with isolated SQLite fixtures. Keep the
   current CLI contract and distinguish lexical completion in its diagnostics.

## Latency and accuracy

The existing search timer starts after model loading and Ollama unloading.
The plugin also derives an English search query before entering ContextService.
Measure these stages separately, including the real cold CLI invocation and
the actual client request. Repeated trials under refresh contention cannot
establish an interactive speed improvement. The v0.85.2 comparison already
showed changed near-tie order on batched Metal reranking. Preserve all forty
independent rank inputs, both lexical and vector families, scope, recovery
expansion and the translated query.

The first inexpensive optimization to test is avoiding unused expander
construction. The current answer path eagerly creates a separate chat client
or local model even when recovery is unnecessary, and never explicitly closes
the expander's chat client. Defer that work until the recovery gate passes,
keep the unavailable-provider warning on a failed recovery, and close the
owned client. Confirm disabled, successful, unavailable and failing expansion
paths. Confirm no model or network call for an unused expansion. Measure the
effect before deciding whether to ship.

If SQLite dominates the profile, fetch the fused documents and chosen chunks
in bounded batches. Preserve the exact vector-selected chunk, first-chunk
fallback, full body fallback, order and demotion factors. Keep final graph
validation after inference. This can reduce dozens of opens per request, but
is unlikely to resolve multi-second native inference by itself. Respect the
consumed D2 holdout and unchanged scoring contract.

Use the same materialized corpus and frozen derived input for paired timing.
Compare selected record IDs, ordering, span IDs, display text and omissions.
Independently exercise all twelve original Korean requests via the loaded
client. Require full equations and attached sources in both the prompt and
the final grounded answers. Keep private inputs and raw traces off Git.
