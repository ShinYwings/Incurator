# PR #226 follow-up cases

PR #226 review → Plan 23 P4. Real synthetic context_fetch(mode='global'), then upsert_community_report same community_key and span but changed full_content and entity_ids, context_verify returned ok with the old claim and the new entity dependency. Same result with upsert_graph_entity same name, spans, changed description+knowledge_unit_ids. Guard displayed title/body against current canonical content before joining dependencies (global uses summary + finding summaries or full_content, L4 statement + full_content, entity description, local search uses the materializer document's clipped projection). Matching IDs/spans alone are insufficient. Extend tests to same-span revisions, keep accepting a truly valid clipped search excerpt.

PR #226 review → Plan 23 P4b. Synthetic DB with one current graph_entity [1,0] and one knowledge_unit zeroblob(8), query [1,0], mode='vec', families={'knowledge_unit'} yields hits=[], warnings=[], fallback_mode='' despite all eligible vectors being invalid. Unscoped also drops the warning from EngineResult. warnings.warn only goes to stderr, discarded on successful plugin calls. Count invalid rows within requested families, explicitly degrade when no eligible valid row remains, and propagate a nonfatal warning for partial loss independent of _VectorOutcome.warning (that field discards valid hits).
Fake Metal [1e-22,0,…] (D=1024) passes _embed_inputs, returns with _metal=True, pack_vector rejects 'invalid embedding norm after float32 normalization' without the promised CPU retry. Add same normalized norm test inside the Metal validation boundary, extend test_embedding_offload.py existing whole-batch retry matrix with subnormal case.

PR #226 review → Plan 23 P4c. If the initial save merges a remote tombstone for active A, mergeSessionData legitimately returns active B. saveStart sees the same this.messages array, clears input and launches the model. finishGeneration then writes A’s transcript to B, replacing B’s messages. Repro fixture saveSessionData: async function(){this.sessionData=mergeSessionData(this.sessionData,{activeChatSessionId:'B',chatSessions:[b],deletedSessionIds:['A']})}; start A with history, B with distinct history. Result B contained A and the answer. Pin owner session ID at activation and verify after first write that same session survived and the just-sent ID is present. Never write stale transcript to fallback B, rebind safely while preserving draft, also when next save happens after a tombstone. New regression test should confirm zero model calls, draft retained and B unchanged.

PR #226 P4c. If a stream emits 'A bit of an incomplete answer' and then Stop aborts the request, catch uses assistantMsg.content ||= stopped marker, leaving the partial text, isStreaming=false. '왜?' searches the canceled prior topic because only empty-stop marker is rejected. A truncated assistant row also qualifies and any legitimate reply mentioning ❌ is rejected. Consider using explicit interrupted verdict (retain partial answer and suffix, exclude truncated), test both a real partial cancellation and a valid answer containing the symbol.

PR #226 P4d. The matched version is cached on a sidebar client created once. Changing incuratorBackendCommand, incuratorBackendArgs or repo path switches the actual spawn on the next call, but ensureIncuratorBackend() refreshes a different plugin client. Repro: successful checkBackendVersion() for 0.86.0, point the same sidebar at installed 0.85.7 without reload, fetchContext still sends --max-items and the old launcher rejects it, losing automatic evidence. Bind compatibility to the checked launch settings, matching again after await and before option use, or retry only an explicit pre-inference 'No such option: --max-items' parser error once on the old invocation. Preserve cancellation. PR #224 guidance rules out replay on general failures.

PR #226 P4e. A real global answer correctly cited a report. The subsequent bare request for evidence ran a new global retrieval with a different list of reports, so the answer incorrectly retracted that report as never supplied. The answer should distinguish a change in retrieval from a fabricated citation. No cross-session, stale-content or caller-asserted proof.

PR #226 P4f. Entity verification still reports an extracted contradiction whose last claim failed. Repro in test_verify_graph_conflict_respects_the_pack_source_filter add support_existing(path,rid,[sid]), fetch Rotation, UPDATE claim_supports SET support_status='failed', then verify still returns [rid] although _supported_relations(...) = []. Cause context_service._recorded_links conflicts SELECT checks only lifecycle_status and cached bridge status, not live support. Existing synthetic no-support entity test should be authored edge or supply live supports.

PR #226 P4g. See the User Report immediately preceding this revision.
Three independent readers found the same PDF misclassification. One
suggested normalizing file paths only on failed lookups. A native render
probe contradicted the need for normalization. Escaping table separators
alone produced NFC anchors, the correct files and headings. Another
suggestion to own all note clicks conflicts with the spec for modifier
click and hover. Keep native note ownership. A real render with the
existing parser attached still selected two PDF sections and page 11.
One title matches even with an empty alias, so fixing only fallback
text would be insufficient.

P4g boundary critique. Independent reproduction showed that a four-space
indented Markdown table is literal code. A list, ATX heading or blockquote
immediately following a table is outside the table. Callout tables need
matching quote prefixes. A resolved note with a block-looking alias must
not redirect to the alias. Recheck the source-level formula stamping
assertions against the exact display string after the renderer resolves.
