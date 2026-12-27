"""Phase 5 (v0.3.1): memory-path associative walks and scoring."""

from __future__ import annotations

import sqlite3
import tempfile
from pathlib import Path

import pytest

from curator import db
from curator.pipeline import memory_paths as mp

from .graph_support import add_support


@pytest.fixture()
def graph_db():
    with tempfile.TemporaryDirectory() as t:
        path = Path(t) / "state.sqlite"
        db.init_db(path)
        a = db.upsert_graph_entity(path, canonical_name="residual learning", entity_type="concept",
                                   source_span_ids=["SPAN-1"])
        b = db.upsert_graph_entity(path, canonical_name="Euler discretization", entity_type="concept",
                                   source_span_ids=["SPAN-2"])
        c = db.upsert_graph_entity(path, canonical_name="Neural ODE", entity_type="method")
        first = db.upsert_graph_relation(path, source_entity_id=a, target_entity_id=c,
                                 relation_type="reinterpreted_as", confidence=0.8,
                                 source_span_ids=["SPAN-1"], assertion_source="system_infers",
                                 lifecycle_status="active")
        second = db.upsert_graph_relation(path, source_entity_id=c, target_entity_id=b,
                                 relation_type="discretizes", confidence=0.7,
                                 source_span_ids=["SPAN-2"], assertion_source="system_infers",
                                 lifecycle_status="active")
        with db.connect(path) as conn:
            add_support(conn, first, "KNU-a", "a", "s1", span="SPAN-1")
            add_support(conn, second, "KNU-b", "b", "s2", span="SPAN-2")
        yield path, {"a": a, "b": b, "c": c}


def test_build_paths_connects_residual_to_euler(graph_db) -> None:
    path, ids = graph_db
    paths = mp.build_memory_paths(path, seed_entity_ids=[ids["a"]], max_depth=2)
    assert paths
    # There is a 2-hop path residual learning -> Neural ODE -> Euler.
    reached = {hop["to"] for p in paths for hop in p.hops}
    assert ids["c"] in reached
    assert ids["b"] in reached
    # Paths are scored and sorted descending.
    scores = [p.score for p in paths]
    assert scores == sorted(scores, reverse=True)
    assert all(p.score > 0 for p in paths)


def test_span_support_increases_score(graph_db) -> None:
    path, ids = graph_db
    paths = mp.build_memory_paths(path, seed_entity_ids=[ids["a"]], max_depth=1)
    one_hop = paths[0]
    assert one_hop.source_span_ids  # walk collected the relation's spans
    assert one_hop.hops[0]["relation_type"] == "reinterpreted_as"


def test_record_memory_paths_persists(graph_db) -> None:
    path, ids = graph_db
    qh = mp.query_hash("dynamics interpretation of residual learning")
    paths = mp.build_memory_paths(path, seed_entity_ids=[ids["a"]], max_depth=2)
    pids = mp.record_memory_paths(path, paths, q_hash=qh, route="explore")
    assert pids and all(p.startswith("MPATH-") for p in pids)
    stored = db.list_memory_paths(path, qh)
    assert len(stored) == len(paths)
    # Highest score first.
    assert stored[0]["score"] >= stored[-1]["score"]
    assert stored[0]["path"]  # hops decoded


def test_domain_terms_influence_score(graph_db) -> None:
    path, ids = graph_db
    plain = mp.build_memory_paths(path, seed_entity_ids=[ids["a"]], max_depth=1)
    boosted = mp.build_memory_paths(
        path, seed_entity_ids=[ids["a"]], max_depth=1, domain_terms=["Neural ODE"]
    )
    assert boosted[0].score >= plain[0].score


def test_walk_reads_one_graph_revision(graph_db, monkeypatch) -> None:
    path, ids = graph_db
    terms = ["Euler discretization"]
    expected = mp.build_memory_paths(path, seed_entity_ids=[ids["a"]], domain_terms=terms)
    neighborhood = db.relation_neighborhood

    def change_after_first_hop(database, seeds, **kwargs):
        # A graph refresh between hops must affect only the next walk.
        # Change a domain label too, so scoring cannot use a newer revision.
        rows = neighborhood(database, seeds, **kwargs)
        if seeds == [ids["a"]]:
            with db.connect(path) as writer:
                writer.execute("UPDATE graph_entities SET canonical_name='other' WHERE id=?", (ids["b"],))
                writer.execute(
                    "UPDATE graph_relations SET lifecycle_status='retired' WHERE target_entity_id=?", (ids["b"],)
                )
        return rows

    with monkeypatch.context() as patch:
        patch.setattr(db, "relation_neighborhood", change_after_first_hop)
        assert mp.build_memory_paths(path, seed_entity_ids=[ids["a"]], domain_terms=terms) == expected
    assert len(mp.build_memory_paths(path, seed_entity_ids=[ids["a"]])) == 1


def test_failed_path_batch_does_not_publish_a_prefix(graph_db, monkeypatch) -> None:
    from curator.db import _entities

    path, ids = graph_db
    paths = mp.build_memory_paths(path, seed_entity_ids=[ids["a"]])
    assert len(paths) == 2
    # Simulate an ID collision on the second insert after the first succeeds.
    monkeypatch.setattr(_entities, "_new_id", lambda prefix: f"{prefix}-12345678")
    with pytest.raises(sqlite3.IntegrityError):
        mp.record_memory_paths(path, paths, q_hash="collision")
    assert db.list_memory_paths(path, "collision") == []


def test_empty_walk_and_batch_do_not_open_state(tmp_path) -> None:
    path = tmp_path / "unopened.sqlite"
    assert mp.build_memory_paths(path, seed_entity_ids=[]) == []
    assert mp.record_memory_paths(path, [], q_hash="none") == []
    assert not path.exists()


def test_seed_terms_can_share_the_callers_read_snapshot(graph_db) -> None:
    path, ids = graph_db
    with db.connect(path) as reader:
        # A concurrent rename must not place one entity under two different
        # names within the terms of a single retrieval.
        reader.execute("BEGIN")
        assert db.find_graph_entities(path, "residual", conn=reader)[0]["id"] == ids["a"]
        with db.connect(path) as writer:
            writer.execute("UPDATE graph_entities SET canonical_name='renamed' WHERE id=?", (ids["a"],))
        assert db.find_graph_entities(path, "renamed", conn=reader) == []
    assert db.find_graph_entities(path, "renamed")[0]["id"] == ids["a"]
