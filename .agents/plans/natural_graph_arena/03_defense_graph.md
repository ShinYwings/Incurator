# Defense on graph retry, typed endpoints and audit scope
Date: 2026-12-21 | Agent Persona: Graph compiler and provenance reviewer

## 1. Vulnerabilities & Flaws

Both reviewers identified the empty-child scope hazard. The original whole-source fallback is necessary for callers with no spans, but applying it to a child would expand the parent's citation set. Parsed semantic errors such as undeclared endpoints must remain visible. A valid model shape alone does not establish a replayed result's citation integrity. Reconciliation can also attach fresh support to an unserved unit if it treats historical rows as previously published.

## 2. Suggested Alternatives

- Preserve the normal initial request. Recover only an unparseable result after JSON repair. Use at most one deterministic bisection into whole units and require both children to have nonempty source-local citation pools. Keep existing singletons, semantic rejections, provider exception rules and capacity checks. Report failure with the parent and child position. Neither half can publish independently.
- Prefer the exact parent, then inspect exact child keys for a resumed split. Validate cached output against the current contract and that batch's span set. Refetch invalid rows, retain a valid sibling and preserve each producing trace. Test a hard stop after the first child, a poisoned cache and zero-span input.
- Use a trace-local endpoint map and a complete set of resolved entity IDs for compiler output, retaining the historical name map for existing callers. An endpoint ambiguous within one trace cannot be attributed by last writer. Test both orderings of a repeated name under distinct types and verify persisted relation and cited source.
- Accept the reviewers' explicit candidate-to-authoritative remapping condition. Preserve failed gates for unexpected dangling rows. Keep the exact private measurements outside the tracked proposal. Aggregate diagnostics were shared with the lead.
