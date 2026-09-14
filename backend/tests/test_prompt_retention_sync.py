"""Delayed canonical owners recover complete diagnostics across retention eviction."""

import json
from pathlib import Path

import pytest

from curator import db
from curator.db_sync import export_knowledge, import_knowledge


def database(tmp_path, name):
    path = tmp_path / f"{name}.sqlite"
    db.init_db(path)
    return path


def prompt(path):
    return db.record_prompt_run(path, prompt_id="test", prompt_version="v1", family="test", input_hash="h")


def owner(path, trace, identity="QTR-owner", created="2026-09-15T00:00:00Z"):
    with db.connect(path) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO query_traces(trace_id,question_hash,route,prompt_trace_ids,created_at) "
            "VALUES (?, 'q', 'direct', ?, ?)", (identity, json.dumps([trace]), created),
        )


def evict(path, trace):
    with db.connect(path) as conn:
        conn.execute("DELETE FROM prompt_runs WHERE trace_id=?", (trace,))
        conn.execute("INSERT INTO prompt_retention_marks VALUES (?, '2026-09-15T00:00:00Z')", (trace,))


def transfer(source, dest, tmp_path, name="transfer", **kwargs):
    path = tmp_path / f"{name}.jsonl"
    export_knowledge(source, path, **kwargs)
    return import_knowledge(dest, path)


@pytest.mark.parametrize("owner_first", [False, True])
def test_offline_owner_survives_both_retention_import_orders(tmp_path, owner_first):
    a, b = database(tmp_path, "a"), database(tmp_path, "b")
    trace = prompt(a)
    transfer(a, b, tmp_path)
    owner(b, trace)
    evict(a, trace)
    if owner_first:
        transfer(b, a, tmp_path)
        transfer(a, b, tmp_path)
    else:
        transfer(a, b, tmp_path)
        transfer(b, a, tmp_path)
    for path in (a, b):
        assert db.get_prompt_run(path, trace)
        with db.connect(path) as conn:
            assert conn.execute("SELECT count(*) FROM prompt_retention_marks").fetchone()[0] == 1
            assert conn.execute("SELECT count(*) FROM deleted_records").fetchone()[0] == 0


def test_stale_ownerless_snapshot_cannot_undo_retention(tmp_path):
    a, b = database(tmp_path, "a"), database(tmp_path, "b")
    trace = prompt(a)
    transfer(a, b, tmp_path)
    evict(a, trace)
    transfer(b, a, tmp_path)
    assert db.get_prompt_run(a, trace) is None


def test_partial_incremental_export_includes_only_selected_owner_closure(tmp_path):
    a, b = database(tmp_path, "a"), database(tmp_path, "b")
    trace, unrelated = prompt(a), prompt(a)
    owner(a, trace, created="2099-01-01T00:00:00Z")
    transfer(a, b, tmp_path, tables=["query_traces"], since="2098-01-01T00:00:00Z")
    assert db.get_prompt_run(b, trace)
    assert db.get_prompt_run(b, unrelated) is None


def test_new_dangling_owner_rolls_back_even_if_trace_was_already_dangling(tmp_path):
    a = database(tmp_path, "a")
    owner(a, "PTR-missing", "QTR-old")
    file = tmp_path / "missing.jsonl"
    file.write_text(json.dumps({"type": "header", "schema_version": db.SCHEMA_VERSION, "export_id": "test"})
                    + "\n" + json.dumps({"type": "row", "table": "query_traces", "row": {
                        "trace_id": "QTR-new", "question_hash": "q", "route": "direct",
                        "prompt_trace_ids": '["PTR-missing"]', "created_at": "2026-09-15T00:00:00Z",
                    }}) + "\n")
    with pytest.raises(ValueError, match="PTR-missing"):
        import_knowledge(a, file)
    with db.connect(a) as conn:
        assert conn.execute("SELECT count(*) FROM query_traces").fetchone()[0] == 1


def test_export_missing_closure_preserves_previous_file(tmp_path):
    a = database(tmp_path, "a")
    owner(a, "PTR-missing")
    file = tmp_path / "export.jsonl"
    file.write_text("previous")
    with pytest.raises(ValueError, match="PTR-missing"):
        export_knowledge(a, file)
    assert file.read_text() == "previous"


def test_completed_prompt_wins_pending_and_conflict_rolls_back(tmp_path):
    a, b = database(tmp_path, "a"), database(tmp_path, "b")
    trace = prompt(a)
    transfer(a, b, tmp_path)
    db.finish_prompt_run(a, trace, output_hash="done")
    transfer(a, b, tmp_path)
    assert db.get_prompt_run(b, trace)["output_hash"] == "done"
    with db.connect(b) as conn:
        conn.execute("UPDATE prompt_runs SET output_hash='conflict' WHERE trace_id=?", (trace,))
    with pytest.raises(ValueError, match="Conflicting"):
        transfer(b, a, tmp_path)
    assert db.get_prompt_run(a, trace)["output_hash"] == "done"


def test_retention_dry_run_uses_real_final_owners_without_writing(tmp_path):
    a, b = database(tmp_path, "a"), database(tmp_path, "b")
    trace = prompt(a)
    transfer(a, b, tmp_path)
    owner(b, trace)
    evict(a, trace)
    file = tmp_path / "dry.jsonl"
    export_knowledge(b, file)
    stats = import_knowledge(a, file, dry_run=True)
    assert stats.dry_run
    assert stats.inserted >= 2
    assert db.get_prompt_run(a, trace) is None
    with db.connect(a) as conn:
        assert conn.execute("SELECT count(*) FROM query_traces").fetchone()[0] == 0
