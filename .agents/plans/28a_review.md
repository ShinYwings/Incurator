# Plan 28a — PR #231 cross-review
## 1. Objective
Handle the review cases preserved in USER_REPORT.md at fbc88a55 and d08dda95.
## 2. Explicit Non-Goals
No additional public setting, new stored session data or silent tool downgrade.
## 3. Strict Quality Conditions & Release Gates
Prove a real queued save reconciles simultaneous tombstones and same-ID
replacement. Joined saves must not alias subsequent mutable state. Test
custom Obsidian config denial, public note access and prompt consistency.
## 4. Locked Design Decisions (Arena Consensus)
Independent reviews found the config path and send races in one another's
code. The provider reviewer favors a literal resolved config path, which
also protects linked storage. The session reviewer requires this alongside
legacy rules. Both favor reconciling a pending save with the commit, keeping
a detached active transcript receipt. A full second serialization would
erase latency gains. A blanket override drops newer pending changes. Keep
winning live references until the next durable merge so rollback still works.
The evidence reviewer flagged public collections caught by a hidden folder
instruction. Scope it to private records. Describe reference labels accurately.
## 5. Scope Exclusions & Stop Conditions
Preserve authorized current sources, switches and retryable drafts. Avoid
reading actual sessions in permission tests. Fail on invalid overlapping roots.
## 6. Evidence Ledger
Read-only prior PR and diff inspection. Native profile tests with synthetic
paths, real coalescer regression, immutable receipt, context tests and paired
guide updates. The prescribed reviewer returned a login error. Use the
standing alternative independent reviews without changing authentication.
## 7. Execution Phases (Follow TDD and CI at each phase)
Update docs, add regression fixtures and reproduce failures. Fix, re-review
and repeat local and remote gates. Rebuild and verify the installed bundle.

The same literal-path rule covers real vault names with trailing spaces.
Obsidian supplies a filesystem value, never trim it as a settings string.
When supplying location guidance, request only available note locators so
the shared Quick Query instructions work when line ranges are absent.
