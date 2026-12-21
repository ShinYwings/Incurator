# Math proposal for retrieving an equation and its source explanation
Date: 2026-12-21 | Agent Persona: Source-pair analyst

## 1. Core Logic & Implementation

The LLM Wiki needs the author's meaning for a symbol. Use the existing
index to locate the expression, then bring back a cited definition or
assumption from that source. Keep the current semantic retrieval path for
conceptual questions. A symbol match alone does not establish equivalence.

### Private reproduction

In a disposable SQLite DB under .cache/rag/math, I used
spans_from_sections, upsert_search_document, lexical_search, _search_hits,
_item_payload and _context_evidence_block. All model providers and expansion
were disabled. The fixture comprised three parser-generated spans and one
synthetic knowledge unit with 2,070 characters of introductory prose before
the same section. The fixture was independent of any vault or evaluation.

The source described a local projection, displayed
$$\Sigma_{2D} = J W \Sigma W^{\top} J^{\top} \tag{29}$$
and defined $J$ as the camera projection Jacobian and $W$ as the view
transform. pipeline/source_spans.py splits those into paragraph, equation
and paragraph. The test confirmed these failures in the answer path.

| Input | Existing result | Control on the identical index |
|---|---|---|
| Equation 29 or \tag{29} | 0 items | "tag 29" found equation and unit |
| J W \Sigma | 0 items | "J W \Sigma" found both |
| Sigma_2D | 0 items | "Sigma_ 2D" found both |
| $\Sigma_{2D}$ | Both ranked but the unit's 1,200-character excerpt lost the equation | "\Sigma_{2D}" retained it |

The equation hit alone lacked the separate definition span. Raw numeric
tokens of length two disappear in lexical.parse_query. The unquoted
backslash makes FTS MATCH fail and lexical_search skips that tokenizer.
search._matched_passage cannot find a literal inline delimiter inside a
display block. retrieval/evidence.py then applies the same anchor to the
answer. The final synthesis reads detail from the resulting pack.

### Bounded query-time design

1. Preserve the exact question and the existing English working query.
   On admitted local lookups detect explicit math only in the original
   question. Extract a small number of equation labels, delimited LaTeX or
   distinctive command/subscript expressions. Keep the distinction between
   $A_i$, $A_j$, $A^i$ and $A_i^{-1}$. Preserve variable case, signs and
   operator order. Remove presentation spacing and optional single-token
   subscript braces only for comparison. Keep original offsets. Never
   interpret a prose number or a lone variable as a global equation id.
2. At the public retrieval boundary use existing FTS5 to probe bounded,
   quoted token sequences for missing math candidates. Escape inputs and
   cap terms, results and query lengths. Preserve negatives and family
   restrictions. Verify literal structures against the returned math
   spans before raising their priority. FTS ignores punctuation and case.
   A matching equation number in another source cannot determine the
   requested paper. Require a source qualifier when present. Otherwise
   retain distinct candidates as explicitly ambiguous. Keep original
   hybrid candidates and one model expansion at most. Preserve the engine,
   evaluation, database, compiled generations and stored embeddings.
3. Prioritize a verified original span paired with the most relevant
   definition or assumption. Resolve only allowed source ids after strict
   whole-item policy filtering. For L2 units start with backing SPAN ids.
   On an L1 hit use the same source and section or page. Hydrate via the
   existing parser and content hash. Never infer adjacency from rowid,
   sorted UUID or start_char. store_source_spans does not populate offsets,
   and the source/hash uniqueness rule collapses repeated text. Where
   true adjacency matters, derive it from one ordered reparse of the
   allowed source and map each hash back to its stored id. Skip ambiguous
   repeated occurrences and unindexed or changed prose. A cheaper first
   implementation can choose an explicit definition sharing symbols in
   the same section without claiming adjacency.
4. Keep exact formula and explanation as separate citable items. Send
   the formula with intact delimiters, original numbers and its own
   locator. A stale preview, parser-loss record or derived L3/L4 summary
   cannot validate a formula. Preserve distinct report, synthesis, unit
   and support metadata. Pass both through the standard budget and trace
   logic. Record omissions explicitly. Place the pair early enough to
   reach Obsidian's first 12 items. Its 1,600-character detail cap and
   the 1,200-character search excerpt can otherwise bisect a display.
   Mark oversized equations incomplete instead of emitting a fragment
   as a complete formula.

Pseudocode

    base = normal_hybrid_read(working_query)
    anchors = extract_explicit_math(question)
    if local_route and anchors and retrieval_allowed:
        candidates = bounded_fts_probe(anchors, family, exclusions)
        verified = check_math_structure(candidates, anchors)
        allowed = apply_policy(dedup_by_record_and_span(base, verified))
        pairs = hydrate_verified_equations_and_definitions(allowed)
        base = interleave_pairs_with_original_hits(allowed, pairs)
    return regular_policy_budget_locators_and_trace(base)

### Validation

Exercise English and Korean questions where translation drops a tag.
Assert the formula and definition reach both the synthesis block and
Obsidian prompt with distinct span ids from the same source. Include a second
paper's equation 29, changed sign, swapped index, unrelated same section,
excluded source, stale or missing file, repeated formula, code example,
oversized display and small remaining budget. Verify no change to ordinary
questions, disabled Knowledge, non-knowledge classification or published
authority. Compare candidate and final evidence coverage separately.

## 2. Pros & Cons

Existing FTS, hash hydration and policy suffice without reindexing or an
additional LLM request. A second bounded lookup costs some latency.
Reparsing a PDF is expensive, so cap sources and batch by source.
Symbol spelling varies. Restrict the first pass to verifiable constructs,
surface ambiguity, and rely on ordinary semantic retrieval for prose.
Model-generated formula rewrites could make superficially similar
expressions indistinguishable and cannot serve as exact evidence.
