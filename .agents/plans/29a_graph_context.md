# Plan 29a — resolve prior-work leads
## 1. Objective
Address the USER_REPORT graph review. A title and an author label
convey little about a mechanism. Favor descriptions relevant to the
actual original passages in single-paper Discovery.
## 2. Explicit Non-Goals
No stronger truth label, extra model, new index, schema, or fallback change.
## 3. Strict Quality Conditions & Release Gates
Reproduce title drift. Cover stale, mixed, missing and redirected
support. Check primary order, scope, Verify representation, expansion,
paired desktop acceptance and Plan 29 gates.
## 4. Locked Design Decisions (Arena Consensus)
Lead proposed a bounded shortlist via the existing search projection.
Runtime objected that a projection can name only the first cited source.
Workspace required preserving direct comparisons. Restrict new candidates
to a single named paper with unrestricted page scope. Recheck every
citation against its source and the canonical entity. Keep the existing
graph pool and decline metadata-only matches.
## 5. Scope Exclusions & Stop Conditions
No graph traversal reinterpretation, ranking by benchmark identity,
implicit new file access or admission across workspace boundaries.
## 6. Evidence Ledger
Several indexed entities on the examined PDFs also cited other sources.
First private replay preferred other publication titles in two cases.
## 7. Execution Phases (Follow TDD and CI at each phase)
Update behavior spec, add failing regression, implement bounded admission,
inspect topic drift and rerun the same verification as Plan 29.
