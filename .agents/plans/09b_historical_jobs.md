# v0.88.0 historical schema 14 verification

Date: 2026-12-27
Status: approved follow-up to PR #233. Initial report in c5ea6901.

## 1. Objective
Rehearsal rejected a valid schema 14 database at ingest_jobs. Its four
bookkeeping columns appear after finished_at. Validate and support that
known first-party layout while retaining all data and descriptor checks.

## 2. Non-goals
No generic schema normalization, job table rebuild or legacy schema bypass.
No changes to the peer exchange format or Syncthing filters.

## 3. Quality gates
Reproduce the earlier ADD COLUMN sequence. Check nonzero counters, timestamps,
a linked event, the sentinel source and the exact layout after adoption.
Reject altered defaults, foreign keys and a third order. Exercise both local
private copies and verify the originals remain unchanged before live adoption.

## 4. Decisions and critique
Database review traced 9b540cb9 and f8b40be3^ to the additive path plus the
foreign-key removing rebuild. Sync review independently confirmed the table
is machine-local, queries use names and all full rows are read as mappings.
Both rejected allowing all permutations because this would also loosen checks
on virtual tables. Derive only the alternate order from current descriptors.
A source FK on jobs would reject global jobs with source_id zero.

## 5. Boundaries
Mac and Linux share a synced vault. Install the same full artifact separately
and migrate the two independent machine databases. Preserve local settings,
use a private backup for each device and keep the original file sync rules.

## 6. Evidence
Both previous CI runs for 5f7548ea passed. The defect occurs on Linux's
older upgrade path with a valid 14 stamp and clean foreign key checks.

## 7. Execution
Document both layouts, demonstrate failure on a legacy fixture, implement
the narrow verification, repeat local gates, review, CI and adoption checks.

## 8. Verification

The new valid fixture failed before af309796. All 18 migration tests pass.
Independent in-memory review of the upstream CREATE and ALTER statements
validated both orders with live job and event rows and a subsequent global
insert. It rejected source foreign keys on both schemas, reordered counters,
a changed default and a reordered FTS shadow layout. An independent FTS
probe reproduced failed inserts despite passing SQLite quick and FK checks
if shadow columns are reordered. All other table ordinals remain strict.

Both private device copies passed full adoption, old-column comparison,
row-count, integrity, owner, saved-chat and schema 14 recovery checks.
Cross-import dry runs had no rejected rows or missing prompt references.
The review command again failed with expired OAuth. Independent review of
af309796 and bc307cee found no unresolved regression.
