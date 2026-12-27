# v0.88.1 — recover Unicode-equivalent Markdown during indexing

## 1. Objective
Use the registered Markdown path to reparse an NFC-equivalent historic
spelling on Linux. Recover complete passages and verified locators.

## 2. Scope
No PDF, transport, model, schema or storage contract change. Preserve
immutable source paths, content checks, query policies and vault files.

## 3. Quality gates
Reproduce the loss under case-sensitive file semantics. Reject ambiguous
paths, symlinks, duplicate owners and hash drift. Keep true move proofs.
Confirm both machines agree on indexed bodies and current chunk inputs.

## 4. Decision
Group by the registered path only when the stored Markdown spelling is
canonically equivalent, uniquely owned and unambiguous on disk. Preserve
source IDs and attestations. Use verified locations for display.

## 5. Verification
Run backend and plugin gates, installed native tests, private-copy Linux
reindex and cross-device retrieval and sync comparisons. No Mac reindex.

## 6. Risk
Changing a PDF proof would invalidate a distant exception. Keep that path
unchanged. Prioritize failing closed over selecting an unrelated alias.

## 7. Execution
Document the contract, prove failure, implement, review, ship the patch,
rerun Linux indexing and compare search in both workspaces.
