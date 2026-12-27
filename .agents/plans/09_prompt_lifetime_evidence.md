# v0.83.0 Execution Evidence

Date: 2026-09-14

## Before code

Rollback anchor: 1d614e06, shipped v0.82.7/schema14; planning anchor14b793f4.
Branch release/v0.83.0 created directly from master. Existing uncommitted work
is task-owned agent documentation only. Production DB/session data, settings
and last_root remain unchanged. Actual migration is not authorized by ordinary
startup; normal schema15 open must refuse old/nonempty unstamped DBs.

Three-document plan set: master09, B_lifetime_implementation_domains plus
independent domain05/08 records, and this ledger. Final independent review09
accepted core implementation; AGY and platform runtime gates remain before merge.

Native source choice1.4.0: Node-API8, matching platform-specific Python locks;
actual macOS Node/Python contention and process-death release passed. AGY probe
now discovered project plugin through --new-project; inherited sentinel reached
private MCP startup. Shortened tool naming/real call/isolation remain in probe.

## Verification pending

Docs-first target contract, failing tests, code, per-phase pytest/Ruff,
private adoption/rollback, full checks, supported-platform native qualification,
actual direct/CLI handoff, independent release review and remote CI. No phase
may infer that another component's mocked test proves cross-process delivery.

## 2026-12-27 resumed on release/v0.88.0

The isolated pre-change run reproduced seven transport failures, three GC
failures and three native runtime failures. TypeScript resolved with the
generated build manifest. The earlier approval and Arena apply to this
schema change. The user approved backup, verified rehearsal and then live
adoption. Do not use the service venv to run development checks.
