# Critique on math retrieval and source pairing
Date: 2026-12-21 | Agent Persona: Lead architect

## 1. Vulnerabilities & Flaws

- The label “Equation 29” can occur in several papers. A paper's $J$ can be its Jacobian in one section and its objective in another. Matching a symbol anywhere on the same page or picking the highest BM25 number match silently attaches the wrong definition. Two missing section identifiers do not establish shared context.
- Pairing solely by title, projected filepath, or DB row order is unsafe. Several spans share one projection, repeated headings are legal and identical text reuses a hash. Distinct L2 units may share a span.
- A context pack with an equation at item 13 still loses it at the plugin's 12-item cutoff. Alternating an entity between a verified formula and its explanation can also consume the space needed by the explanation. Conversely, admitting only a definition when the expression exceeds budget cannot substantiate a formula.
- Public search currently lets HybridEngine persist its own hits. Prepending math after persistence gives the caller and the QTR different answers. Scoping only after the final result limit lets excluded matches displace admissible ones.

## 2. Suggested Alternatives

- Use the explicit equation label, structural match and any supplied source identity together. Keep distinct allowed candidate sources visible when unresolved, mark ambiguity and never borrow a definition across them. Compare exact case-sensitive math tokens in delimited expressions. Treat $A_i$ and $A_{i}$ as equivalent only for a single subscript token and preserve exponent and operand order.
- Pair with at most one explicit symbol definition in the same source and proven section (matching nonempty toc_id, otherwise unambiguous heading), respecting page boundaries when present. Require the literal symbol plus a definition cue. Decline conflicting definitions or missing provenance and preserve independent span IDs and locators. Never infer adjacency.
- Apply KRS to whole candidates before selecting pairs. Lead with the exact passage and its short explanation as two separate items, then interleave remaining native hits with graph items in their original relative orders. Test formula-only budget, ambiguity, spending and omissions under normal ContextService admission.
- For direct math queries defer engine persistence and persist the final order exactly once using the existing trace schema. Respect persist=False for context packs. Retain the engine's original ranking fields as diagnostics and explicitly account for the structural additions. Avoid changing the D2 engine or running a second model pass.
