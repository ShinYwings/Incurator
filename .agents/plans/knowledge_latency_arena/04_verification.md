# PR #224 · v0.85.6

## Review

The requested code-review command returned login required on both the
initial PR and the reviewed fix series. No credential changes. Used the
standing independent review path. Reviewed repository rules, shallow bugs,
history, previous PR guidance and code-comment contradictions. The reviewers
reproduced worker-start failure, custom repositories with identical model
filenames, and a transient lock during an early SQLite read. Captures in
8226c40a and d8218ca6. Guards and regressions in 71193bb0, 42c9f643 and
59bf15ae. Independent verification repeated the scheduling, custom repository
and actual shared-memory lock probes successfully after the fixes.

## Timing method

Keep private records out of Git. Run the same 12 queries as new subprocesses
against the prior commit's Python backend, then use the installed sidebar's
Knowledge builder with the release backend. Same vault, model choice, effort
and token budget. The prior baseline is CLI-only, the installed path includes
the handoff. No concurrent answers during fetches. Compare this separately
from the historical run that overlapped answers. Check all source equations
and note links, then independently replay the original engine inputs to
test ranking equivalence.

## Evidence

Both code paths successfully classified all twelve questions. All twelve
fresh prompts included the intended source equation, ID and primary note.
The median fetch fell from 16.31 s to 14.29 s on the same machine, with
5.74 s to 5.19 s for derivation. Native engine time was roughly flat.
Total wall time benefited from overlapping model preparation with the
classifier. These measurements do not establish an improvement on other
hardware or account tiers. No persistent query cache, candidate reduction,
index change or note edits.

Final backend suite 2,555 passed, 6 skipped and 3 expected failures.
Plugin 1,757 passed, 3 skipped. Ruff, mypy, TypeScript, production build,
testbed CLI and MCP smoke passed. Ran real Korean answer generation from
the installed Knowledge prompts. Independent math and source review passed
12/12. All 18 wikilinks and 17 anchors resolved through Obsidian. Original
model and all plugin settings verified against the pre-test snapshot.
Merge still requires the full fixed-input comparison and remote checks.
