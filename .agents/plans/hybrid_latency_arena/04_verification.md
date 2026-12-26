# Review and verification

The repository code-review command was invoked on PR #223 before CI and
again on revisions. The CLI could not authenticate. The recorded alternate
review procedure applied. Reviewers checked other authors' work against
CLAUDE.md, implementation errors, prior history, earlier guidance and
comments. Confirmed issues were recorded using the user-report and plan
process. Each was reproduced independently or by a failing test.

- Linked report reads now share eligibility checks across materialization,
  selection, global evidence, L4 freshness and indexed reports. A failed
  claim hides its report even on a legacy row. Recovery restores visibility.
- Malformed IDs, excessive nesting and invalid Unicode cannot block sibling
  reports. Inspection remains available.
- Evidence selection covers the two gaps in the initial translated
  evaluation. A complete native group no longer pushes an independent
  display beyond the provider prefix. Translated-only traces are distinct.
- A second independent review reproduced both priority failures before
  their fix and verified closure including long displays and the positive
  case. No new high-confidence introduced findings.
- Python suite passed before the last priority refinement. All 129 affected
  tests passed after it, as did Ruff, mypy and the testbed operations.
  TypeScript, Vitest and the production plugin build passed. D2 remained
  sealed. The original holdout measurements and run count are unchanged.
- Private paired checks froze only model outputs, verified all reranker
  inputs and compared every returned hit field in alternating orders.
  Provider and model time were excluded from that comparison. Do not
  infer the same percentage gain in total sidebar time.

No vault contents, assistant output or machine-specific configuration
are in the changeset.
