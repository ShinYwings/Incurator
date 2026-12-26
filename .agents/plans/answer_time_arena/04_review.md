# Review and release evidence for PR #225

The repository review command required login both on the first PR and
on the corrected head. No credential access. Per standing permission,
independent reviewers checked the repository rules, new regressions,
prior PR and Git history, schema and comments. They reproduced four
cases. Provider failure leaves a guess rather than a positive verdict.
A temporary test volume may differ from the startup volume. Database
growth between raw and expanded searches could grant a late hint. A
failed encoder can finish during the hint and leave an abandoned scan.

Captured in 6f68db30, 1d6b94c6 and 3e945b18. Corrected through bcc2b793.
Independent probes verified normal fallback retrieval without hints,
one-shot admission, both volume outcomes, no delayed expansion hint,
and no SQL on a failed encoding after the hint. Identical score layout
and query budget. Re-armed only the affected engine file hash without
running the consumed D2 holdout. No new persistent contract.

The unchanged installed version ran the twelve Korean turns with fresh
derivation and a separate ephemeral answer per serialized Obsidian
prompt, sequentially. Baseline median 32.81 s. Every target was present.
Keep all vault-specific findings and prompt data in the local cache. Gate
merge on live answer validation, matching fixed-input ranks, and green CI.

Local gates passed. 2,575 backend tests passed (6 skipped, 3 expected
failures). 1,759 plugin tests passed (3 skipped). Ruff, mypy, TypeScript,
production build and isolated testbed CLI/MCP checks passed. Installed
0.85.7 and verified the loaded sidebar, active model and Knowledge toggle.
