# Evidence selection and acceptance

## Observations and failure

The initial vault inventory identified three different reading tasks. Math
notes need an exact expression and its assumptions. Paper references and long
code notes need a passage and supporting detail that may be far apart. Korean
workspace notes have links, changing statuses and tasks whose meaning depends
on the current project. A standalone equation test covers the first task only.

I reproduced a scoped selection defect in isolated SQLite with eleven L3
reports. Ten excluded reports outranked one allowed report. The global route
returned zero items, ten policy exclusions and one report omission. The allowed
report was never considered. A report with no backing spans could also win
under the same include-only policy, although scoped native search would reject
it. The cause is the order in retrieval/evidence.py. The report and synthesis
helpers take their limits before policy filtering, and global fallback checks
the list before removing inadmissible evidence. More ready L3/L4 rows make this
path important. This example does not establish a failure on the twelve
original questions.

## Minimum change

1. For a restrictive source policy, determine eligible graph records from
   their full backing span sets and registered paths before applying the
   existing L3 and L4 caps. Resolve distinct span IDs in bounded batches.
   A record with unknown provenance cannot establish source membership.
   Preserve all-or-nothing treatment of mixed records, NFC checks, current
   layer validation, ranking and existing limits. Open policies retain their
   current behavior. Reuse this selection for the explore primer.
2. If neither L3 nor L4 supplies eligible evidence, invoke the existing
   scoped global fallback with the raw question, derived terms and policy.
   Keep excluded counts separate from eligible over-limit counts. Rebuild
   every provenance list from the surviving items, including an empty list
   when every memory path was excluded. No discarded identity belongs in
   response items, expansion handles or retrieval diagnostics.
3. Before implementation, add synthetic failures with a valid report at
   rank eleven, a valid synthesis at rank seven, mixed and ungrounded sources,
   an entirely excluded graph and a surviving permitted literal source.
   Check both counts and identities. Test open policy, explore, stale graph,
   Unicode paths, and a filter spanning more IDs than SQLite permits in one
   statement. Recheck the final provider prompt as well as backend rows.

## Acceptance in order

1. Finish refresh and verify the deployed version, matching live model,
   Knowledge status and current index coverage. Freeze the expected sources,
   exact span IDs and full displays against the pre-run reference privately.
   Preserve the original twelve independent Korean questions. Use fresh
   isolated message objects with no tabs, pins, history or auxiliary tool
   reads. Exercise the loaded sidebar's real fetch and prompt serialization.
   Require one successful fetch per question with a distinct new trace.
   Record failed attempts and retries separately. Run the configured answer
   model independently with the exact prompt and verify successful termination.
   This measures retrieval, prompt assembly and answers. It excludes the Send
   button and streaming interface.
2. For each of twelve, verify the expected source identity, exact span ID and
   full expression together in a visible item and the serialized prompt.
   Normalize Unicode and insignificant whitespace only. Report the rank in
   the first twelve rendered items, separately grade the mathematics and key
   assumptions, resolve file and heading links, and check each cited passage
   supports the linked claim. Preserve the prior twelve successes. A nonempty
   answer, a matching path or a correct uncited formula alone cannot pass.
3. Exercise synthetic held-out cases separately. Include a Korean follow-up
   whose subject is in the previous turn, a switch to a different project,
   a superseded task, a cross-note link, a remote code caveat, a paper result
   with a page citation, and a missing answer. For the agent path test
   retrieval, expansion and verification against the same snapshot, then a
   changed snapshot. Measure ordered tool calls, support and token use. Keep
   private inputs and detailed traces outside versioned artifacts.
4. Measure the actual client fetch, full message assembly, response and retry
   time separately. Plugin query derivation precedes ContextService timing.
   Embedded engine time excludes model initialization. Record route, fallback
   and expansion status per trial. Use the same corpus, settings and derived
   input in paired offline comparisons. Report the live range and median
   with any contention separately. Avoid attributing refresh effects to code.

## Basis for the checks

- Reasoning-intensive retrieval includes math and coding. Evaluate confusing
  near matches and paraphrases. [BRIGHT](https://arxiv.org/abs/2407.12883)
- Research paper QA benefits from separate answer and supporting passage
  annotations. [QASPER](https://arxiv.org/abs/2105.03011)
- A citation can resolve and still fail to support a claim. Measure coverage
  and irrelevant links separately. [ALCE §3.3](https://arxiv.org/pdf/2305.14627#page=4)
- Distinguish Korean-to-Korean from Korean-to-English retrieval.
  [MIRACL](https://arxiv.org/abs/2210.09984) and
  [XOR QA, Table 5](https://arxiv.org/pdf/2010.11856#page=7)
- Contextual rewriting increased BGE-base 1.5 recall at ten from 0.38 to
  0.47 on a conversational benchmark. The local retriever receives the
  latest question and optional selection, while the generator gets history.
  Test both stages before changing how a follow-up is formed.
  [MTRAG, Table 3](https://arxiv.org/pdf/2501.03468#page=6)
- Fixed corpora, verified support and distracting records isolate tool
  retrieval from generation. Temporal updates and abstention need separate
  tests. [BrowseComp-Plus](https://arxiv.org/abs/2508.06600) and
  [LongMemEval](https://arxiv.org/abs/2410.10813)
