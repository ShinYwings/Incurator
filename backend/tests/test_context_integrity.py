"""Evidence must survive transport and verification without changing its meaning."""

import json

import pytest

from curator import config as cfg
from curator import db
from curator.context_service import ContextService, _item_payload, _locator_map
from curator.pipeline import synthesis
from curator.retrieval.models import EvidenceItem, QueryRequest
from curator.retrieval.orchestrator import _context_evidence_block

from .graph_support import add_support, support_existing


@pytest.fixture
def vault(tmp_path, monkeypatch):
    monkeypatch.setattr(cfg, "get_vault_cache_dir", lambda _: tmp_path / "cache")
    monkeypatch.setattr(cfg, "load_config", lambda _: {"search": {"query_expansion": False}})
    paths = cfg.WikiPaths(tmp_path)
    path = paths.state_db
    db.init_db(path)
    with db.connect(path) as conn:
        conn.execute(
            "INSERT INTO sources (relpath,content_hash,file_type,bytes,added_at) "
            "VALUES ('A.md', 'h', 'md', 1, 'now')"
        )
    span = db.upsert_source_span(
        path, source_id=1, relpath="A.md", span_type="paragraph",
        content_hash="hash", text_preview="An observation.",
    )
    return paths, span


def verify(service, pack, item):
    return service.context_verify(
        pack_id=pack["pack_id"], verification_handle=item["verification_handle"],
        expected_snapshot_id=pack["snapshot"]["snapshot_id"],
    )


@pytest.mark.parametrize("truth", ["derived_insight", "contradiction", "promoted_human_truth", "source_supported"])
def test_claim_keeps_its_own_truth_and_artifact_behind_the_projection(vault, truth):
    paths, sid = vault
    path = paths.state_db
    uid = db.upsert_knowledge_unit(
        path, unit_type="claim", canonical_name="Rotation", statement="Rotation by an angle",
        source_span_ids=[sid], source_id=1, atom_node_id="ATM-a", truth_status=truth,
    )
    gen = db.create_compiler_generation(path, source_id=1, prompt_contract_version="test")
    with db.connect(path) as conn:
        conn.execute("UPDATE knowledge_units SET support_status='verified',generation_id=?", (gen,))
        conn.execute(
            "INSERT INTO atoms (id,parent_source,claim_type,last_updated,contradicts) "
            "VALUES ('ATM-a','CTX-a','claim','now',?)", (json.dumps(["ATM-other"]),),
        )
    db.publish_compiler_generation(path, gen)
    db.upsert_search_document(
        path, record_type="knowledge_unit", record_id=uid, title="Rotation", body="Rotation by an angle",
        projection_path="02_Atoms/ATM-a.md", content_hash="hash", dependency_hash="d",
        provenance={"source_span_ids": [sid], "support_status": "verified", "truth_status": truth},
    )
    db.record_artifact_dependency(
        path, artifact_id=uid, artifact_type="knowledge_unit", depends_on_id="KNU-origin",
        depends_on_type="knowledge_unit", dependency_hash="dep",
    )
    service = ContextService(paths)
    pack = service.context_fetch(QueryRequest(question="rotation", mode="local"))
    item, = pack["items"]
    assert item["record_id"] == "02_Atoms/ATM-a.md"
    assert item["truth_state"] == truth and item["support_state"] == "verified"
    assert f"truth={truth}" in _context_evidence_block(pack["items"])
    reply = verify(service, pack, item)
    assert reply["dependencies"] == sorted([sid, "KNU-origin"])
    assert reply["contradictions"] == (["ATM-other", uid] if truth == "contradiction" else ["ATM-other"])
    assert reply["warnings"][0] == "checked recorded links only; semantic consistency not evaluated"
    with db.connect(path) as conn:
        conn.execute("UPDATE atoms SET contradicts='[{}]'")
    assert "recorded link list unreadable" in verify(service, pack, item)["warnings"]
    # A refreshed claim can keep its typed ID and the same source epoch.
    with db.connect(path) as conn:
        if truth == "source_supported":
            conn.execute("UPDATE compiler_generations SET status='discarded'")
        else:
            conn.execute("UPDATE knowledge_units SET statement='Replacement'")
    assert verify(service, pack, item)["error_type"] == "snapshot_conflict"


@pytest.mark.parametrize("first", [True, False])
def test_one_valid_citation_cannot_cover_a_missing_span(vault, first):
    paths, sid = vault
    refs = [sid, sid, "SPAN-missing"]
    item = EvidenceItem("KNU-test", "knowledge_unit", "", "Claim", source_span_ids=refs if first else refs[::-1])
    locators = _locator_map(paths.state_db, [item])
    item.locator = locators[sid]
    payload = _item_payload(item, locators)
    assert payload["truth_state"] == "orphaned_support" and payload["freshness_state"] == "stale"
    assert payload["locator"]["relpath"] == "A.md"


def test_dangling_source_does_not_authorize_a_cached_locator(vault):
    paths, sid = vault
    item = EvidenceItem(sid, "source_span", "", "Body", source_span_ids=[sid])
    item.locator = _locator_map(paths.state_db, [item])[sid]
    with db.connect(paths.state_db) as conn:
        conn.execute("DELETE FROM source_spans WHERE id=?", (sid,))
    payload = _item_payload(item, _locator_map(paths.state_db, [item]))
    assert payload["truth_state"] == "orphaned_support"
    assert payload["locator"]["locator_status"] == "unavailable"


@pytest.mark.parametrize("restricted", [False, True])
@pytest.mark.parametrize("edge_class", ["authored", "extracted"])
def test_verify_graph_conflict_respects_the_pack_source_filter(vault, restricted, edge_class):
    paths, sid = vault
    a, b = [db.upsert_graph_entity(
        paths.state_db, canonical_name=name, entity_type="concept", source_span_ids=[sid],
        knowledge_unit_ids=["KNU-origin"],
    ) for name in ("Rotation", "Other")]
    rid = db.upsert_graph_relation(
        paths.state_db, source_entity_id=b, target_entity_id=a, relation_type="contradicts",
        lifecycle_status="active", edge_class=edge_class,
    )
    if edge_class == "extracted":
        support_existing(paths.state_db, rid, [sid])
    if restricted:
        (paths.root / "curate.yml").write_text('project: Scoped\nsources:\n  include: ["A.md"]\n')
    service = ContextService(paths)
    pack = service.context_fetch(QueryRequest(question="rotation", workspace_path=str(paths.root), mode="local"))
    item = next(i for i in pack["items"] if i["record_id"] == a)
    reply = verify(service, pack, item)
    assert reply["dependencies"] == ([sid] if restricted else sorted([sid, "KNU-origin"]))
    assert reply["contradictions"] == ([] if restricted else [rid])
    if restricted:
        assert rid not in json.dumps(reply) and len(reply["warnings"]) > 1
    with db.connect(paths.state_db) as conn:
        conn.execute("UPDATE claim_supports SET support_status='failed'")
    expected = [rid] if edge_class == "authored" and not restricted else []
    assert verify(service, pack, item)["contradictions"] == expected
    with db.connect(paths.state_db) as conn:
        conn.execute("UPDATE graph_entities SET resolution_state='redirected',redirect_to_entity_id=? "
                     "WHERE id=?", (b, a))
    assert verify(service, pack, item)["error_type"] == "snapshot_conflict"


def test_failed_claim_cannot_borrow_a_peer_claims_contradiction(vault):
    paths, sid = vault
    path = paths.state_db
    a, b = [db.upsert_graph_entity(
        path, canonical_name=name, entity_type="concept", source_span_ids=[sid],
    ) for name in ("Rotation", "Other")]
    rid = db.upsert_graph_relation(
        path, source_entity_id=a, target_entity_id=b, relation_type="contradicts",
        lifecycle_status="active", source_span_ids=[sid],
    )
    support_existing(path, rid, [sid])
    with db.connect(path) as conn:
        uid = conn.execute("SELECT id FROM knowledge_units").fetchone()[0]
        add_support(conn, rid, "KNU-peer", "other", "independent")
    db.upsert_search_document(
        path, record_type="knowledge_unit", record_id=uid, title="test", body="fact",
        content_hash="hash", dependency_hash="d",
        provenance={"source_span_ids": [sid], "support_status": "verified", "truth_status": "source_supported"},
    )
    service = ContextService(paths)
    claim_pack = service.context_fetch(QueryRequest(question="fact", mode="local"))
    claim, = claim_pack["items"]
    entity_pack = service.context_fetch(QueryRequest(question="rotation", mode="local"))
    entity = next(i for i in entity_pack["items"] if i["record_id"] == a)
    assert verify(service, claim_pack, claim)["contradictions"] == [rid]
    with db.connect(path) as conn:
        conn.execute("UPDATE claim_supports SET support_status='failed' WHERE knowledge_unit_id=?", (uid,))
    assert verify(service, entity_pack, entity)["contradictions"] == [rid]
    assert verify(service, claim_pack, claim)["contradictions"] == []


def test_verify_synthesis_retains_its_reports_and_source(vault):
    paths, sid = vault
    report = db.upsert_community_report(
        paths.state_db, community_key="group", title="Report", full_content="Body", source_span_ids=[sid],
    )
    digest = synthesis.corpus_dependency_hash(db.list_community_reports(paths.state_db))
    node = db.upsert_synthesis_node(
        paths.state_db, title="Theme", statement="A theme",
        dependency_hash=synthesis.layer_dependency_hash(digest, 1),
        community_report_ids=[report], source_span_ids=[sid],
    )
    service = ContextService(paths)
    pack = service.context_fetch(QueryRequest(question="themes", mode="global"))
    assert pack["route"] == "global"
    assert [i["record_id"] for i in pack["items"]] == [node, report]
    assert all(i["truth_state"] == "derived" for i in pack["items"])
    l4, l3 = pack["items"]
    assert verify(service, pack, l3)["dependencies"] == [sid]
    reply = verify(service, pack, l4)
    assert reply["dependencies"] == sorted([sid, report])
    assert not reply["contradictions"] and reply["warnings"]
    with db.connect(paths.state_db) as conn:
        conn.execute("UPDATE community_reports SET retired_at='now'")
    for item in (l3, l4):
        assert verify(service, pack, item)["error_type"] == "snapshot_conflict"


def test_verification_uses_the_same_live_relation_evidence_as_search(vault):
    paths, sid = vault
    path = paths.state_db
    a, b = [db.upsert_graph_entity(path, canonical_name=name, entity_type="concept") for name in ("A", "B")]
    rid = db.upsert_graph_relation(
        path, source_entity_id=a, target_entity_id=b, relation_type="contradicts",
        description="Contrasting claims", source_span_ids=[sid], lifecycle_status="active",
    )
    support_existing(path, rid, [sid])
    db.upsert_search_document(
        path, record_type="graph_relation", record_id=rid, title="A contradicts B", body="Contrasting claims",
        content_hash="hash", dependency_hash="d",
        provenance={"source_span_ids": [sid], "relation_type": "contradicts"},
    )
    service = ContextService(paths)
    pack = service.context_fetch(QueryRequest(question="contrasting", mode="local"))
    item, = pack["items"]
    assert item["truth_state"] == "contradiction"
    reply = verify(service, pack, item)
    assert reply["contradictions"] == [rid]
    with db.connect(path) as conn:
        conn.execute("UPDATE graph_relations SET description='Replacement'")
    assert verify(service, pack, item)["error_type"] == "snapshot_conflict"
    with db.connect(path) as conn:
        conn.execute("UPDATE graph_relations SET description='Contrasting claims'")
        uid = conn.execute("SELECT id FROM knowledge_units").fetchone()[0]
        conn.execute("UPDATE claim_supports SET support_status='failed'")
    assert reply["dependencies"] == sorted([uid, sid])
    assert verify(service, pack, item)["error_type"] == "snapshot_conflict"


def test_same_span_revisions_cannot_rebind_dependencies(vault):
    paths, sid = vault
    service = ContextService(paths)
    path = paths.state_db
    entity = db.upsert_graph_entity(
        path, canonical_name="Rotation", entity_type="concept", description="Old", source_span_ids=[sid],
    )
    report = db.upsert_community_report(
        path, community_key="group", title="Report", summary="Old", full_content="Body",
        findings=[{"summary": "Finding"}], source_span_ids=[sid],
    )
    digest = synthesis.corpus_dependency_hash(db.list_community_reports(path))
    db.upsert_synthesis_node(
        path, title="Theme", statement="A theme", full_content="Explanation",
        dependency_hash=synthesis.layer_dependency_hash(digest, 1), community_report_ids=[report], source_span_ids=[sid],
    )
    local = service.context_fetch(QueryRequest(question="rotation", mode="local"))
    direct = next(i for i in local["items"] if i["record_id"] == entity)
    broad = service.context_fetch(QueryRequest(question="themes", mode="global"))
    l4, l3 = broad["items"]
    assert verify(service, local, direct)["ok"]
    assert verify(service, broad, l3)["ok"] and verify(service, broad, l4)["ok"]
    # In-place prose and input edits leave the source epoch unchanged.
    with db.connect(path) as conn:
        conn.execute("UPDATE synthesis_nodes SET statement='Replaced'")
    assert verify(service, broad, l4)["error_type"] == "snapshot_conflict"
    db.upsert_community_report(
        path, community_key="group", title="Report", summary="New", entity_ids=[entity],
    )
    db.upsert_graph_entity(
        path, canonical_name="Rotation", entity_type="concept", description="New", knowledge_unit_ids=["KNU-2"],
    )
    assert verify(service, broad, l3)["error_type"] == "snapshot_conflict"
    assert verify(service, local, direct)["error_type"] == "snapshot_conflict"


def test_full_projection_survives_clipping_but_not_a_changed_prefix(vault):
    from curator.retrieval.materializer import materialize_search_documents

    paths, sid = vault
    path = paths.state_db
    body = "before " * 220 + "rotation " + "after " * 280
    db.upsert_graph_entity(
        path, canonical_name="Example", entity_type="concept", description=body, source_span_ids=[sid],
    )
    report = db.upsert_community_report(
        path, community_key="group", title="Report", summary="Overview", full_content=body, source_span_ids=[sid],
    )
    digest = synthesis.corpus_dependency_hash(db.list_community_reports(path))
    db.upsert_synthesis_node(
        path, title="Theme", statement="Summary", full_content=body,
        dependency_hash=synthesis.layer_dependency_hash(digest, 1), community_report_ids=[report], source_span_ids=[sid],
    )
    db.upsert_knowledge_unit(
        path, unit_type="claim", canonical_name="Statement", statement=body,
        source_span_ids=[sid], source_id=1, atom_node_id="ATM-a", truth_status="derived_insight",
    )
    gen = db.create_compiler_generation(path, source_id=1, prompt_contract_version="test")
    with db.connect(path) as conn:
        conn.execute("UPDATE knowledge_units SET support_status='verified', generation_id=?", (gen,))
    db.publish_compiler_generation(path, gen)
    materialize_search_documents(path)
    service = ContextService(paths)
    pack = service.context_fetch(QueryRequest(question="rotation", mode="local"))
    by_title = {i["title"]: i for i in pack["items"]}
    assert set(by_title) == {"Statement", "Report", "Theme", "Example"}
    for item in pack["items"]:
        assert len(item["detail"]) == 1200 and verify(service, pack, item)["ok"]
    # Do not rebuild the index. Verification must read the authoritative rows.
    trace = db.get_query_trace(path, pack["trace_id"])
    with db.connect(path) as conn:
        conn.execute("UPDATE knowledge_units SET statement='No longer true: ' || statement")
        conn.execute("UPDATE graph_entities SET canonical_name='Renamed'")
        conn.execute("UPDATE synthesis_nodes SET full_content='Changed' || full_content")
    for title in ("Statement", "Example", "Theme"):
        assert verify(service, pack, by_title[title])["error_type"] == "snapshot_conflict"
    with db.connect(path) as conn:
        conn.execute("UPDATE community_reports SET full_content='Changed' || full_content")
    assert verify(service, pack, by_title["Report"])["error_type"] == "snapshot_conflict"
    assert db.get_query_trace(path, pack["trace_id"]) == trace
