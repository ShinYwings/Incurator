# Critique on ingestion and QA proposals
Date: 2026-12-21 | Agent Persona: Graph compiler and provenance reviewer

## 1. Vulnerabilities & Flaws

- **Ingest.** Bulk span registration must preserve the first location and loss metadata for repeated text across pages. `INSERT OR IGNORE` would also mask malformed rows or primary-key collisions. The staging transaction must commit before any graph client operation, including a capacity deferral. A validation failure halfway through should leave every candidate generation-less and adoptable, with no lock held by the recovery handler. In `compile_source_l2` a second, existing hazard comes after a successful validation. `reconcile_source` can copy a verified candidate onto an old ID and retire that candidate, while graph support still names the retired ID.
- **QA.** `validate_claim_support` writes a verified contextual row for *every* other resolved span when a claim passes. A single equation in a contextual span can therefore be completely unrelated to the prose. `source_span_ids` or a verified contextual row alone do not license mathematical attribution. A search index can outlive its original generation or body. A bounded top eight must still respect an exact note, policy, direct query or excluded scope.

## 2. Suggested Alternatives

Use a targeted conflict clause and the same stored field serialization as the single-row writer. Test a duplicate on a later PDF page, a malformed late insert, an interrupted validation and a second writer during graph extraction. Emit a candidate-to-surviving-ID mapping as part of reconciliation, using only verified, actually matched replacements. Reject joining every carried-forward omission as an asserting claim. Confirm that a recompiled relation retains verified support under its stable ID.

For QA, start with the complete eligible hit, verify the currently authoritative same-source claim and evidence hash, prioritize primary or dedicated formula support, and require ordered matching tokens before naming an equation as the claim's formula. A contextual-only equation remains a candidate. Test unrelated secondary math, swapped signs, stale indexed formulas, discarded generations, a hidden span among many, and bounded behavior on hundreds of edges. Keep the literal evidence and the actual claim separately identifiable after packet budgeting.
