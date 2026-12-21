# Critique on graph recovery and natural-language evidence
Date: 2026-12-21 | Agent Persona: L1 and L2 ingestion reviewer

## 1. Vulnerabilities & Flaws

Graph retry can turn one malformed output into several paid failures. A child
with no valid span must not inherit the parent source's entire span pool.
Replayed children need the same per-child allowed IDs and endpoint identity
as fresh children. A fallback keyed by a batch number or a different split
point risks replaying incorrect evidence after a source change.

Reconciliation currently reads every non-retired unit for a source. A
discarded generation or an unselected generation-less resume row can then
look like a prior stable claim. A post-reconcile query for every unit of
the new generation also includes carried-forward claims the graph extractor
never saw. Either mistake can falsely attribute a relation.

A verified claim can depend on multiple spans. Verification need not imply
that the first cited span contains the query's particular formula. A loose
math match risks turning unrelated neighboring prose into apparent support.

## 2. Suggested Alternatives

Bound retries to one deterministic split on an unreadable result. Preserve
the parent cache and independently verified child identities. Guard
validation and capacity errors. In the live compile, remap only the explicit
verified candidate substitutions to previously served stable IDs. Never
reconcile discarded or pending historical rows as authoritative claims.
Keep the full diagnostic audit visible.

Use scoped source IDs, validated revisions and ordered notation to select
L1 excerpts. Include claim and source as distinct items. Test identical
equation titles and mismatched signs under a strict workspace lens.
Keep all private snapshot observations outside the checked-in plan.
