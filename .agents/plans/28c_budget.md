# Plan 28c — keep qualifiers when a longer quotation exceeds the budget
## 1. Objective
Restore compact admission in the example captured at d9fae9c8.
## 2. Explicit Non-Goals
No new public, persisted or prompt fields. No truncation of arbitrary text.
## 3. Strict Quality Conditions & Release Gates
Test both modes with full, compact-only and insufficient tokens, and no item
slot. Verify original IDs, locators, charged cost and omission preservation.
## 4. Locked Design Decisions (Arena Consensus)
Both reviewers prefer a transient field carrying the exact verified
quotation. Keeping it on the evidence item prevents mismatched sources.
The independent reviewer required that the anchor already be selected and
the condition fresh, with a free item slot. The lead requires replacement
on admission only. Preserve the full original on omission. Do not mutate
the ranked pack. Keep existing visibility and page verification.
## 5. Scope Exclusions & Stop Conditions
No larger budgets, extra retrieval, changes to source text or hidden links.
## 6. Evidence Ledger
The longer preview passes source verification but can spend more than
the remaining allowance. A direct text substring has already been verified
during retrieval. Use that proof within the same invocation only.
## 7. Execution Phases (Follow TDD and CI at each phase)
Update specs and guides, add a failing service test, fix, review and run
all local gates. Keep performance comparisons on the normal budget.
