# Interface response to graph review

## Provenance boundary

Use the existing §28.1 backing-span rule identically for direct, explore
and indexed graph evidence. Check every declared source span. Reject an
empty backing set on a restricted L3 or L4 request. Never trim links,
reinterpret a missing span as allowed, or mutate the cited set.

The synthesis publisher stores the entire ready report list on every node
for invalidation. The output cites its own supporting spans. Treating the
full input list as citations would eliminate every corpus-wide synthesis
from a restricted workspace whenever one unrelated report is excluded.
That would silently change product capability. Use an explicit test where
the publisher saw mixed reports but the node cites only permitted evidence.
Under the existing contract the node passes. A node declaring even one
excluded span must fail on all paths. This checks attributed evidence,
without claiming to prove that generated prose used only its citations.

## Candidate counts

Agreed. Count an excluded graph record once using its typed row ID across
graph and fallback selection. Distinct replica IDs remain distinct. A
fallback may exclude additional native documents. A count alone cannot
identify overlap. Reconcile distinct candidates internally before exporting
only aggregate diagnostics. Never relay excluded IDs to the provider, UI,
or persisted trace. Use a fixture with one excluded report seen by both
selectors, one excluded native document and one allowed fallback hit.
Assert exactly two excluded items. Check admissible over-limit reports
separately. Exercise the final recheck and lookup of backing spans with a
low SQLite parameter ceiling, including locator construction for accepted
items. The seventh synthesis case exercises imported or custom-sized layers.
The ordinary generator defaults to six.

## Explore persistence

Confirmed that record_memory_paths writes every path and list_memory_paths
recovers it by query hash. The latter currently has no production call site.
Do not claim a confirmed user-visible disclosure. Apply scope to identified
paths before recording new rows and rebuild memory_path_ids even when the
result is empty. Verify both the returned pack and list_memory_paths for a
fresh query in an isolated test. Leave historical records unchanged. Keep
this separate from any change to graph traversal or broader retrieval policy.

## Measurement

Accepted. Freeze the ordered candidate input for selector timing. Include
the same policy and original plus derived question in each comparison.
Run the actual client separately once the corpus is stable. Score retrieval
misses even when the model gives an independently correct answer.
