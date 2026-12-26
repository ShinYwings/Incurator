## Plan 24, PR 227 follow-up
- With three leading sources plus six graph paths the first 12 contain zero L3 reports, and nine paths eliminate all L3 and L4. Two L1 hits can crowd out the only relevant L3 report at a two-item budget. RANSAC에서 and RANSAC란? both missed English-only RANSAC under both tokenizer paths. RANSAC on its own found it in both. Discovery missing-source and exploration fallback warnings do not reach the provider.

## Follow-up to Plan 24, gates and locked scope
Review command for PR 227 was invoked and the CLI returned login required.
Use the previously recorded review waiver and independent reviewers.
Light proposed preserving the literal question, adding a recognized
identifier, and moving one relevant report just behind the best primary.
Control and Project independently challenged ranking by global score,
indiscriminate suffix stripping and letting a rollback reason into the
prompt. Respect the existing query-ranked order, promote no zero-overlap
report, and never force empty buckets. Keep source IDs and handles intact.
No general stemmer, new dependency, policy bypass or alternate model.

Test first. Demonstrate the two tokenizer paths and untouched negatives,
quoted phrases and constrained literals. For Discovery only check two and
twelve slots with unrelated reports as a negative control. Preserve at
least the first primary and interleave scoped relevant L3 and L4 ahead
of repetitive path labels. For the provider keep fixed allowlisted text
for missing originals and local fallback even under clipping or vector
failure. Never include untrusted diagnostics. Verify on the installed build
using the existing protocol without tuning to the resulting answers.
## 24 P4b policy review
- Research can run exploration with exploration_enabled:false and fails randomly under global-only policy. Real temporary curate.yml reasoning.allowed_modes:[explore] + exploration_enabled:false, test_natural_evidence.paths, graph_hit(...relation=True), mock DerivedQuery('signed displacement', True, 'lookup') then plugin_api.fetch_context(... knowledge_mode='research'). PYTHONHASHSEED=1 returns error source-section, seed=2 and 3 executes explore. With [global] only, 1/2 error, 3 returns global.
## 24 P4c negative cases
- _reserve_originals and missing-primary check count an image-only parser artifact as primary text. Reproduced test_natural_evidence.paths, sid=span(paths, '**==> picture [185 x 12] intentionally omitted <==**', kind='paragraph'), graph_hit(paths,[sid],relation=True), ContextService(paths).context_fetch(QueryRequest(question='Model',english_query='Model',intent='lookup',knowledge_mode='discovery'),max_items=2). Sole item is literal placeholder with truth_state='source_supported', freshness='ok', no missing-primary warning, though classify_span_loss(body) reports image_only. Same issue for _span_items' [unreadable region] description.
- checkedLauncher caches a mismatch as successfully checked. Same launcher returning 0.86.0 then updated to 0.87.0 yields two consecutive mode fetches ok:false and only one version call, until explicit checkBackendVersion or reload.
- Set Settings → Incurator Backend disabled, Knowledge Discovery still selected. Actual buildLLMMessages returns 'Discovery mode' with neither evidence, unavailable marker nor Off wording (also Search/Research). Popup passes same guidance with undefined evidence.

## P4c recovery and display verification
Failed popup lookups must free only their own cached result and the cache
must track the launcher. An installed narrow sidebar measured a 26px overlap
at 294px. A hidden copy of that toolbar reflowed correctly from 245px to
450px when allowed to wrap. Pin that one-line style fix and verify installed
bounds as well as CSS, without changing the control order.
## Plan 24 P4d live source gap
In a real Research answer the model received a ranked original with a
hyphenated partial sentence followed by unrelated column text. Another
authenticated paragraph from the same PDF page and section carries the
complete sentence but never reached the model. The model abstained on
a requested condition. Do not tune queries, prompts or question-specific
rules. Keep the original comparison. Check for a general scoped recovery.
## P4e, live locator loss
An exact PDF body reached the provider with only "search_hit", a
generic heading and ID. Reference Mode external_uri is correctly
withheld but its document identity and PDF page also vanished. The
answer reported no access to the paper despite receiving a passage.
Never expose external paths or turn a stub into a PDF link.
## 24 P4f: corpus coverage
A twenty-page reference with verified parser text yielded only 134 indexed
spans, none from pages 1–14. Replaying layout inference reproduced all 134
stored hashes. With no TOC, two bibliography years looked like headings.
Layout inference then lost the preamble and attributed a multi-page body to
the first page. Multiple headings on one page can also emit empty entries.
A vector rebuild cannot recover missing source text. No production rewrite.
## P4f code-block review
In a no-TOC PDF "Introduction\n~~~text\nRESULTS\n$$x=y$$\n~~~\nMethods\nBody", a heading nomination inside a fence promotes an example to an equation and leaves an unmatched closing fence. "Introduction\n$$\nABC\n$$\nMethods" splits a genuine display in two. Preserve legacy hashing unchanged.
