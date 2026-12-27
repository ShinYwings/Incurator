"""Only a verified Markdown move may supply replacement text and a live link."""

import unicodedata
from dataclasses import replace
from pathlib import Path

import pytest

from curator import config as cfg
from curator import curate_yml, db, ingest_raw, parsers
from curator.context_service import ContextService
from curator.pipeline import compile as compiler
from curator.pipeline import source_spans
from curator.retrieval import evidence
from curator.retrieval.materializer import materialize_search_documents
from curator.retrieval.models import QueryRequest

OLD = unicodedata.normalize("NFD", "이전.md")
NEW = "현재.md"
QUESTION = QueryRequest(question="방향이 있는 변위는?", english_query="signed displacement", mode="local")
PROSE = "Signed displacement for a straight line."


@pytest.fixture
def moved(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(cfg, "get_vault_cache_dir", lambda _: tmp_path / "cache")
    monkeypatch.setattr(cfg, "load_config", lambda _: {"search": {"query_expansion": False}})
    paths = cfg.WikiPaths(tmp_path)
    cfg.prepare_machine_state(paths)
    db.init_db(paths.state_db)

    def register(body=PROSE, *, old=OLD, new=NEW, other=None):
        note = paths.root / NEW
        note.write_text("# Model\n\n" + body)
        parsed = parsers.parse(note)
        records = source_spans.spans_from_sections(ingest_raw._extract_structural_sections(parsed))
        with db.connect(paths.state_db) as conn:
            conn.execute(
                "INSERT INTO sources(relpath,content_hash,file_type,bytes,added_at) VALUES (?,?,'md',1,'now')",
                (new, parsed.content_hash),
            )
            if other:
                conn.execute(
                    "INSERT INTO sources(relpath,content_hash,file_type,bytes,added_at) VALUES (?,'h','md',1,'now')",
                    (other,),
                )
        ids = source_spans.store_source_spans(paths.state_db, 1, old, records)
        # Use real projection. Short displays lose whitespace in the index,
        # and verified long paragraphs now retain the complete source text.
        materialize_search_documents(paths.state_db)
        return paths, ids

    return register


@pytest.mark.parametrize("fault", ["old_owner", "new_owner", "old_absolute", "new_absolute"])
def test_moved_proof_rejects_ambiguous_or_absolute_paths_before_parsing(moved, tmp_path, monkeypatch, fault):
    paths, ids = moved(
        old=str(tmp_path.resolve() / OLD) if fault == "old_absolute" else OLD,
        new=str(tmp_path.resolve() / NEW) if fault == "new_absolute" else NEW,
        other={"old_owner": unicodedata.normalize("NFC", OLD), "new_owner": unicodedata.normalize("NFD", NEW)}.get(fault),
    )
    monkeypatch.setattr(parsers, "parse", lambda _: pytest.fail("ambiguous source read"))
    destinations = {}
    assert not evidence._moved_passages(paths, ids, None, file_only_paths=destinations)
    assert not destinations


@pytest.mark.parametrize("fault", ["body", "foreign_source", "duplicate", "no_index"])
def test_moved_graph_text_cannot_validate_an_inconsistent_search_record(moved, fault):
    body = PROSE + " example" * 50
    paths, ids = moved(body)
    with db.connect(paths.state_db) as conn:
        if fault == "body":
            # A matching preview alone cannot make a different full body current.
            conn.execute("UPDATE search_documents SET body=?", (body + " changed",))
        elif fault == "foreign_source":
            conn.execute("UPDATE search_documents SET source_id=42")
        elif fault == "duplicate":
            conn.execute(
                "INSERT INTO search_documents(doc_id,record_type,record_id,source_id,body,content_hash,"
                "dependency_hash,updated_at) SELECT 'second',record_type,record_id,source_id,body,"
                "content_hash,dependency_hash,updated_at FROM search_documents"
            )
        else:
            conn.execute("DELETE FROM search_documents")
    proof = evidence._moved_passages(paths, ids, None)
    if fault == "no_index":
        assert proof[ids[0]].text == body
    else:
        assert not proof


def test_moved_short_multiline_display_preserves_original_and_verified_locator(moved):
    display = "$$\nd = x - y\n$$"
    paths, ids = moved(PROSE + "\n\n" + display)
    service = ContextService(paths, None, config={})
    pack = service.context_fetch(QUESTION, limit_tokens=1600)
    assert ids[-1] in [it["record_id"] for it in pack["items"]]
    item = next(it for it in pack["items"] if it["record_id"] == ids[-1])
    assert item["detail"] == display
    verified = service.context_verify(
        pack_id=pack["pack_id"], verification_handle=item["verification_handle"],
        expected_snapshot_id=pack["snapshot"]["snapshot_id"],
    )
    assert item["locator"]["relpath"] == verified["locator"]["relpath"] == NEW


def test_graph_only_moved_span_supplies_fresh_text_and_path_together(moved, monkeypatch):
    body = "Other evidence. " * 45 + "End."
    paths, ids = moved(PROSE + "\n\n" + body)
    monkeypatch.setattr(evidence, "_entity_evidence", lambda *_: ([], [ids[-1]]))
    pack = evidence.build_evidence(paths, QUESTION, "local")
    item = next(it for it in pack.items if it.id == ids[-1])
    assert item.text == body
    assert item.evidence_status == "ok" and item.locator.relpath == NEW


def test_moved_long_answering_passage_stays_within_the_normal_request(moved):
    paths, ids = moved(PROSE + " filler" * 15_000)
    pack = ContextService(paths, None, config={}).context_fetch(QUESTION, limit_tokens=16_000)
    assert [it["record_id"] for it in pack["items"]] == ids
    item = pack["items"][0]
    assert PROSE in item["detail"] and 200 < len(item["detail"]) <= 1200
    assert item["locator"]["relpath"] == NEW


@pytest.mark.parametrize('long', [True, False])
def test_supported_display_uses_original_unclipped_proof(moved, long):
    equation = "$$\nd = x - y\n$$"
    paths, ids = moved(PROSE + " filler" * 600 + " $d=x-y$" if long else PROSE + "\n\n" + equation)
    statement = PROSE + " $d=x-y$."
    gen = db.create_compiler_generation(paths.state_db, source_id=1, prompt_contract_version="1")
    uid = db.upsert_knowledge_unit(
        paths.state_db, unit_type="equation", canonical_name="Signed displacement", statement=statement,
        source_id=1, source_span_ids=[ids[-1]],
    )
    with db.connect(paths.state_db) as conn:
        conn.execute("UPDATE knowledge_units SET generation_id=?,support_status='verified',"
                     "formula_status='preserved_in_text' WHERE id=?", (gen, uid))
    db.upsert_claim_support(paths.state_db, knowledge_unit_id=uid, source_span_id=ids[-1],
                            support_role="primary", support_status="verified",
                            evidence_hash=db.get_source_spans_by_ids(paths.state_db, [ids[-1]])[0]["content_hash"])
    db.publish_compiler_generation(paths.state_db, gen)
    db.upsert_search_document(
        paths.state_db, record_type="knowledge_unit", source_id=1, record_id=uid,
        title="Signed displacement", body=statement, content_hash="h", dependency_hash="d",
        projection_path="02_Atoms/ATM.md",
        provenance={"source_span_ids": [ids[-1]], "support_status": "verified", "formula_status": "preserved_in_text"},
    )
    pack = evidence.build_evidence(paths, QUESTION, "local")
    assert pack.retrieval_trace.get("natural_equations") == {"supported": 1}
    assert any(i.id == ids[-1] and ("$d=x-y$" if long else equation) in i.text for i in pack.items)


def test_graph_citations_keep_the_verified_multiline_display(moved):
    from curator.retrieval import natural
    from curator.search import SearchHit

    formula = "$$\na+b=c\n$$"
    paths, ids = moved(formula)
    eid = db.upsert_graph_entity(
        paths.state_db, canonical_name="Sum", entity_type="concept", description="Addition", source_span_ids=ids,
    )
    hit = SearchHit(full_path="graph/" + eid, docid=eid, record_type="graph_entity",
                    title="Sum", full_content="Addition", source_span_ids=ids)
    proof = evidence._moved_passages(paths, ids, None)
    with db.connect(paths.state_db) as conn:
        natural._register_code_guard(conn)
        conn.create_function("collapsed", 1, lambda text: " ".join((text or "").split()))
        assert [it.text for it in natural._graph(conn, hit, None, proof)] == [formula]


@pytest.mark.parametrize("uncertain", ["duplicate", "heading"])
def test_moved_destination_cannot_certify_an_ambiguous_passage(moved, uncertain):
    # Repeated paragraphs share a single stored span ID. A changed heading
    # can also invalidate an occurrence without invalidating its whole file.
    long_body = PROSE + " detail" * 70
    body = long_body + "\n\nIndependent paragraph."
    if uncertain == "duplicate":
        body += "\n\n# Second\n\nAnother paragraph.\n\n" + long_body
    paths, ids = moved(body)
    path, sid = paths.state_db, ids[0]
    if uncertain == "heading":
        with db.connect(path) as conn:
            conn.execute("UPDATE source_spans SET section_title='Earlier' WHERE id=?", (sid,))
    else:
        assert ids[-1] == sid
    result = materialize_search_documents(path)
    assert result.preview_fallbacks == 1
    doc = db.get_search_document(path, f"DOC-source_span-{sid}")
    row, = db.get_source_spans_by_ids(path, [sid])
    assert doc["body"] == row["text_preview"] != long_body
    locations = {}
    assert not compiler.hydrate_spans(path, [sid], locations)
    assert not locations
    assert sid not in evidence._moved_passages(paths, [sid], None)

    # The navigable file must not promote a preview to a verified quotation
    # or change the title used to rank the passage. Another span stays exact.
    item, exact = evidence._span_items(path, ids[:2])
    assert item.locator.relpath == NEW and item.locator.locator_status == "fallback_file"
    assert item.locator.heading is item.locator.toc_id is item.locator.page_number is None
    assert item.text == row["text_preview"] and item.evidence_status == "stale"
    assert item.title == row["section_title"]
    assert exact.evidence_status == "ok" and exact.locator.locator_status == "exact"
    assert db.get_source_spans_by_ids(path, [sid]) == [row]
    assert db.get_search_document(path, f"DOC-source_span-{sid}") == doc


@pytest.mark.parametrize("fault", [
    "old_scope", "new_scope", "old_file", "changed", "hash", "preview", "type", "page",
    "owner", "index", "body", "code", "loss", "mixed_type", "none",
])
def test_file_destination_requires_the_same_move_guards(moved, fault):
    text = {"code": "```py\nx = 1\n```", "loss": "**==> picture [185 x 12] intentionally omitted <==**"}.get(fault, PROSE)
    # A single-block second section changes a repeated paragraph's type
    # to heading_section. Its matching hash alone cannot authorize a link.
    extra = "\n\n# Second\n\n" + text if fault == "mixed_type" else ""
    paths, ids = moved(text + "\n\nSecond candidate." + extra)
    policy = None
    if fault in ("old_scope", "new_scope"):
        denied = unicodedata.normalize("NFC", OLD) if fault == "old_scope" else NEW
        policy = replace(curate_yml.resolve_curate_policy(None)[0], source_exclude=(denied,))
    if fault == "old_file":
        (paths.root / OLD).write_text(text)
    if fault == "changed":
        (paths.root / NEW).write_text(text + " extra")
    with db.connect(paths.state_db) as conn:
        conn.execute("UPDATE source_spans SET section_title='Earlier'")
        changes = {
            "hash": "UPDATE source_spans SET content_hash='other' WHERE id=?",
            "preview": "UPDATE source_spans SET text_preview='other' WHERE id=?",
            "type": "UPDATE source_spans SET span_type='equation' WHERE id=?",
            "page": "UPDATE source_spans SET page_number=3 WHERE id=?",
            "owner": "UPDATE search_documents SET source_id=42 WHERE record_id=?",
            "index": "INSERT INTO search_documents(doc_id,record_type,record_id,source_id,body,content_hash,"
                     "dependency_hash,updated_at) SELECT 'second',record_type,record_id,source_id,body,"
                     "content_hash,dependency_hash,updated_at FROM search_documents WHERE record_id=?",
            "body": "UPDATE search_documents SET body='other' WHERE record_id=?",
        }
        if fault in changes:
            conn.execute(changes[fault], (ids[0],))
    # Even on success, the second candidate was not requested for navigation.
    destinations = {}
    assert not evidence._moved_passages(paths, [ids[0]], policy, file_only_paths=destinations)
    assert destinations == ({ids[0]: (1, NEW)} if fault == "none" else {})


def test_file_proof_is_invalid_after_another_move(moved, monkeypatch):
    paths, ids = moved()
    with db.connect(paths.state_db) as conn:
        conn.execute("UPDATE source_spans SET section_title='Earlier'")
    hydrate = evidence._hydrate_full_texts

    def relocate(db_path, requested, locations):
        result = hydrate(db_path, requested, locations)
        assert locations[ids[0]]["relpath"] == NEW
        with db.connect(db_path) as conn:
            conn.execute("UPDATE sources SET relpath='Changed.md'")
        return result

    monkeypatch.setattr(evidence, "_hydrate_full_texts", relocate)
    item, = evidence._span_items(paths.state_db, ids)
    assert item.locator is None and item.evidence_status == "stale"


@pytest.mark.parametrize("route", ["global", "explore"])
@pytest.mark.parametrize("anchor", ["exact", "duplicate", "changed"])
def test_restricted_report_matches_a_peer_after_a_verified_move(moved, route, anchor):
    from curator import context_service

    # A historical directory survives in one replica. On the other, every
    # citation already has the current path. Both must rank the same L3,
    # while an uncertain occurrence on the historical side stays stale.
    body = PROSE + "\n\nAnother paragraph."
    if anchor == "duplicate":
        body += "\n\n# Second\n\n" + PROSE + "\n\nIndependent paragraph."
    paths, ids = moved(body)
    path = paths.state_db
    refs = ids[:2]
    if anchor == "changed":
        with db.connect(path) as conn:
            conn.execute("UPDATE source_spans SET section_title='Earlier' WHERE id=?", (refs[0],))
    report = db.upsert_community_report(
        path, community_key="active", summary="Displacement model", source_span_ids=refs, rank=1.0,
    )
    # A single missing citation still vetoes the whole report. L4 shares
    # the valid report's references but has no L3 admission permission.
    db.upsert_community_report(
        path, community_key="mixed", summary="Displacement model", source_span_ids=[*refs, "absent"], rank=2.0,
    )
    db.upsert_synthesis_node(
        path, title="Higher level", statement=PROSE, source_span_ids=refs, dependency_hash="legacy",
    )
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_include=("*.md",))
    request = QueryRequest(question="Displacement model")
    pack = evidence.build_evidence(paths, request, route, policy=policy)
    assert [it.id for it in pack.items] == [report]
    item = pack.items[0]
    assert item.source_span_ids == refs and pack.source_span_ids == sorted(refs)
    assert pack.omitted_counts == {"policy_excluded": 2}
    assert item.evidence_status == ("ok" if anchor == "exact" else "stale")
    projection = context_service._item_payload(item, context_service._locator_map(path, [item]))
    assert projection["truth_state"] == "derived"
    assert projection["freshness_state"] == item.evidence_status
    assert projection["locator"]["relpath"] == NEW
    assert projection["locator"]["locator_status"] == ("exact" if anchor == "exact" else "fallback_file")
    assert all(row["relpath"] == OLD for row in db.get_source_spans_by_ids(path, refs))
    assert evidence._scope_filter_spans(path, refs, policy) == []

    with db.connect(path) as conn:
        conn.execute("UPDATE source_spans SET relpath=?", (NEW,))
    peer = evidence.build_evidence(paths, request, route, policy=policy)
    assert pack.community_report_ids == peer.community_report_ids


@pytest.mark.parametrize("fault", [
    "old_scope", "new_scope", "old_file", "old_owner", "new_owner", "stub", "revision", "index", "loss", "code",
])
def test_report_move_never_relaxes_source_or_content_guards(moved, monkeypatch, fault):
    paths, ids = moved(
        "```py\nx = 1\n```" if fault == "code" else PROSE,
        other={"old_owner": unicodedata.normalize("NFC", OLD), "new_owner": unicodedata.normalize("NFD", NEW)}.get(fault),
    )
    path = paths.state_db
    db.upsert_community_report(path, community_key="mixed", summary=PROSE, source_span_ids=ids)
    if fault == "old_file":
        (paths.root / OLD).write_text(PROSE)
    if fault == "revision":
        (paths.root / NEW).write_text("# Model\n\n" + PROSE + "\n\nChanged.")
    with db.connect(path) as conn:
        if fault == "stub":
            note = paths.root / NEW
            note.write_text("---\ntype: reference\nmetadata:\n  type: paper\n---\n" + note.read_text())
            conn.execute("UPDATE sources SET content_hash=?", (parsers.parse(note).content_hash,))
        if fault == "index":
            conn.execute("UPDATE search_documents SET body='changed'")
        if fault == "loss":
            conn.execute("UPDATE source_spans SET metadata=?", ('{"loss":{"type":"image"}}',))
    denied = {"old_scope": (OLD,), "new_scope": (NEW,)}.get(fault, ())
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_include=("*.md",), source_exclude=denied)
    if denied:
        monkeypatch.setattr(parsers, "parse", lambda *_: pytest.fail("read outside workspace"))
    pack = evidence.build_evidence(paths, QUESTION, "explore", policy=policy)
    assert not pack.community_report_ids and not pack.items
    assert pack.omitted_counts == {"policy_excluded": 1}


def test_report_move_rechecked_before_pack_release(moved, monkeypatch):
    paths, ids = moved()
    report = db.upsert_community_report(paths.state_db, community_key="current", summary=PROSE, source_span_ids=ids)
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_include=("*.md",))

    def change_before_release(_paths, _request, pack, _policy, **_kwargs):
        assert pack.community_report_ids == [report]
        (paths.root / OLD).write_text(PROSE)

    monkeypatch.setattr(evidence, "_reserve_originals", change_before_release)
    pack = evidence.build_evidence(paths, QUESTION, "explore", policy=policy)
    assert not pack.community_report_ids and not pack.items and not pack.source_span_ids
    assert pack.omitted_counts == {"policy_excluded": 1}


@pytest.mark.parametrize("change", ["new_owner", "stub", "identity", "recreated", "invalid_path"])
def test_report_move_proof_dies_if_an_owner_changes_during_parsing(moved, monkeypatch, change):
    paths, ids = moved(old="C:/old.md" if change == "invalid_path" else OLD)
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_include=("**",))
    parse = parsers.parse

    def replace_owner(note):
        assert change != "invalid_path", "invalid historical path must fail before reading the new file"
        parsed = parse(note)
        with db.connect(paths.state_db) as conn:
            if change == "new_owner":
                conn.execute(
                    "INSERT INTO sources(relpath,content_hash,file_type,bytes,added_at) VALUES (?,'h','md',1,'now')",
                    (unicodedata.normalize("NFD", NEW),),
                )
            elif change == "identity":
                conn.execute("UPDATE sources SET sync_key='different'")
            elif change == "stub":
                conn.execute("UPDATE sources SET is_reference=1")
            elif change == "recreated":
                (paths.root / OLD).write_text(PROSE)
        return parsed

    monkeypatch.setattr(parsers, "parse", replace_owner)
    anchors = {}
    evidence._moved_passages(paths, ids, policy, report_anchors=anchors)
    assert not anchors


@pytest.mark.parametrize("registered", ["NFD", "NFC"])
@pytest.mark.parametrize("exact", [True, False])
def test_moved_note_uses_the_only_physical_spelling_across_all_readers(moved, registered, exact):
    from curator import context_service
    from curator.retrieval import natural

    # NFC and NFD may open the same inode on macOS. On Linux expose
    # only NFD, even when the registry received a canonical name.
    stored = unicodedata.normalize(registered, NEW)
    paths, ids = moved(new=stored)
    disk = paths.root / unicodedata.normalize("NFD", NEW)
    if not disk.exists():
        (paths.root / NEW).rename(disk)
    expected = stored if (paths.root / stored).exists() else disk.name
    if not exact:
        with db.connect(paths.state_db) as conn:
            conn.execute("UPDATE source_spans SET section_title='Old'")
    report = db.upsert_community_report(paths.state_db, community_key="demo", summary=PROSE, source_span_ids=ids)
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_include=(OLD, NEW))
    pack = evidence.build_evidence(paths, QUESTION, "explore", policy=policy)
    assert pack.community_report_ids == [report]
    direct, = evidence._span_items(paths.state_db, ids)
    indirect = context_service._locator_map(paths.state_db, pack.items)[ids[0]]
    assert direct.locator.relpath == indirect.relpath == expected
    assert direct.evidence_status == pack.items[0].evidence_status == ("ok" if exact else "stale")
    assert indirect.locator_status == ("exact" if exact else "fallback_file")
    if exact:
        proof = evidence._moved_passages(paths, ids, policy)
        row = dict(id=ids[0], current_path=stored, relpath=OLD, body=PROSE, in_code=False)
        assert natural._usable(row, policy, proof)


@pytest.mark.parametrize("fault", ["two_files", "old_nfd", "old_nul", "new_symlink"])
def test_rejected_move_never_restores_the_historical_locator(moved, monkeypatch, fault):
    from curator import context_service

    paths, ids = moved(old=unicodedata.normalize("NFC", OLD))
    if fault == "old_nul":
        with db.connect(paths.state_db) as conn:
            conn.execute("UPDATE source_spans SET relpath=?", ("bad\0.md",))
    if fault == "old_nfd":
        (paths.root / OLD).write_text("Unrelated note")
    if fault == "two_files":
        other = paths.root / unicodedata.normalize("NFD", NEW)
        if other.exists():
            pytest.skip("requires a filesystem with distinct Unicode spellings")
        other.write_text("Unrelated note")
    if fault == "new_symlink":
        (paths.root / NEW).rename(paths.root / "real.md")
        (paths.root / NEW).symlink_to("real.md")
    monkeypatch.setattr(parsers, "parse", lambda _: pytest.fail("not safe to read"))
    anchors = {}
    policy = replace(curate_yml.resolve_curate_policy(None)[0], source_include=("**",))
    evidence._moved_passages(paths, ids, policy, report_anchors=anchors)
    assert not anchors
    item, = evidence._span_items(paths.state_db, ids)
    assert item.evidence_status == "stale" and item.locator is None
    assert not context_service._locator_map(paths.state_db, [item])
