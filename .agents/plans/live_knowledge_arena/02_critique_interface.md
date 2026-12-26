# Graph review of scoped evidence selection

I accept policy filtering before the cap. The counterexample is independent
of query translation and should be covered even if all twelve prompts pass.
Three details matter after the full graph refresh.

1. A synthesis node stores every ready report as a generation input, but only
   a subset of spans as its explicit citations. Make the decision about
   source scope explicit and consistent between the global selector, explore
   primer and native fallback. Test a synthesis with one permitted citation
   and mixed upstream reports. If the graph route suppresses it for policy
   reasons, the same node must not be reintroduced by fallback. Keep emitted
   citation lists exact. Never expand them to every input as a way to enforce
   scope.
2. The rehearsal leaves 250 live rows under 235 keys. Do not charge filtering
   the same row twice when fallback revisits an excluded graph document.
   Preserve distinct replica identities when testing candidate counts.
   Check the fully excluded graph plus a successful fallback with its own
   exclusions. The current fallback assigns rather than adds its exclusion
   count. The final scope pass reaches the individual span query again, so
   exercise every path under a lowered SQLite variable limit.
3. Explore records memory paths before filtering. Even after clearing the
   final identifier list, out-of-scope paths may already have become durable
   query-associated rows. Inspect whether any retrieval or diagnostics can
   recover them through the query hash. If so, filter before recording.
   Require an empty memory-path identifier list when every path disappears.

Freeze candidate order and the exact derived query for timing comparisons.
Measure the additional span lookup separately. Use nonempty provider output
and a verified source locator to score answer support. Mark missing evidence
as missing even if a model independently supplies the correct equation.
