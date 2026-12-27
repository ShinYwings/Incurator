"""Prompt creation and completion preserve complete diagnostics atomically."""

import json
from pathlib import Path

import pytest

from curator import db


@pytest.fixture
def state(tmp_path: Path) -> Path:
    path = tmp_path / "state.sqlite"
    db.init_db(path)
    return path


def start(state, **kwargs):
    return db.record_prompt_run(state, prompt_id="test", prompt_version="v1",
                                family="test", input_hash="input", **kwargs)


def test_creation_captures_missing_history_and_exposes_it(state):
    trace = start(state, source_ids=[99, 99], source_span_ids=["gone", "gone"], query_trace_id="QTR-one")
    row = db.get_prompt_run(state, trace)
    observation = row["provenance_json"]["observations"][0]
    assert observation["source_ids"] == [99, 99]
    assert observation["source_span_ids"] == ["gone", "gone"]
    assert observation["source_identities"] == [
        {"position": 0, "unresolved": True}, {"position": 1, "unresolved": True},
    ]
    assert db.list_prompt_runs_for_query(state, "QTR-one")[0]["provenance_json"] == row["provenance_json"]


def test_missing_completion_fails_loudly(state):
    with pytest.raises(ValueError, match="missing|Missing"):
        db.finish_prompt_run(state, "PTR-absent")


def test_completion_idempotence_and_conflict_preserve_original(state):
    trace = start(state)
    db.finish_prompt_run(state, trace, output_hash="result", model_name="actual")
    completed = db.get_prompt_run(state, trace)
    db.finish_prompt_run(state, trace, output_hash="result", model_name="actual")
    assert db.get_prompt_run(state, trace) == completed
    with pytest.raises(ValueError, match="Conflicting"):
        db.finish_prompt_run(state, trace, output_hash="different")
    assert db.get_prompt_run(state, trace) == completed


def test_invalid_completion_does_not_modify_pending(state):
    trace = start(state)
    with pytest.raises(ValueError):
        db.finish_prompt_run(state, trace, validator_status="pending")
    assert db.get_prompt_run(state, trace)["finished_at"] is None


def test_owner_reservation_failure_rolls_back_creation(state):
    class Owner:
        db_path = state.resolve()

        def validate(self):
            pass

        def reserve(self, conn, trace_id):
            assert conn.in_transaction
            row = conn.execute("SELECT * FROM prompt_runs WHERE trace_id=?", (trace_id,)).fetchone()
            assert json.loads(row["provenance_json"])["version"] == 1
            raise RuntimeError("reservation failed")

    with pytest.raises(RuntimeError, match="reservation failed"):
        start(state, owner=Owner())
    with db.connect(state) as conn:
        assert conn.execute("SELECT count(*) FROM prompt_runs").fetchone()[0] == 0


@pytest.mark.parametrize("publish", [
    lambda path, tid: db.upsert_knowledge_unit(path, unit_type="claim", canonical_name="a",
        statement="x", source_span_ids=[], prompt_run_id=tid),
    lambda path, tid: db.upsert_graph_entity(path, canonical_name="a", entity_type="concept",
        prompt_run_id=tid),
    lambda path, tid: db.upsert_community_report(path, community_key="a", dependency_hash="d",
        prompt_run_id=tid),
    lambda path, tid: db.upsert_synthesis_node(path, title="a", statement="x", dependency_hash="d",
        prompt_run_id=tid),
    lambda path, tid: db.record_curation_plan(path, workspace_id="a", curate_spec_hash="c", route="r",
        source_policy={}, retrieval_policy={}, prompt_run_id=tid),
    lambda path, tid: db.create_insight_candidate(path, statement="x", classification="derived_insight",
        prompt_run_id=tid),
    lambda path, tid: db.insert_query_trace(path, route="r", question_hash="h", prompt_trace_ids=[tid]),
    lambda path, tid: db.put_graph_batch_result(path, source_id=1, input_hash="h", trace_id=tid, payload="{}"),
])
def test_local_publication_rejects_missing_diagnostics(state, publish):
    with pytest.raises(ValueError, match="PTR-gone"):
        publish(state, "PTR-gone")


def test_trace_identity_cannot_reuse_a_retention_or_deletion_marker(state, monkeypatch):
    from curator.db import _entities

    with db.connect(state) as conn:
        conn.execute("INSERT INTO prompt_retention_marks VALUES ('PTR-first','2026-01-01T00:00:00Z')")
        conn.execute("INSERT INTO deleted_records(table_name, record_id, deleted_at) "
                     "VALUES ('prompt_runs','PTR-second','2026-01-01T00:00:00Z')")
    ids = iter(["PTR-first", "PTR-second", "PTR-new"])
    monkeypatch.setattr(_entities, "_new_id", lambda prefix: next(ids))
    assert start(state) == "PTR-new"


def test_publication_rejects_pre_encoded_lists_and_non_string_scalars(state):
    # The closure decoder also reads serialized SQL columns, but public
    # writers encode once. Accepting a JSON string here would double-encode.
    with pytest.raises(ValueError, match="prompt_trace_ids"):
        db.insert_query_trace(state, route="r", question_hash="h", prompt_trace_ids="[]")
    with pytest.raises(ValueError, match="string"):
        db.create_insight_candidate(
            state, statement="x", classification="derived_insight", prompt_run_id=0,
        )
    with db.connect(state) as conn:
        assert conn.execute("SELECT count(*) FROM query_traces").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM insight_candidates").fetchone()[0] == 0
