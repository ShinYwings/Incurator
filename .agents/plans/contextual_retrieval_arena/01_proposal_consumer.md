# Evidence Consumer Proposal: Keep mathematical evidence and its support visible
Date: 2026-12-21 | Agent Persona: LLM Wiki consumer reviewer

## 1. Core Logic & Implementation

The user's unit of interest is the cited note or equation. In the automatic
Knowledge path, ChatSidebarView and quickQueryPopover call fetchContext.
plugin_api/context.py derives the working query, honors a real negative
classification, then delegates to ContextService. The local route in
retrieval/evidence.py puts graph entities, then all their spans, then ranked
native hits into the pack. CurationPolicy filters whole items. ContextService
budgets in order, builds locators and persists selection. Both plugin surfaces
call formatCuratorContextPack. CLI/MCP query synthesis and the explore primer
use QueryOrchestrator._context_evidence_block. An API field only helps a user
if the final evidence renderer consumes it.

### Provider-free counterexamples

Used private SQLite fixtures with a redirected WikiPaths cache, expansion
disabled, no model, no production files, no holdout and no reindex.

1. For “가우시안 스플래팅의 방사휘도 수식?” with a supplied derived query
   “Gaussian splatting radiance”, inserted four short graph entities per term
   and one exact verified knowledge_unit hit containing \(L(x)=I(x)/\pi\).
   Real build_evidence(local) and _apply_budget(1600) admitted 13 items,
   estimating 87 tokens and zero omissions. The bundled TypeScript formatter
   sent 12 entities, zero equations and no omission notice. A better first
   ranked native hit alone cannot remedy this.
2. Materialization stores formula_status and support_status in the L2 search
   provenance. Tested three versions of the same projected 02_Atoms/ATM-274.md
   unit with SPN-274, using a supplied exact locator Notes/조명.md#방사휘도.
   The status pairs were verified/preserved_in_text, uncertain/uncertain and
   unchecked/uncertain. Real _search_hits and _item_payload preserved three
   distinct support_state values and zero formula states. The plugin produced
   one unique prompt, always showing truth=source_supported freshness=ok.
   Query synthesis also produced one unique block with just title and formula.
   Source linkage is independent of verification. SYSTEM_BEHAVIOR §26.2
   requires the reader to see that distinction. Failed units remain excluded.
3. In _matched_passage with width 1200, “Radiance ” + 1181 ASCII letters +
   newline + a 17-character display equation + 300 letters returned a slice
   ending mid-expression at the opening parenthesis of the numerator. An
   intact 17-character expression fits easily. Testing only search recall
   would count this as a success.

### Recommended changes in priority order

Keep native rankings and graph evidence, then interleave their surviving
items for the local route before _apply_budget. The first page should include
the strongest native candidate even with many matching entities. Preserve the
relative order of each input, unique item identities, existing locators and
trace provenance. Do not deduplicate by atom path or span ID alone. Several
units can refer to a shared source. Keep the existing plugin ceiling, explicitly
count the admitted items hidden by it separately from pack.next, and preserve
the distinction during trace inspection.

    scoped = apply_existing_policy_to_all_candidates()
    if route == local:
        candidates = alternate_in_order(scoped.native_hits, scoped.graph_and_spans)
    selected, omitted = existing_budget(candidates)
    render_state_before_detail(item, claim_support, formula_status, freshness)

Show support_state in both prompt renderers and the sidebar trace. Distinguish
unverified claims from verified claims in plain language. Do not label a
nonclaim as unchecked. Preserve orphaned/stale evidence warnings. Keep the
existing [kind record_id] citation prefix and carry bounded source span IDs
through synthesis. For formula state, prefer one bounded read of provenance
by the actual ranked knowledge_unit record IDs inside _search_hits, skipping
the query if there are none. Check exact row identity, body and support before
trusting status, tolerate missing legacy metadata, and never infer validation
from a locator. Carry an optional formula label in the existing pack JSON and
trace, subject to the agreed contract. Do not alter frozen engine ranking,
compiler verdicts, stored schema or existing hashes of original source text.

For a ranked mathematical passage, shift its bounded original slice to keep
an intersecting equation intact when it fits. A displayed expression longer
than the limit must be marked incomplete. Do not reconstruct algebra or
silently turn an excerpt into a whole formula. Where scoped primary spans are
already present, bring the relevant one next to the hit for direct comparison
and reuse the loss/stale handling of _span_items. Avoid expanding every hit
with a live source reread. hydrate_spans reparses files and an unbounded walk
could make every question expensive. No new reads when Knowledge is disabled,
the user asks about a selection only, or classification declines retrieval.

Test the real final formatter with item 13, a tight backend budget, exclusion
of one backing source in a multi-source item, unverified and nonclaim states,
stale preview, legacy absent fields, shared atom paths and an equation on a
slice boundary. Preserve Korean note locators and unchanged global, explore
and source-section routing. Use deterministic fixtures and synthetic provider
captures to measure which equations survive and which support labels survive.

## 2. Pros & Cons

This addresses two independently measured losses between native retrieval
and the actual answer. It reuses existing state, avoids external calls and
leaves Knowledge opt-in. It changes which items survive a tight local budget,
so test both graph and direct recall. A larger plugin cap alone can exhaust
the provider window and leaves backend starvation intact. Formula labels add
one bounded lookup unless supplied earlier and cannot recover expressions
missing from extraction. Actual answer quality remains unmeasured without
running a provider.
