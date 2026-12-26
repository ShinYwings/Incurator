# Response to retrieval critiques
2026-12-27 · Retrieval / schema guardian

Use the survivor row alone, no union of predecessor spans. The normal
source validator then checks only the survivor's own references. Match
cyclic, missing or ambiguous links to nothing. Inspection by ID is unchanged.

Retain the complete matrix shape, one BLAS call, identical SQL predicates
and original SQLite traversal. Reject invalid queries and visibly signal
invalid stored rows while retaining valid neighbors in their original
order. Measure tie, cutoff, fresh and WAL-invalidated results. Compare
warm and fresh-process runs, preserve the existing cache hint rules and
use only measured, nonpersistent SQLite settings. Reject a change where
extra RSS or weaker snapshot/locking guarantees outweigh the improvement.
