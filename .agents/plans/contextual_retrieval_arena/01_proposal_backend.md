# Backend proposal for finding the exact equation in the LLM Wiki
Date: 2026-12-21 | Agent Persona: Lead architect

## 1. Core Logic & Implementation

The .curator Wiki already has FTS5, vector chunks, weighted RRF, optional reranking, and knowledge graph expansion. Its local evidence path can still miss the exact formula the user selected. Keep existing hybrid retrieval for concepts and add a constrained, structural check against the same indexed L1 notes. Keep one context pack and one authoritative query trace.

### Reproduced failure

Ran the actual db.init_db, db.upsert_search_document and retrieval.evidence._search_hits against a disposable database in .cache/rag/backend with query expansion off and no configured models. Used 13 synthetic source_span documents, six with a 2,860-character introduction before the formula and answer, seven short alternatives that changed a variable, case, inequality, operand order or operation. Each query used a single-dollar expression while the body contained a spaced double-dollar expression. This isolates search and excerpt projection. Actual display math is typically split into its own span and needs a separate integration test.

| Expression | Baseline answer in 1,200-character evidence | FTS body phrase candidates | Ordered formula matches with answer |
|---|---|---:|---:|
| $L^T M(Q)L = 0$ | No hit | 2 | 1 |
| $x^T F y = 0$ | No hit | 2 | 1 |
| $\Sigma' = J W \Sigma W^T J^T$ | No hit | 2 | 1 |
| $\frac{a-b}{a+b}$ | Correct source, wrong passage | 1 | 1 |
| $\frac{a}{b}$ | No hit | 2 | 1 |
| $x+y=0$ | No hit | 2 | 1 |

The isolated candidate and projection experiment recovered 6/6 answers versus 0/6. Raw FTS also admitted five incorrect formulae, including $x/y=0$ for $x+y=0$. This is a counterexample set, not a corpus accuracy estimate. Independently, context_service._apply_budget at limit 1,000 left 750 available, chose two of four generic entity descriptions costing 520 and omitted a relevant 285-token search result because entities and all their spans precede ranked hits.

### Proposed data flow

- Keep plugin_api/context.py and ContextService classification, routing, working_query and the English seeding contract. A real negative classification must skip all retrieval. A derived query such as “quadric tangent constraint” or a failed fallback can lose the notation. Extract explicit math only from the original request.question in local build_evidence. Never pass the literal to a new model or replace the semantic query. Leave source-section, global and explore behavior unchanged.
- Use bounded Obsidian inline and display math, up to two distinct substantial expressions. Ignore lone symbols, escaped prices, empty or unmatched delimiters, fenced examples and obvious code. Preserve case, braces, order, superscripts, signs, and command boundaries. Reuse pipeline.claim_support._formula_tokens for exact equality with a complete delimited expression. Ignore layout whitespace and the established spacing macros only. Do not infer mathematical equivalence.
- Use db.fts_search against the existing unicode61 index with a bound, column-scoped quoted phrase escaping internal double quotes. Cap the candidate set per expression, e.g. 24. Batch read only candidate source_span bodies and provenance from search_documents. Verify L1 record identity against source_spans and project a verbatim window around the matched delimiter offsets, with the complete expression left intact. Skip unmatched or overlong expressions. Do not cast a raw FTS match, graph summary, stale preview, code or unverified unit as a proven equation.
- Keep the existing hybrid call and score order for alternative explanations. Promote one verified in-scope L1 passage per requested formula before the graph entities in the local evidence pack. Reuse an existing exact L1 item if present. Deduplicate on source span identity, never on projection_path alone because multiple spans in a note share its projection. Preserve distinct L2 claims and their support labels. For ordinary queries, also test giving the top ranked in-scope hit a place before bulk entity spans under small budgets. Measure this separately so that generic graph matches do not displace direct note evidence.
- Apply KRS source restrictions before choosing the winner and again through normal pack policy, retaining all backing spans and omission counts. Keep the same locator, support, expansion and budget machinery. Record aggregate counts for formula candidates and matches in the existing retrieval trace without raw expressions, excluded IDs or a disconnected QTR. Keep the evaluated engine, tokenizer, ranking weights and D2 files unchanged. No holdout access or reindex.

Pseudocode for the local route

    concepts = current_graph_and_hybrid_hits(request.working_query)
    for formula in bounded_explicit_math(request.question):
        candidates = fts_body_phrase(escape_quotes(formula), limit=24)
        for candidate in scoped_l1_candidates(candidates, policy):
            match = complete_ordered_formula_match(candidate.body, formula)
            if match:
                promote_once(candidate, verbatim_window(match, width=1200))
                break
    merge_distinct_items_then_apply_existing_policy_budget_and_trace()

### Release checks

Reproduce all six failures with negative variants. Add actual source materialization for Markdown inline and multiline display math, a Korean question with English terms losing all notation, a blocked highest candidate followed by an allowed candidate, a classified non-knowledge request, no expression, no matches, a long pasted selection, duplicate formula locations, and a very tight context budget. Assert the selected detail and downstream answer input include the exact equation, preserve the source ID, and expose no excluded text or extra model call. Verify one persisted trace and unchanged ordinary search ordering. Compare candidate counts and elapsed time on a larger synthetic fixture. No private source text, benchmark data, model invocation or production mutation in this proposal.

## 2. Pros & Cons

- This complements existing semantic lookup with a deterministic comparison. A second call to the hybrid engine would repeat possible model work and still admit operator swaps. Broad SQL LIKE would scan the corpus, treat underscores as wildcards and ignore the index.
- FTS tokenization can miss compact versus spaced identifiers and hyphens. Test a bounded compact phrase variant if needed. Capped candidates can still miss common expressions. Exact notation cannot identify symbolic equivalence or resolve ambiguous source attribution by itself.
- pipeline/source_spans.py splits display equations from their prose. Its store_source_spans omits start_char and end_char, and equal content hashes can reuse one ID. Do not infer neighbor order from SQLite row IDs. For neighboring definitions, verify the ordered parse against the registered span hashes within one section and page, preserve each cited ID independently and decline ambiguous occurrences. Existing hybrid prose evidence remains useful even when such confirmation is unavailable.
- Candidate and excerpt experiments do not measure model answer quality. A proper integration check must exercise the shared .curator ContextService through its real budget, policy and trace before claiming improvement.
