# Exact retrieval and canonical graph lookup
2026-12-27 · Retrieval / schema guardian

Keep the same current-document and chunk predicates, model, SQLite traversal order,
all dimensions and one float32 dot product per candidate. Benchmark a cursor packed
into a single matrix with bounded temporary blobs, together with connection-local
read tuning on an isolated DB. Avoid persistent vector caches whose generation
cannot be proved across WAL writes, swaps and fresh CLI processes. Reject invalid
query norms and invalid rows before ranking. Retain explicit degradation. Resolve
name matches through redirects in one SQLite snapshot, deduplicate before the
limit, stop on malformed chains and keep raw inspection/reversal intact.

Prove scoped/unscoped, tied and changed-vector behavior, literal score parity,
memory and elapsed deltas on a private snapshot, malformed queries and matrices,
multi-hop/reversed/cyclic aliases. No migration or evaluation-set reuse.
