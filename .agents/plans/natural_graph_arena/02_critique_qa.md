# Critique on graph recovery and source registration
Date: 2026-12-21 | Agent Persona: Retrieval architect

## 1. Vulnerabilities & Flaws

Graph recovery must distinguish failed parsing from valid JSON rejected for unsupported spans. Retrying the latter on smaller batches may mask a provenance defect. The existing fallback to the full source span list when no unit has citations is particularly risky after a split. Equal entity names in different traces cannot resolve a relation across children. Graph staging must never turn one successful child into a partially served graph. A recovered relation can otherwise make a plausible but wrongly sourced answer.

Bulk registration still keys by source and content hash. Equal equations on several pages must preserve the existing first occurrence. A mapping keyed solely by the hash or an unconditional update on conflict would change the section used to attribute a formula. A long write transaction during validation becomes a bottleneck for concurrent context traces if it includes provider work or source parsing.

## 2. Suggested Alternatives

- Split only a final parse failure with independent valid child scopes. Use deterministic rendered hashes, validate cached span membership against each child, resolve endpoints by trace and canonical name, and retain the original publish barrier. Test cancellation after one child and a replay with one child containing out-of-scope references.
- Reconcile only explicit candidate-to-survivor substitutions. Assert that a relation's new support ID still belongs to the same source and a served generation. Keep the full audit visible for orphaned data.
- Preserve source-scoped deduplication, first page and section metadata, multiplicity and ordered returned IDs. Assert the same text in different sources has distinct IDs. Restrict locks to database work. Include an overlapping reader and an independent writer during graph calls in synthetic checks.
