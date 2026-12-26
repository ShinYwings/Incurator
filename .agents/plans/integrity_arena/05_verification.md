# Plan 23 verification · PR #226

The three independent planning proposals, cross-critiques and defenses
are in this directory. The first review and a second attempt to run
`/code-review:code-review 226` both stopped at the login prompt. No
credentials were changed. Under the previously recorded exception,
three independent reviewers covered repository instructions, bug
reproduction, history, prior PR guidance and comment consistency. The
named review tool did not complete. See 04_review.md for the cases.

- c78cba73 checks projected content when the title or claim changes
  while linked spans survive. Valid clipped excerpts still verify.
- 50013086 propagates partial and total vector loss for the requested
  scope and retries unusable Metal normalization on CPU.
- f82e71c5 protects fallback sessions following tombstones, marks
  interrupted answers, binds the item cap to the verified launcher and
  limits historical ID hints to the originating conversation and vault.
- e618bb0b checks current support before reporting recorded conflicts.
  Verification covers recorded links and direct dependencies only.

Local regression gates include UTF-8 boundaries, save and cancel races,
snapshot and scope tests, evidence labels, redirect handling, vector
parity, CLI and MCP smoke, backend unit, lint and type checks, plugin
unit tests, type checks and build. All six remote checks passed on
e618bb0b. The release commit requires a fresh remote run.

Twelve fixed synthetic probes on an isolated vector snapshot had
byte-identical document rankings and scores across 336,408 entries.
Eight interleaved process runs per implementation reduced median
load-and-rank time from 3.31 to 2.72 seconds and median peak RSS from
310 to 170.5 MiB on the test machine. This excludes answer generation.

The installed sidebar bench measures actual Send, first rendered model
text and completion with chat persistence. Three matching questions on
the prior build are the direct latency baseline. Separate CLI replay
times do not provide a comparable baseline. A measurement collision
interrupted one initial attempt, so it was repeated. The global
follow-up now identifies an earlier citation even if new retrieval
omits it. Private questions, answers, identifiers, paths and raw traces
are retained locally only.

All twelve original questions in the installed sidebar included the
reference source ID and complete target expression in model input.
Independent answer checks confirmed the twelve core conclusions. The
three matched questions reduced median retrieval from 14.14 to 10.91 s
and click-to-finish from 33.08 to 25.27 s. Across the twelve new sends,
medians were 11.60 s retrieval, 23.72 s first visible text and 26.00 s
completion. The slowest took 35.84 s. These are single live samples,
not a latency guarantee. Additional report, synthesis and historical
citation checks passed. Confirm the remaining live turns, model
restoration, ranking comparison and final gates before merging.

## Final acceptance before release CI

Rerunning the full backend suite on the last backend change passed
2,613 tests with 6 skipped and 3 expected failures. Ruff, mypy, CLI and
MCP testbed smoke passed. All 96 top records, ranking inputs and output
scores matched under fixed inputs. The active index was left intact.

Eighteen actual sends completed. Extended questions exercised report
and synthesis evidence, changed retrieval on a follow-up, conflicting
note text, another follow-up and missing facts. The agent consulted the
original files directly for the conflict and missing fact. All 216 selected
items passed the recorded-link check. A recorded-link check does not
infer arbitrary contradictions in prose. Restored the active and saved
model, original conversation, local configuration and vault. Knowledge
remained enabled.

P4g fixed rendering only. Independent review found boundary cases in
indented code, adjacent blocks and alias precedence. A further attempt
to invoke the named review command also required login. The corrected
build passed TypeScript, production build and 1,796 Vitest tests with 3
skipped. Replaying all eighteen saved answer bodies through the installed
renderer found all 27 expected anchors, files and requested subpaths.
All table rows kept the expected widths and none of the Markdown note
anchors were claimed by the PDF handler. No provider replay was needed
for the display change. The live time measurements precede that change.
