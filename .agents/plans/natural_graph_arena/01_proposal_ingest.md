# Ingest Proposal: Reuse transactions along the actual source compiler path
Date: 2026-12-21 | Agent Persona: L1 and L2 ingestion reviewer

## 1. Core Logic & Implementation

Trace the instant L1 structural path and compile_source_l2. Each calls
store_source_spans, which currently opens SQLite, checks the schema and
commits separately for every paragraph, code block or equation. L2 then
loads the same database repeatedly during deterministic claim validation.
Graph extraction waits on these operations even on a fully resumed run.
The audit gate is a separate measured blocker addressed by the lead.

Synthetic measurement with 128 generated paragraphs and one independently
verified formula claim each, using the actual SQLite schema and no provider:

| Stage | Opens | Elapsed |
| --- | ---: | ---: |
| First span registration | 128 | 368 ms |
| Register identical spans again | 128 | 257 ms |
| Existing staged validation | 896 | 2,261 ms |
| Same validation with an existing transaction | 1 | 23 ms |

These are single-run observations. Assert transaction counts and equality
of the resulting evidence rather than timing thresholds. The private
immutable snapshot supports prioritizing transaction reuse over broad
resegmentation. Keep its data and measurements outside version control.

1. In pipeline/source_spans.py, reuse one connection for the source. Use
   executemany with ON CONFLICT(source_id,content_hash) DO NOTHING, then
   read that source's hash-to-id map and return ids in original order.
   Preserve metadata loss records, exact hashes, preview, first location,
   page, title, typed ids, UTC times and existing duplicate semantics. No
   arbitrary IN list or replacement writes. The frozen db package stays
   unchanged. Failures roll back the span batch.
2. In compile_source_l2, stamp and validate using the existing staging
   transaction and the validator's conn argument. Compute the DB path and
   span-text map once. Close before any graph provider call. Keep prompt
   checkpoints, orphan release, retry, publish and reconciliation intact.
3. Avoid changing the legacy summary splitter from an isolated benchmark.
   The live compiler separates display math and code before extracting
   knowledge units. A 12,000-character splitter on synthetic mixed prose
   plus a 6,007-character display produced 17,907 and 6,807 characters,
   duplicating the display. Structural segmentation first avoids that
   failure on the actual graph path. A single indivisible oversized block
   is a different case. Verify exact formula preservation and unchanged
   span identity on that path before proposing a change to chunk budgets.

    with connect(path) as conn:
        register_all_once(conn, source, spans)
        return original_order_of_existing_or_inserted_ids(conn, source, spans)

    extract_or_resume_current_batches()
    with connect(path) as conn:
        stamp_current_units(conn)
        for uid in current_units:
            validate_claim_support(path, uid, span_texts=full_texts, conn=conn)
    extract_graph_outside_transaction()

Test many pages and long Markdown, duplicate text, reruns, two sources with
identical text, a late invalid row and a forced mid-validation exception.
Prove unchanged prior publication, retained resume rows, nonleaking graph
state, and no database writer held during graph provider work.

## 2. Pros & Cons

The speedup applies to both fresh and resumed compiles without a migration,
new provider calls or changing the extraction contract. The write window
grows from one row to a source. Measure it separately on large synthetic
inputs, and chunk only deterministic validation transactions if needed.
Bulk SQL must track the single-row repository's identity rules. Reopening
one connection for every row is already expensive on this small fixture.
Do not adopt ambiguous historical outputs by arbitrary timestamp or relax
the publish gate to gain speed.
