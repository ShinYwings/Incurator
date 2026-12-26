# Preserve live evidence throughout the graph refresh

## Why the current retry cannot finish

An immutable snapshot had 566 active reports for 470 community keys and no
L4 layer. Three reports cite seven missing spans, including a report with
prose. It blocks L4 even on a partial run because the synthesis snapshot
requires every ready report's evidence. All seven belonged to retired units
in discarded generations. A clean graph audit misses this defect.

Retiring a knowledge unit removes its claim support but can leave its
relation supports verified. Classification, report assembly and audit all
trust this status. A later rebuild can use old claims to admit a relation or
enlarge a report's citation set even when the same relation has good evidence
elsewhere. SYSTEM_BEHAVIOR §27.2 and §27.6 and SCHEMA §21.5 already require
live evidence. No new storage or prompt contract is needed.

## Rehearsal on two independent in-memory copies

1. Reconcile the 2,414 retired units with verified graph supports from 34
   sources through the existing source reconciliation function. This takes
   2.62 seconds, marks 7,560 supports stale and retires 353 reports. It leaves
   260 keys and 278 live rows, 61 exact prompt reuses and 217 pending calls.
   There are no missing spans. However 131 support rows still fail their
   evidence checks. Of these, 101 have obsolete lineage, 13 have obsolete
   lineage and invalid claim evidence, and 17 have invalid claim evidence only.
2. Starting over, identify each invalid support by its full primary key and
   transition the 7,691 invalid rows to stale together before one rebuild.
   The trial took 0.60 seconds after loading the copy. This leaves 1,578
   active relations, 2,035 quarantined and seven previously retired. It
   retires 379 reports and leaves 235 keys, 250 live rows, 45 with prose,
   44 exact reuses and 206 pending calls. Of the final rows, 187 retain their
   prior active IDs and 63 are new or revived. All 40 completed L2 sources
   retain live L3 coverage through 3,143 verified supports and 1,123 distinct
   spans. All report references resolve and
   no invalid verified support remains. Repeating the rebuild retires zero.
   Both experiments used copies in memory and rolled back. The live vault
   may have changed. Repeat the preview against its backup before writing.

The drop in active edges is substantial. Preserve history and quarantine
reasons. Never remove a valid sibling assertion, reassign an old assertion
to an unrelated current unit or invent missing evidence. Check how many
sources lose all eligible reports and report them as skipped where applicable.

## Proposed fix

- Under the existing graph publish transaction, select verified supports,
  their owning units, generations and sources in bulk. Build a second set
  of verified claim and span pairs with matching evidence and content hashes
  and the same source. Decode small JSON arrays in Python. Avoid one query
  per span and avoid requiring SQLite JSON functions.
- A verified assertion must belong to a current, non-retired, verified unit
  of the same source's authoritative generation. Require the current source
  lineage used by the production writer. Every cited span must belong to that
  unit and pass the fresh claim check. Empty and malformed bases fail closed.
  Mark only contradicted support tuples stale, using a strict successor of the
  affected revision times. Re-evaluate eligibility when future publications
  reassert a tuple. Never mark all supports of a live unit stale just because
  one of its tuples failed. Incomplete sync data must not trigger irreversible
  loss of good evidence on peers.
- Use a shared predicate for read-only audit and rebuild. Ensure unsupported
  relations cannot contribute to report grounding. Keep structural authored
  edges separate. Test a valid sibling, a retired owner, generation and
  source mismatch, missing and altered spans, changed lineage, peer clocks,
  rollback and repeatability. Some old graph fixtures omit claim ownership
  entirely. Distinguish those from real mixed or retired owners explicitly.

## Bounded execution and acceptance

The second rehearsal predicts 635,956 pending input bytes. The largest two
prompts are 191,823 and 57,483 bytes. The third is 5,322 bytes. Historical
mean prose length predicts about 345 KB for the final L4 request. Check the
actual serialized L3 and L4 requests against the provider transport, schema,
environment and context limits before submission. The local argument limit
is 1,048,576 bytes. No truncation or broadening the allowed citations.

Use the configured client and the production guarded prose function with
one worker per independent client. Start conservatively, cap at four and
stop dispatch on capacity, authentication, input change or cancellation.
Check every active report ID separately, including matching replica rows.
The old helper excluded all duplicated keys and the largest component.
On resume the exact rendered input hash and curation policy decide reuse.
Historical successful L3 calls averaged 11.74 seconds and the most recent
model averaged 13.59 seconds. The 206 calls would take around 40–47 minutes
serially or 10–12 minutes at four workers before contention and retries.
These are workload estimates. There is no invoice or current quota estimate.

After the worker queue drains, run the normal global finalizer to project
current reports, synthesize once, reconcile per-source statuses and
materialize search. Verify every L3 row has current nonblank prose, L4 has
nonempty nodes with the full corpus hash and cardinality, and cited spans
resolve. Check for obsolete generated projection files separately. The
global compiler writes current concepts but does not prune retired files.
Preserve user edits and avoid a blanket re-emission of other layers.
Finish vector coverage against the final search documents. Benchmark the
twelve original questions only after graph and vector writers have stopped.
