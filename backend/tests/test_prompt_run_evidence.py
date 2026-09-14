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
