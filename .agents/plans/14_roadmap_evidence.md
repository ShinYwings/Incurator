# Evidence ledger for v0.84.0
The checked-out baseline 5bda040e runs schema 14. Actual user settings
show Knowledge off. Do not toggle it. The static DB copy has 42 Markdown
sources and seven PDFs including six references. All 11774 spans lack start
offsets. The active complex_math_backprop testbed has a ResNet brief.
Scratch work stays private and local. No production file ingestion or edit.

Before code, sample 40 distinct inline or display equations containing an
equals sign and 40 path/heading pairs from indexed Markdown, sorted by SHA256.
Use public search with lexical mode, inference and persistence off, eight
results, exact source-span id membership as the oracle. The pool has 364
formula strings and 573 link targets. Top 1/8 counts are 9/13 and 23/29.
This tests literal source recovery, not open-ended question answering.
Median ms 1.35 and 64.98. Reuse exactly these probes after changes.

## Final acceptance
- Same probes after the review changes. Formula top 1 and 8 both 40/40,
  link top 1 and 8 both 40/40. Median 18.16 ms and 77.22 ms on the
  last unloaded run. This is the additional cost of structural checks
  and result projection. Not a comparison against a running Cursor IDE.
  Raw private records and queries are excluded from this record.
- ISOLATED testbed copy. ResNet starting-knowledge section found via both
  direct lookup and MCP search_curator with one new trace. Verified a
  separate synthetic reference retains its Zotero URI. No PDF copy.
- Natural English local question with no dollar delimiters found a
  standalone projection equation and its definition. Both vault locators
  reached the synthesis block. Separate synthetic Korean question through
  the context service, actual TypeScript provider formatter and the
  Obsidian profile with gpt-6-astra distinguished two conflicting meanings
  of J in same-named notes. Correct codeword and both source ids, no tool
  events. Both handles verified before synthesis. These are smoke checks.
- PR #217 official code-review invocation failed with expired OAuth.
  Per recorded user waiver, three independent reviewers checked others'
  changes against project rules, shallow bugs, history, prior PRs and
  comments. All reproduced findings from 04_review.md now have regression
  tests. Fixes in b01bb73c, 2ed50ce0, 7ad7dc58 and 41fb3bbd.
- Local backend 2159 passed, 6 skipped, 4 expected failures. Ruff and
  mypy clean. Root and plugin Vitest runs 1690 passed, 3 skipped each.
  Plugin tsc, build, long-history and long-note regression probes clean.
  VAULT_ROOT=testbed status ready. Runtime metadata and active plugin
  verification follow merge. Original vault root preserved.
