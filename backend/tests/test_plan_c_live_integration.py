"""P7 — live pipeline integration (claim-grounded cutover).

Pins the live wiring that lands the Plan C graph-quality compiler into the
serving path (SYSTEM_BEHAVIOR §27.2/§27.5/§27.6/§27.8):

1. ``persist_graph_data`` writes ``graph_relation_supports`` rows keyed by the
   source's lineage, so a relation reaches the >=1-independent-lineage
   ``active`` floor (v0.43.0; only 0 lineages is ``unsupported``).
2. Two INDEPENDENT sources asserting the same proposition aggregate onto the
   SAME relation rather than creating a second one; one source alone is already
   ``active``, and the second adds corroboration as a confidence signal.
3. ``compile_global_l3`` grounds community reports on the claim-grounded
   ``rebuild_graph_generation`` path (no broad-span fallback).
4. ``wiki lint`` gains a Graph Quality section that surfaces ``graph_audit``
   violations.
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
from pathlib import Path

import pytest

from curator import config as cfg
from curator import db, db_sync, search
from curator import lint as lint_mod
from curator.llm import ChatMessage
from curator.pipeline import compile as compile_mod
from curator.pipeline import community_reports
from curator.retrieval import materializer

# Two textually-identical sources with DISTINCT content hashes: the fake LLM
# extracts the SAME proposition from each, so they corroborate one relation while
# contributing two INDEPENDENT source lineages (the content_hash is the lineage).
SOURCE_A = """\
# Residual Learning

Residual connections make very deep networks easier to optimize.

They address the degradation problem in deep networks.
"""

SOURCE_B = SOURCE_A


class GraphFakeClient:
    """Returns contract JSON citing real span ids, always asserting the SAME
    proposition (ResNet --addresses--> degradation problem) regardless of the
    source text — so two independent sources corroborate one relation."""

    model = "fake"

    def chat(self, messages: list[ChatMessage], *, json_mode=False, temperature=0.3) -> str:
        text = "\n".join(m.content for m in messages)
        span_ids = re.findall(r"SPAN-[0-9a-f]{8}", text)
        first = span_ids[0] if span_ids else "SPAN-00000000"
        if "Extract the knowledge units" in text:
            return json.dumps(
                {
                    "units": [
                        {
                            "canonical_name": "Residual learning eases optimization",
                            "unit_type": "claim",
                            "statement": "Residual connections make deep networks easier to optimize.",
                            "source_span_ids": [first],
                            "confidence": 0.9,
                            "truth_status": "source_supported",
                        }
                    ]
                }
            )
        if "Extract entities and relations" in text:
            return json.dumps(
                {
                    "entities": [
                        {"canonical_name": "ResNet", "entity_type": "method",
                         "source_span_ids": [first]},
                        {"canonical_name": "degradation problem", "entity_type": "concept",
                         "source_span_ids": [first]},
                    ],
                    "relations": [
                        {"source": "ResNet", "target": "degradation problem",
                         "relation_type": "addresses", "assertion_source": "source_states",
                         "source_span_ids": [first], "confidence": 0.9},
                    ],
                }
            )
        if "Write the community report" in text:
            return json.dumps(
                {
                    "title": "Residual learning community",
                    "summary": "ResNet addresses the degradation problem.",
                    "full_content": "Report body.",
                    "findings": [{"summary": "ResNet addresses degradation",
                                  "source_span_ids": [first], "rank": 0.8}],
                    "contradictions": [],
                    "source_span_ids": [first],
                    "rank": 0.7,
                }
            )
        if "Write the cross-cutting syntheses" in text:
            return json.dumps({"syntheses": [{
                "title": "Residual learning",
                "statement": "Residual connections ease optimization in deep networks.",
                "source_span_ids": [first],
            }]})
        return "{}"


def _layer_status(paths, source_id: int, layer: str) -> str | None:
    with db.connect(paths.state_db) as conn:
        row = conn.execute(
            f"SELECT {layer}_status FROM sources WHERE id = ?", (source_id,)
        ).fetchone()
    return row[0] if row else None


def _seed_source(paths, relpath: str, text: str, content_hash: str, context_id: str) -> None:
    src = paths.root / relpath
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_text(text, encoding="utf-8")
    with db.connect(paths.state_db) as conn:
        conn.execute(
            "INSERT INTO sources (relpath, content_hash, file_type, bytes, added_at, "
            "context_id, l1_status) VALUES (?, ?, ?, ?, datetime('now'), ?, 'done')",
            (relpath, content_hash, "md", len(text), context_id),
        )


@pytest.fixture()
def vault():
    with tempfile.TemporaryDirectory() as t:
        paths = cfg.WikiPaths(Path(t))
        db.init_db(paths.state_db)
        yield paths


def test_persist_writes_relation_support_with_source_lineage(vault) -> None:
    """A single source's compile writes one verified graph_relation_supports row
    keyed by the source's content lineage; one lineage => ACTIVE (v0.43.0).

    This is the end-to-end shape of the ordinary case: one paper is ingested and
    asserts a proposition. Before v0.43.0 that quarantined as
    `copied_source_only`, which meant a vault of distinct papers produced an
    almost entirely quarantined graph and no L3/L4 at all."""
    paths = vault
    _seed_source(paths, "04_Resources/a.md", SOURCE_A, "hash-a", "CTX-aaaa1111")
    compile_mod.compile_source_l2(paths, GraphFakeClient(), 1)

    with db.connect(paths.state_db) as conn:
        rel = conn.execute("SELECT id FROM graph_relations").fetchone()
        assert rel is not None, "the relation must persist"
        supports = conn.execute(
            "SELECT support_status, source_lineage_hash, knowledge_unit_id "
            "FROM graph_relation_supports WHERE relation_id = ?",
            (rel["id"],),
        ).fetchall()
    assert supports, "persist_graph_data must write a graph_relation_supports row"
    assert all(s["support_status"] == "verified" for s in supports)
    lineages = {s["source_lineage_hash"] for s in supports}
    assert len(lineages) == 1, "one source contributes exactly one independent lineage"

    status = db.compile_relation_lifecycle(paths.state_db, relation_id=rel["id"])
    assert status == "active", (
        "one ingested paper asserting a proposition is legitimate support and must "
        f"enter topology; got {status!r}"
    )
    with db.connect(paths.state_db) as conn:
        reason = conn.execute(
            "SELECT quarantine_reason FROM graph_relations WHERE id = ?", (rel["id"],)
        ).fetchone()[0]
    assert reason == "", f"an active relation carries no quarantine reason; got {reason!r}"


def test_two_independent_sources_corroborate_relation_active(vault) -> None:
    """Two INDEPENDENT sources (distinct content lineage) asserting the SAME
    proposition aggregate onto ONE relation (>=2 distinct lineages) -> active,
    and compile_global_l3 grounds a claim-grounded report on it (§27.2/§27.5)."""
    paths = vault
    client = GraphFakeClient()
    _seed_source(paths, "04_Resources/a.md", SOURCE_A, "hash-a", "CTX-aaaa1111")
    _seed_source(paths, "04_Resources/b.md", SOURCE_B, "hash-b", "CTX-bbbb2222")
    compile_mod.compile_source_l2(paths, client, 1)
    compile_mod.compile_source_l2(paths, client, 2)

    with db.connect(paths.state_db) as conn:
        rels = conn.execute("SELECT id FROM graph_relations").fetchall()
        assert len(rels) == 1, "the same proposition aggregates onto one relation"
        rel_id = rels[0]["id"]
        lineages = conn.execute(
            "SELECT COUNT(DISTINCT source_lineage_hash) FROM graph_relation_supports "
            "WHERE relation_id = ? AND support_status = 'verified'",
            (rel_id,),
        ).fetchone()[0]
    assert lineages == 2, "two independent sources => two independent lineages"

    concept_ids = compile_mod.compile_global_l3(paths, client)
    assert concept_ids, "a corroborated active relation must ground a community report"

    with db.connect(paths.state_db) as conn:
        status = conn.execute(
            "SELECT lifecycle_status FROM graph_relations WHERE id = ?", (rel_id,)
        ).fetchone()[0]
    assert status == "active", "≥2 independent lineages promotes the relation to active"

    reports = db.list_community_reports(paths.state_db)
    assert reports, "the claim-grounded path emits a report"
    assert rel_id in reports[0]["relation_ids"], "report cites the exact active relation"


def test_wiki_lint_surfaces_graph_quality_violation(vault) -> None:
    """`wiki lint` gains a Graph Quality section: an active relation with NO
    verified independent lineage is surfaced as a graph-audit violation (§27.6).
    The fixture forces 0 lineages, so it holds at any threshold value."""
    paths = vault
    # Two canonical entities + an active relation with NO supporting lineage:
    # a hand-forced inconsistency the read-only audit must catch.
    with db.connect(paths.state_db) as conn:
        src = db.upsert_graph_entity(paths.state_db, canonical_name="A",
                                     entity_type="method", conn=conn)
        tgt = db.upsert_graph_entity(paths.state_db, canonical_name="B",
                                     entity_type="method", conn=conn)
        rel = db.upsert_graph_relation(paths.state_db, source_entity_id=src,
                                       target_entity_id=tgt, relation_type="x",
                                       confidence=0.9, conn=conn)
        conn.execute(
            "UPDATE graph_relations SET lifecycle_status = 'active' WHERE id = ?",
            (rel,),
        )

    issues = lint_mod.graph_quality(paths)
    codes = {i.context.get("code") for i in issues}
    assert "active_relation_insufficient_support" in codes, (
        "lint Graph Quality must surface the graph_audit violation"
    )
    assert any(i.check == lint_mod.CheckId.GRAPH_QUALITY for i in issues)


@pytest.mark.parametrize("break_evidence", [
    "UPDATE knowledge_units SET retired_at='yesterday'",
    "UPDATE knowledge_units SET support_status='stale'",
    "UPDATE compiler_generations SET status='discarded'",
    "UPDATE sources SET content_hash='edited'",
    "UPDATE graph_relation_supports SET source_lineage_hash='older'",
    "UPDATE knowledge_units SET source_span_ids='[]'",
    "UPDATE claim_supports SET support_status='failed'",
    "UPDATE source_spans SET content_hash='edited-' || id",
    "tombstoned span",
])
def test_rebuild_quarantines_contradicted_proof_and_preserves_history(vault, break_evidence):
    _seed_source(vault, "04_Resources/a.md", SOURCE_A, "hash-a", "CTX-aaaa1111")
    path = vault.state_db
    compile_mod.compile_source_l2(vault, GraphFakeClient(), 1)
    db.rebuild_graph_generation(path)
    before, = db.list_community_reports(path)
    future = "2099-01-01T00:00:00.000000Z"
    with db.connect(path) as conn:
        conn.execute("UPDATE graph_relation_supports SET updated_at=?", (future,))
        if break_evidence == "tombstoned span":
            db_sync.record_tombstone_on_connection(conn, "source_spans", before["source_span_ids"][0])
            conn.execute("DELETE FROM source_spans")
        else:
            conn.execute(break_evidence)
    assert any(issue["code"] == "active_relation_insufficient_support" for issue in db.graph_audit(path))
    with db.connect(path) as conn:
        assert conn.execute("SELECT support_status FROM graph_relation_supports").fetchone()[0] == "verified"
        conn.execute("BEGIN IMMEDIATE")
        assert db.rebuild_graph_generation(path, conn=conn)["retired"] == 1
        conn.rollback()
    # Rollback preserves history without making disproved evidence eligible.
    assert db.list_community_reports(path, include_retired=True) == [before]
    assert db.list_community_reports(path) == []
    assert db.rebuild_graph_generation(path)["retired"] == 1
    assert db.rebuild_graph_generation(path)["retired"] == 0
    assert db.graph_audit(path) == []
    with db.connect(path) as conn:
        state = conn.execute("SELECT lifecycle_status,quarantine_reason FROM graph_relations").fetchone()
        assert tuple(state) == ("quarantined", "unsupported")
        support = conn.execute("SELECT * FROM graph_relation_supports").fetchone()
        assert support["support_status"] == "stale" and support["updated_at"] > future


def test_rebuild_preserves_sibling_without_reassigning_stale_prose(vault):
    path = vault.state_db
    for index, label in enumerate(("a", "b"), 1):
        _seed_source(vault, f"04_Resources/{label}.md", SOURCE_A, f"hash-{label}", f"CTX-{label}aaa1111")
        compile_mod.compile_source_l2(vault, GraphFakeClient(), index)
    with db.connect(path) as conn:
        conn.execute("UPDATE graph_relations SET description='invalid latest explanation'")
        first, second = conn.execute("SELECT * FROM graph_relation_supports ORDER BY source_lineage_hash")
    db.rebuild_graph_generation(path)
    materializer.materialize_search_documents(path)
    doc_id = f"DOC-graph_relation-{first['relation_id']}"
    old = db.get_search_document(path, doc_id)
    assert old["body"] == "invalid latest explanation"
    with db.connect(path) as conn:
        conn.execute("UPDATE graph_relation_supports SET updated_at='2099-01-01T00:00:00.000000Z'")
        conn.execute("UPDATE sources SET content_hash='hash-new' WHERE id=2")
    assert any(issue["code"] == "report_finding_without_active_support" for issue in db.graph_audit(path))
    db.rebuild_graph_generation(path)
    report, = db.list_community_reports(path)
    assert report["source_span_ids"] == json.loads(first["source_span_ids"])
    assert db.graph_audit(path) == []

    class InspectPrompt(GraphFakeClient):
        def chat(self, messages, **kwargs):
            assert all("invalid latest explanation" not in m.content for m in messages)
            return super().chat(messages, **kwargs)

    assert community_reports.generate_report_prose(path, InspectPrompt(), report) == report["id"]
    materializer.materialize_search_documents(path)
    document = db.get_search_document(path, doc_id)
    assert document["body"] == document["title"]
    assert document["provenance"]["source_span_ids"] == report["source_span_ids"]
    assert document["dependency_hash"] != old["dependency_hash"]
    with db.connect(path) as conn:
        assert conn.execute("SELECT description FROM graph_relations").fetchone()[0] == "invalid latest explanation"
        stale = conn.execute("SELECT updated_at FROM graph_relation_supports WHERE support_status='stale'").fetchone()[0]
        conn.execute("UPDATE sources SET content_hash='hash-b' WHERE id=2")
    db.upsert_graph_relation_support(
        path, relation_id=second["relation_id"], knowledge_unit_id=second["knowledge_unit_id"],
        source_span_ids=json.loads(second["source_span_ids"]), source_lineage_hash="hash-b",
    )
    with db.connect(path) as conn:
        revived = conn.execute("SELECT * FROM graph_relation_supports WHERE source_lineage_hash='hash-b'").fetchone()
        assert revived["support_status"] == "verified" and revived["updated_at"] > stale
    db.rebuild_graph_generation(path)
    assert len(db.list_community_reports(path)[0]["source_span_ids"]) == 2


@pytest.mark.parametrize("pending", [
    "UPDATE knowledge_units SET generation_id='GEN-pending-peer'",
    "UPDATE compiler_generations SET status='staged'",
    "UPDATE knowledge_units SET support_status='unchecked'",
    "UPDATE claim_supports SET support_status='unchecked'",
])
def test_partial_peer_owner_is_not_tombstoned(vault, pending):
    _seed_source(vault, "04_Resources/a.md", SOURCE_A, "hash-a", "CTX-aaaa1111")
    path = vault.state_db
    compile_mod.compile_source_l2(vault, GraphFakeClient(), 1)
    db.rebuild_graph_generation(path)
    report, = db.list_community_reports(path)
    with db.connect(path) as conn:
        conn.execute(pending)
        support = conn.execute("SELECT * FROM graph_relation_supports").fetchone()
    assert db.graph_audit(path)
    with pytest.raises(RuntimeError, match="grounding changed"):
        community_reports.generate_report_prose(path, GraphFakeClient(), report)
    assert db.compile_relation_lifecycle(path, relation_id=support["relation_id"]) == "quarantined"
    db.rebuild_graph_generation(path)
    assert not db.list_community_reports(path)
    materializer.materialize_search_documents(path)
    with db.connect(path) as conn:
        assert conn.execute("SELECT * FROM graph_relation_supports").fetchone() == support
        assert not conn.execute(
            "SELECT 1 FROM search_documents WHERE record_type IN ('graph_relation','community_report')"
        ).fetchone()
        # Contradictory ownership still defeats a pending generation.
        conn.execute("UPDATE knowledge_units SET support_status='failed', generation_id='GEN-missing'")
    db.rebuild_graph_generation(path)
    with db.connect(path) as conn:
        assert conn.execute("SELECT support_status FROM graph_relation_supports").fetchone()[0] == "stale"


@pytest.mark.parametrize("omitted", [
    "claim_supports", "source_spans", "knowledge_units", "compiler_generations", "graph_relation_supports",
    "graph_relations", "graph_entities",
])
def test_partial_import_defers_evidence_then_recovers_on_both_peers(vault, tmp_path, omitted):
    _seed_source(vault, "04_Resources/a.md", SOURCE_A, "hash-a", "CTX-aaaa1111")
    compile_mod.compile_source_l2(vault, GraphFakeClient(), 1)
    owner, peer = vault.state_db, tmp_path / "peer.sqlite"
    db.rebuild_graph_generation(owner)
    report, = db.list_community_reports(owner)
    community_reports.generate_report_prose(owner, GraphFakeClient(), report)
    db.init_db(peer)
    payload = tmp_path / "transfer.jsonl"
    db_sync.export_knowledge(owner, payload, tables=[t for t in db_sync.SYNC_TABLES if t != omitted])
    assert not db_sync.import_knowledge(peer, payload).rejected
    # A peer can receive a published relation and report before any proof.
    # Keep the inspection view, but never index or traverse the unsupported row.
    assert db.list_community_reports(peer, include_retired=True)
    assert bool(db.relation_neighborhood(peer, report["entity_ids"])) == (omitted != "graph_relations")
    materializer.materialize_search_documents(peer)
    with db.connect(peer) as conn:
        original = conn.execute("SELECT * FROM graph_relation_supports").fetchone()
        assert not conn.execute(
            "SELECT 1 FROM search_documents WHERE record_type IN ('graph_relation','community_report')"
        ).fetchone()
    assert not db.relation_neighborhood(peer, report["entity_ids"], lifecycle_status="active")
    assert not db.list_community_reports(peer)
    db.rebuild_graph_generation(peer)
    assert not db.list_community_reports(peer)
    assert not db.graph_audit(peer)
    with db.connect(peer) as conn:
        assert conn.execute("SELECT * FROM graph_relation_supports").fetchone() == original
    for source, dest in ((owner, peer), (peer, owner)):
        db_sync.export_knowledge(source, payload)
        assert not db_sync.import_knowledge(dest, payload).rejected
        db.rebuild_graph_generation(dest)
        restored, = db.list_community_reports(dest)
        assert restored["source_span_ids"] == report["source_span_ids"]
        assert restored["full_content"]
        assert db.graph_audit(dest) == []


def test_indexed_reports_recheck_claims_before_the_next_rebuild(vault, monkeypatch):
    path = vault.state_db
    _seed_source(vault, "04_Resources/a.md", SOURCE_A, "hash-a", "CTX-aaaa1111")
    compile_mod.compile_source_l2(vault, GraphFakeClient(), 1)
    db.rebuild_graph_generation(path)
    report, = db.list_community_reports(path)
    community_reports.generate_report_prose(path, GraphFakeClient(), report)
    linked = db.upsert_community_report(
        path, community_key="linked", summary="degradation", relation_ids=report["relation_ids"],
        source_span_ids=report["source_span_ids"],
    )
    standalone = db.upsert_community_report(path, community_key="standalone", summary="degradation")
    materializer.materialize_search_documents(path)
    monkeypatch.setattr(cfg, "load_config", lambda _: {"search": {"query_expansion": False}})

    def lookup(*, persist=False):
        return search.query(vault, "degradation", mode="lex", families={"community_report"}, persist=persist)

    expected = {report["id"], linked, standalone}
    assert {hit.docid for hit in lookup()} == expected
    # A peer invalidates the proof alone. Both the indexed and the stored
    # prose still agree, but neither can authorize a citation or a trace.
    with db.connect(path) as conn:
        conn.execute("UPDATE claim_supports SET support_status='failed'")
    result = lookup(persist=True)
    assert [hit.docid for hit in result] == [standalone]
    assert "stale graph evidence omitted during index refresh" in result.warnings
    trace = db.get_query_trace(path, result.trace_id)
    assert trace["source_span_ids"] == []
    for stale in (report["id"], linked):
        assert stale not in str(result.retrieval_trace)
        assert stale not in str(trace)

    # Restoring the claim makes both reports immediately readable again.
    with db.connect(path) as conn:
        conn.execute("UPDATE claim_supports SET support_status='verified'")
    assert {hit.docid for hit in lookup()} == expected

    # A malformed peer revision cannot invalidate the other candidates.
    with db.connect(path) as conn:
        conn.execute("UPDATE community_reports SET relation_ids='[{}]' WHERE id=?", (linked,))
        conn.execute("UPDATE community_reports SET source_span_ids='[{}]' WHERE id=?", (report["id"],))
    assert [hit.docid for hit in lookup()] == [standalone]


def test_missing_claim_does_not_override_a_valid_sibling(vault):
    path = vault.state_db
    for index, label in enumerate(("a", "b"), 1):
        _seed_source(vault, f"04_Resources/{label}.md", SOURCE_A, f"hash-{label}", f"CTX-{label}aaa1111")
        compile_mod.compile_source_l2(vault, GraphFakeClient(), index)
    db.rebuild_graph_generation(path)
    prior, = db.list_community_reports(path)
    with db.connect(path) as conn:
        first, second = conn.execute("SELECT * FROM graph_relation_supports ORDER BY source_lineage_hash")
        conn.execute("DELETE FROM claim_supports WHERE knowledge_unit_id=?", (second["knowledge_unit_id"],))
        conn.execute("UPDATE graph_relations SET description='pending sibling'")
    # The graph still has one valid sibling. The old report cites both.
    with pytest.raises(RuntimeError, match="grounding changed"):
        community_reports.generate_report_prose(path, GraphFakeClient(), prior)
    assert not db.list_community_reports(path)
    materializer.materialize_search_documents(path)
    with db.connect(path) as conn:
        assert not conn.execute("SELECT 1 FROM search_documents WHERE record_type='community_report'").fetchone()
        assert conn.execute("SELECT 1 FROM search_documents WHERE record_type='graph_relation'").fetchone()
    db.rebuild_graph_generation(path)
    report, = db.list_community_reports(path)
    assert report["source_span_ids"] == json.loads(first["source_span_ids"])
    with db.connect(path) as conn:
        assert conn.execute("SELECT * FROM graph_relation_supports WHERE source_lineage_hash='hash-b'").fetchone() == second
    relation, = db.relation_neighborhood(path, report["entity_ids"], lifecycle_status="active")
    assert relation["source_span_ids"] == report["source_span_ids"] and not relation["description"]
    assert not db.graph_audit(path)


def test_linked_legacy_proof_loss_invalidates_stamped_synthesis(vault):
    from curator.pipeline import synthesis

    path = vault.state_db
    _seed_source(vault, "04_Resources/a.md", SOURCE_A, "hash-a", "CTX-aaaa1111")
    compile_mod.compile_source_l2(vault, GraphFakeClient(), 1)
    db.rebuild_graph_generation(path)
    report, = db.list_community_reports(path)
    linked = db.upsert_community_report(
        path, community_key="linked", full_content="degradation", relation_ids=report["relation_ids"],
        source_span_ids=report["source_span_ids"],
    )
    synthesis.generate_synthesis(vault, GraphFakeClient())
    nodes, reports = synthesis.global_evidence_rows(path)
    assert nodes and linked in {r["id"] for r in reports}
    with db.connect(path) as conn:
        conn.execute("UPDATE claim_supports SET support_status='failed'")
    assert synthesis.global_evidence_rows(path) == ([], [])
    assert not synthesis.current_synthesis_nodes(path)
    assert db.get_community_report(path, linked)["full_content"]
    with db.connect(path) as conn:
        conn.execute("UPDATE claim_supports SET support_status='verified'")
    assert synthesis.global_evidence_rows(path) == (nodes, reports)


@pytest.mark.parametrize("bad", ["[{}]", "{}", "invalid", '[" "]'])
def test_malformed_report_is_not_standalone_evidence(vault, bad):
    from curator.pipeline import synthesis

    path = vault.state_db
    good = db.upsert_community_report(path, community_key="good", full_content="intact")
    broken = db.upsert_community_report(path, community_key="broken", full_content="not standalone")
    with db.connect(path) as conn:
        conn.execute("UPDATE community_reports SET relation_ids=? WHERE id=?", (bad, broken))
    assert [r["id"] for r in synthesis.global_evidence_rows(path)[1]] == [good]
    assert len(db.list_community_reports(path, include_retired=True)) == 2
    materializer.materialize_search_documents(path)
    assert not db.fts_search(path, "standalone")


@pytest.mark.parametrize("bad", [
    pytest.param(json.dumps([chr(0xD800)]), id="unpaired-surrogate"),
    pytest.param("[" * sys.getrecursionlimit() + "]" * sys.getrecursionlimit(), id="deep-array"),
])
def test_unreadable_peer_ids_do_not_block_other_reports_or_audit(vault, tmp_path, bad):
    from curator.pipeline import synthesis

    owner = vault.state_db
    good = db.upsert_community_report(owner, community_key="good", full_content="intact")
    broken = db.upsert_community_report(owner, community_key="broken", full_content="diagnostic")
    with db.connect(owner) as conn:
        conn.execute("UPDATE community_reports SET relation_ids=? WHERE id=?", (bad, broken))

    # The sync payload wraps report arrays in JSON strings. Both records
    # can arrive intact even when one inner array is unsafe to consume.
    peer = tmp_path / "peer.sqlite"
    db.init_db(peer)
    batch = tmp_path / "reports.jsonl"
    db_sync.export_knowledge(owner, batch, tables=["community_reports"])
    assert db_sync.import_knowledge(peer, batch).inserted == 2
    assert [r["id"] for r in synthesis.global_evidence_rows(peer)[1]] == [good]
    assert db.get_community_report(peer, broken)["full_content"] == "diagnostic"
    assert {r["id"] for r in db.list_community_reports(peer, include_retired=True)} == {good, broken}
    materializer.materialize_search_documents(peer)
    assert db.fts_search(peer, "intact") and not db.fts_search(peer, "diagnostic")
    with db.connect(peer) as conn:
        assert conn.execute("SELECT relation_ids FROM community_reports WHERE id=?", (broken,)).fetchone()[0] == bad
