# Acceptance record, PR 218

The benchmark uses no evaluation holdout and writes nothing to the user's
vault. The isolated SQLite working copy was frozen before selecting questions.
No private text or identifiers are in these tests, this report or the PR.
The release can be reverted at a1907dd6 with no schema migration.

## Retrieval and answers
Twelve Korean questions about mathematical notes were selected by reading
the sources, then held fixed before the baseline. They contain no note
title, link, equation, or supplied English translation. Each has one
target source and one or more acceptable original equation spans. Test the
actual context service on the local route with a 16,000-token budget, then
inspect the first twelve items as in the provider formatter. The target
note must appear in the locator. Match an ordered source equation in the
detail and require the selected original span identity for L1 credit.
A nearby concept or citation in a claim alone earns no original-span credit.

Same lexical and vector settings on both sides. The local Qwen3 embedder
used the existing partial index. Excluded query generation and neural
reranking from both runs. A full CPU reranking probe was stopped because
even the first request exceeded the practical test window. The experiment
does not estimate the latency or quality of a live provider configuration.

- Lexical baseline 10/12 notes, 1/12 formula bodies, 1/12 original spans.
  Updated 10/12, 4/12 and 4/12.
- Hybrid baseline 11/12 notes, 3/12 bodies, 1/12 original spans.
  Updated 11/12, 7/12 and 7/12.
- Six paired answers with local Qwen2.5 3B, fixed context budget and
  instructions, no answer key exposed. Citations to the required equation
  span went from one to three. The model can still omit relevant math,
  prefer a special case or make a TeX mistake. These counts measure source
  identity, not correctness of each derivation. Production provider and
  user Knowledge settings were not changed.
- Independent diagnostic queries constructed from indexed prose without
  the filename or notation are favorable to the indexed explanation.
  At 1,600 tokens, L1 ID inclusion rose from 1 to 80 out of 110 derived
  claim probes and 1 to 22 out of 28 Korean prose probes. Keep these
  separate from the independent questions above.
- Remaining gaps include an actual moved source whose recorded span path
  differs from the registration, sparse prose and ambiguous long sections.
  Never waive path or provenance checks solely to raise recall.

## Graph construction
The isolated global audit went from 2,796 DB opens to 5, measured 14.5 s
and 0.10 s on individual local runs. All 22 historical lint findings and
46 broad fallback diagnostics retained. All 25 previously audit-blocked
sources passed this gate on the copy. No claim that all 25 can finish a
new live ingest. Replayed stored payloads of two PDFs and two Markdown
sources with current validators and a rolled-back graph write. The largest
case covered 8,692 spans, 18 completed batches and 324 relations on 673
pages. No provider regenerated the entire source.

Controlled synthetic checks used 6,000 paragraphs in one Markdown document.
Registration used one connection, staging validation used 24 groups, and
the interrupted run reused all 11 extraction responses. A separate 5,358
claim graph test exercised 75 initial batches, one malformed output,
failed repair and two validated children. All 76 successful outputs were
reusable with zero provider calls on replay. Model latency excluded.

## Research and review
[MaRF](https://aclanthology.org/2026.findings-acl.1277/) studies complementary
formula and text representations. We use verified links and ordered math
checks on the existing corpus. [DocNavRAG](https://arxiv.org/abs/2608.01565)
and [DocTrace](https://arxiv.org/abs/2606.10921) motivate using the source's
own structure for selective expansion. This implementation does not train
their models or claim their benchmark numbers.

The official code-review command failed with expired OAuth. Applied the
existing waiver. Three independent reviewers inspected each other's work
against the project rules, shallow bugs, history, prior PRs and comments.
All six cases in 04_review.md reproduced, corrected through red tests and
rechecked independently. Reviews and implementation did not touch the
independent lifetime checkout, output.md, the held evaluation or user data.

## Gates
Local backend 2,238 passed, 6 skipped, 4 expected failures. Ruff clean,
mypy clean on 137 files. Root and plugin Vitest 1,690 passed, 3 skipped
each. TypeScript, build, prior long-context probes and testbed CLI status
passed. Final six inference inputs byte-equivalent in record id, summary
and detail to the local answer-probe run after the follow-up fixes.
