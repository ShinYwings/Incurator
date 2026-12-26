# Interface review of retrieval proposal

## Retain

Keep the guarded incremental publication, final graph materialization, current
coverage check, and a real vector query. The existing all-current shortcut and
the CLI exit status are insufficient acceptance signals. Keep the ordered list
of forty reranker inputs, language derivation, expansion rules and ranking.

## Challenges and tests

1. Deferring expander construction has a correctness edge. HybridEngine records
   expansion.used from the presence of an expander and the recovery gate.
   Wrapping a builder in an always-present callable would turn failure to
   construct a client into successful expansion in the trace. It can also lose
   the unavailable-provider warning when recovery is needed. Exercise the actual
   engine with disabled, unused, unavailable, empty, throwing and successful
   expanders. Ensure the fallback and warning are truthful. Close only owned
   resources when work finishes, including malformed-response paths. Other
   callers can reuse a callable.
2. Measure a real cold process before choosing this optimization. Plugin English
   derivation runs before ContextService, and backend model construction precedes
   the engine timer. Timing only the engine would hide both. When the expander
   is a cheap client constructor, lazy construction may yield little improvement.
   Prefer the observed dominant cost. Separate first-run and repeated timings,
   inference contention, and model response time. Do not treat a raw-language
   replay as proof of the live Knowledge speed or answer result.
3. The provider can discover the actual embedding dimension on the first call.
   An initial configured dimension is only a hint for some embedders. Check
   dimensions against a real query and stored rows. Seed a same-length invalid
   vector in a private fixture as well as a wrong-size blob. A length check
   alone misses non-finite values. Explicitly distinguish mixed-dimension
   refusal from incomplete but resumable coverage.
4. Batching database reads must preserve each winning chunk and its order.
   Verify a document with multiple chunks whose first chunk is irrelevant,
   missing-chunk fallback, equal scores, stale graph evidence and a restrictive
   workspace. Revalidate after inference. An exclusion must never be undone to
   fill a result limit. Keep native GPU batching experimental unless paired
   tests on near ties and real candidate sets preserve the required output.

The retrieval work is acceptable with measured evidence, no change to ranking
or candidate budgets, and inspection of the final serialized answer input for
all twelve questions. A speedup that silently drops or downgrades a provider
fails that comparison.
