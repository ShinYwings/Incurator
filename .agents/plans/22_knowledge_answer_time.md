# v0.85.7 Master Implementation Plan

2026-12-26. Approved by the Arena. Request in answer_time_arena/00_problem.md.

## 1. Objective
Lower retrieval and generation latency from the v0.85.6 reference. Retest
all twelve questions in Korean with Knowledge on using gpt-6-astra. Restore
gpt-6.3-astra in the live sidebar and on disk.

## 2. Explicit Non-Goals
No output cap, reduction in reasoning effort, change in answer tools, loss
of details requested, retrieval budget cut, provider switch, schema change,
new stored prompt contract, saved answer cache, reindex or note edits.

## 3. Strict Quality Conditions & Release Gates
All twelve serialized prompts must contain the primary note and original
equation with its span ID. Check Korean answers independently and resolve
their links. Compare full ranked records on identical inputs. Report actual
sequential answer time separately from the prior estimate. Require local
checks, testbed smoke, independent review and green remote checks.

## 4. Locked Design Decisions
Guide direct Knowledge answers to start with the result and keep the
essential reasoning, assumptions and supplied sources. Expand as needed.
Use bounded read-ahead only on the first eligible prepared plugin vector
scan after admission. A child process must own its own file descriptor.
Protect SQLite locks and freshness. No user or temporary content from
that read enters SQL, model context or logging. Validate normal fallback.

## 5. Scope Exclusions & Stop Conditions
Stop and reassess if answers lose necessary caveats or evidence, repeated
or rejected queries trigger extra reads, or status and ranking differ.
Preserve every guard on stale databases and allow ordinary SQL errors.

## 6. Evidence Ledger
Baseline b6888de7 and installed 0.85.6. Archived v0.85.6 medians 14.29 s
fetch, 18.11 s generation and 32.18 s estimated sequential. Three native
paired trials yielded 3.28 s median for ordinary vector read versus 1.64 s
including the sequential child. A larger SQLite cache did not improve this
consistently. Preserve output.md, separate lifetime worktree, schema 14 and
production config. Back up release assets and original plugin settings.

## 7. Execution Phases
Document behavior in English and Korean. Add failing boundary tests,
implement, rerun focused tests, review and validate all gates. Deploy and
time fresh prompts and answers, compare fixed inputs and restore settings.
Archive verification, merge once green, and clean the completed branch.

## PR #225 follow-up from USER_REPORT.md at 6f68db30 and 1d6b94c6

1. Require a confirmed question for the optional disk read and keep tests
   independent of the device used for temporary files.
2. No change to fallback evidence, model reuse, command arguments or scores.
3. Cover positive, veto and both unclassified scrape outcomes, including a
   false guess on a real question. Verify one-shot and rejected model pairs.
4. Two independent reviewers reproduced read-ahead after a provider outage.
   Considered documenting this as allowed. Rejected that option because
   unclassified requests should not incur additional speculative I/O.
   Confirm admission only beyond the veto and only for derived questions.
   Arm the hint only after pair validation. Isolate fixture devices.
5. Stop on loss of ordinary fallback retrieval or any changed scoring.
6. Exact review findings at the two inbox commits above.
7. Specify the distinction, reproduce with stubbed provider events and
   synthetic file metadata, implement, re-review and run gates.

## PR #225 first-probe and completion edge cases, inbox 3e945b18

1. Consume the permission on the first vector probe even when serial.
   Do not start a speculative scan after encoding finished during the hint.
2. No ranking, projection order or non-hint behavior changes.
3. Test database growth between initial and expanded requests. Verify
   skipped and interrupted hints, one authoritative read after a valid
   encoding and no read after failure.
4. Both reviewers support claiming before the overlap eligibility check.
   Use the existing invalidation sentinel, never an empty list. Check the
   event even when the worker starts late. Keep the original retry path.
5. Reject any duplicate or abandoned read and rerun the score comparison.
6. See the original edge cases at 3e945b18. Only the lexical D2 engine
   fingerprint needs rearming. Do not rerun the consumed holdout.
7. Specify, test red and green, review, run release gates.
