# v0.82.10 Master Implementation Plan, Linux verification amendment

2026-12-16. Approved through independent provider and history review.

## 1. Objective

From [USER_REPORT](../USER_REPORT.md)

- PR #211 CI [sandbox verification](plans/10_provider_sandbox.md).
  test_the_real_profile_allows_the_vault_and_refuses_everything_else
  failed on Linux. AssertionError: the CLI escaped into the system temp dir,
  assert 0 != 0, open('/tmp/.incurator-sandbox-probe', 'w').write('x').
  Check the actual host and child view of the path and nested process writes.

## 2. Explicit Non-Goals

No runtime profile changes, permission grants, skipped tests or CI exemptions.

## 3. Strict Quality Conditions & Release Gates

Prove direct and nested vault writes appear on the host, a visible home
sentinel resists writes, host temp content survives both OS profiles, and
reads continue to work. Validate profiles locally and in both CI jobs.

## 4. Locked Design Decisions (Arena Consensus)

PR #194 introduced Linux private tmpfs and the macOS-specific assertion.
The history reviewer found that write success alone misses a hidden vault.
Both reviewers identified false denial if pytest's simulated HOME under
/tmp is invisible. Use a disposable host-visible HOME under /var/tmp on
Linux. The provider reviewer challenged test-only bind mounts. Keep the
real profile untouched and use a host sentinel rather than checking exit
status alone. Require Linux private readback and macOS write refusal.

## 5. Scope Exclusions & Stop Conditions

No changes to user HOME or production configuration. No test-only grants.

## 6. Evidence Ledger

Failures on 49711383740 and 49711390718. Both reported the same assertion,
2051 passed. Schema and vault unchanged. Rollback 912d6fe1.

## 7. Execution Phases

Document the contract, correct the regression test, check both platforms,
repeat full validation and PR review.
