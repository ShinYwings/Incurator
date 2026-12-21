# QA proposal for ordinary questions about indexed notes and equations
Date: 2026-12-21 | Agent Persona: Retrieval architect

## 1. Core Logic & Implementation

The natural-language path often identifies the right concept before it identifies the source passage. A local search can retrieve a verified L2 claim carrying the correct L1 span ID while none of its top results contains the corresponding source row. The existing definition helper only pairs an explicit expression or a top-ranked standalone equation. A source ID in the prompt cannot supply the missing source text.

Use the established graph traversal idea in SYSTEM_BEHAVIOR and SCHEMA §11 as a bounded, provenance-constrained passage expansion. Follow one claim-to-source edge. Avoid unrestricted entity propagation for precise lookups. Keep the current semantic search, English query derivation, choice of route, explicit note and formula handling, workspace filters and graph evidence.

    query the hybrid engine once, retaining typed hit identity
    filter complete candidates against the same workspace lens
    for the leading verified claims with direct source support:
        batch-read their own cited indexed L1 records
        reject wrong source, stale or truncated text, code and loss markers
        prefer complete equations matching the claim's ordered math tokens
        otherwise prefer source prose that supports the question's subject
        retain the claim and its literal passage as separate citable items
    if no verified claim supplies an equation:
        check whether the best directly relevant L1 prose hit has one display in its section
        attach that distinct indexed span as context when its provenance is unambiguous
    merge with existing literal, ranked and graph results before budgeting

- Restrict new expansion to ordinary local knowledge requests. Never override a failed explicit reference, source exclusion, false classification, Knowledge off or an intentional non-local route. Use the original question independently of any translation for intent. The existence of math in a linked claim is useful when a user asks about a relationship in prose, without needing a list of trigger words.
- Consider at most the existing first eight ranked candidates. Start with up to two distinct verified parent claims, bound backing ID work, and look up the small set in one indexed join using record IDs. Require the registered source path and span to agree after Unicode normalization, and validate the indexed body with the same completeness checks as literal search. Do not parse a source again or call a model for this step.
- Prefer a directly supported indexed equation with intact delimiters over a generated approximation. Require a matching expression or one unambiguous cited expression before presenting the passage as the mathematical source. If linkage is uncertain, retain support and formula labels and expose it only as a candidate. For a prose-only source do not invent an equation. Avoid arbitrary adjacent SQLite rows, first spans of long papers, or formulas merely sharing an entity, title or page.
- For a Korean explanation matching L1 prose without a citing unit, check the best ranked paragraph before entity expansion. Require a question-term match in the paragraph itself, allowing ordinary Korean particles, and one uniquely indexed display equation sharing the registered source, nonempty section identifier, heading and page. Keep the matched prose first and the related equation second with its own locator. Treat it as section context, never as an exact match. Skip broad, unresolved or duplicate sections, mixed source identity, unreadable evidence and weak lexical overlap. Test two equations in one section, another note sharing the same heading, unrelated prose and a note whose display is already included. Do not count hidden or stale equations as proof of a unique match.
- Place the supported passage beside its explanation early enough for the existing provider limits. Preserve higher-ranked normal hits, keep the stable order of alternatives and deduplicate identical L1 IDs without collapsing independent L2 records. Preserve healthy focused excerpts and graph loss or stale indicators. Keep the same locator, omission, verification and single parent trace mechanisms. Record aggregate counts only.

### Evidence and checks

Read-only private diagnosis used a disposable immutable SQLite copy. These are aggregate diagnostics from .cache/natural/qa_probe.py. They contain no private examples, source identifiers or filenames. Run with PYTHONPATH=backend/src and the repository development interpreter. The script uses lexical mode and no inference. To isolate evidence assembly, graph hydration is simulated from indexed bodies, then the ordinary 1,600-token fetch budget and 12-item provider ceiling are applied.

| Mechanism tested | Questions | Target note among first eight | Target L1 equation among first eight | Exact L1 ID in budgeted evidence | Formula text present in budgeted evidence |
|---|---:|---:|---:|---:|---:|
| Verified statement terms excluding unit title and heading | 9 | 9 | 0 | 0 | 7 |
| Verified statement and concept terms excluding note name, heading and math | 110 | 99 | 0 | 1 | 75 |
| Korean prose terms from sections with one display, omitting note name, heading and math | 28 | 28 | 1 | 1 | 2 |

In the second set, 90 queries led to a ranked record already citing the equation. The first two distinct display spans reached by verified units contain the target in 84 cases. In the third set, the leading L1 result is already in the correct section in 23 cases, and none of the first eight verified claims leads to a target equation. The two recovery routes address different failures. These estimates concern reachability before additional safety checks. Only 721 of 1,599 Markdown L1 records have current vector coverage in this snapshot, versus all 1,738 Markdown L2 search records. A vector-only remedy would leave some material behind. Probes derived from indexed words favor retrieval of those records by construction. They diagnose a mechanism and do not estimate answer accuracy.

Use synthetic regression pairs with wrong sign, wrong source, repeated heading, a mixed-scope claim, missing or stale L1 text, an unrelated equation, a clipped long graph duplicate, PDF parser loss, and no math. Verify the final prompt, original indexed expression, separate citation IDs, status labels, cumulative budget and one trace. Compare a separate human-style private query set before and after, keeping the same query text, retrieval mode and budget. Measure note rank, source passage rank, formula survival, wrong-equation promotions, unrelated prose controls and latency separately. Leave the evaluated engine and holdout untouched.

## 2. Pros & Cons

This uses existing graph edges even when an equation has little prose and the source lacks an embedding. It adds no index, schema, external service or model request. Missing or incorrect support edges remain a limitation. A retrieved concept with no valid underlying text is a reason to show uncertainty, never permission to substitute a different note. A separate candidate scoring change is justified only if independent probes show the correct source is missing altogether.
