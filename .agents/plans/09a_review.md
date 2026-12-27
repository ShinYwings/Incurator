# v0.88.0 review implementation plan

Date: 2026-12-27
Status: Approved follow-up to plan 09 at 7f82b7cc. PR #233.

## 1. Objective
Address all five observed review cases captured in USER_REPORT.md before
adopting schema 15. The desktop reviewer proposes binding the visible
transcript to its accepted revision. The retention and migration reviewers
independently reproduced the lost conditional chat owner.

## 2. Non-goals
No operation may turn a text-only link into fabricated evidence. No
alteration to the chosen retention windows, sync precedence or old stamps.

## 3. Quality gates
TDD for same-ID prelaunch and late writes, corrupt winner protection, peer
evidence arriving after a chat, source projection refresh, independent
failure during fresh creation. Preserve legacy rows and consent boundaries.

## 4. Decisions and critique
Compare the loaded revision before minting a newer revision, including
rollback and pending sends. Rebind without discarding drafts. Reject
invalid sessions before ownership changes. Stage unresolved accepted
chat links only as conditional owners. A retention mark can yield to a
real incoming diagnostic. An ordinary tombstone still wins. Register only
the surviving trace inside this transaction. Reconsider portable identities
after a later source arrives without degrading preserved history. Keep the
first DDL and stamp in a transaction, including trigger initialization.
Retain strict rejection of existing malformed or unversioned data.

## 5. Boundaries
No live writes before verified merge. Do not rerun the consumed D2 holdout.
Changes to schema initialization must verify final initialized DDL parity.

## 6. Evidence
Reviewers reproduced each defect independently against dbb56fc9. The
platform failure precedes collection on pytest 9.2, reproduced locally and
resolved with the same absolute cache location as scripts/backend-check.

## 7. Execution
Update contracts, reproduce failures, fix the root paths, repeat local
checks and inspect both PR and push CI before release. Record verification
and archive this addendum before merge.

### Release-boundary checks

Review found the old updater only copies three files. Document the complete
installer, distinguish a missing binding from an unreadable chat, and test
the failure before loading. Check that Codex TOML arrays preceding the
command do not hide a configured tool server. CLI cleanup must report
actual receipt bytes from the locked age and manual deletion passes even
when both kinds are present. Include an age-only case and do not count
a receipt twice.
