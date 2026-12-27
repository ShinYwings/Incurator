"""Delayed canonical owners recover complete diagnostics across retention eviction."""

import json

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


def test_delayed_chat_links_restore_only_accepted_evidence(tmp_path):
    from curator.config import WikiPaths

    paths = WikiPaths(tmp_path / "vault")
    paths.internal.mkdir(parents=True)
    local, peer = paths.state_db, database(tmp_path, "peer")
    db.init_db(local)
    trace, deleted, blocked = (prompt(peer) for _ in range(3))
    db.finish_prompt_run(peer, trace, output_hash="complete")
    transfer(peer, local, tmp_path)
    for key in (trace, deleted, blocked):
        evict(local, key)
    with db.connect(local) as conn:
        conn.execute("INSERT INTO deleted_records VALUES ('prompt_runs', ?, '2099-01-01T00:00:00Z')",
                     (blocked,))

    # These chats arrived without capsules. A link becomes a local owner only
    # once the matching evidence survives the ordinary deletion checks.
    store = {"chatSessions": [
        {"id": "chat", "updatedAt": 10, "messages": [
            {"id": "first", "role": "user", "content": f"inspect {trace}"},
            {"id": "second", "role": "assistant", "turnId": "turn", "content": "",
             "promptTraceIds": [trace, blocked, "PTR-unknown"]},
        ]},
        {"id": "gone", "updatedAt": 10, "messages": [
            {"id": "third", "role": "assistant", "content": deleted},
        ]},
    ], "deletedSessionIds": ["gone"]}
    (paths.internal / "sessions.json").write_text(json.dumps(store))
    snapshot = tmp_path / "peer.jsonl"
    export_knowledge(peer, snapshot, tables=["prompt_runs"])
    preview = import_knowledge(local, snapshot, dry_run=True)
    with db.connect(local) as conn:
        assert not conn.execute("SELECT * FROM prompt_session_owners").fetchall()
        assert not conn.execute("SELECT * FROM prompt_runs").fetchall()
    result = import_knowledge(local, snapshot)
    assert preview.inserted == result.inserted == 1
    assert db.get_prompt_run(local, trace)["output_hash"] == "complete"
    assert db.get_prompt_run(local, deleted) is None
    assert db.get_prompt_run(local, blocked) is None
    with db.connect(local) as conn:
        assert set(map(tuple, conn.execute("SELECT * FROM prompt_session_owners"))) == {
            ("chat", "first", trace), ("chat", "turn", trace),
        }
        assert conn.execute("SELECT count(*) FROM prompt_retention_marks").fetchone()[0] == 3
        assert conn.execute("SELECT record_id FROM deleted_records").fetchone()[0] == blocked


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


def test_scalar_owner_and_old_marker_travel_together_on_partial_export(tmp_path):
    a, b, c = [database(tmp_path, name) for name in "abc"]
    trace, unrelated = prompt(a), prompt(a)
    transfer(a, b, tmp_path)
    with db.connect(a) as conn:
        conn.execute(
            "INSERT INTO community_reports (id, community_key, title, summary, "
            "full_content, dependency_hash, prompt_run_id, created_at, updated_at) "
            "VALUES ('REP-1','c1','t','s','prose','d',?,"
            "'2099-01-01T00:00:00Z','2099-01-01T00:00:00Z')", (trace,),
        )
    evict(b, trace)
    transfer(b, a, tmp_path, tables=["prompt_retention_marks"])
    transfer(a, c, tmp_path, tables=["community_reports"], since="2098-01-01T00:00:00Z")
    assert db.get_prompt_run(c, trace)
    assert db.get_prompt_run(c, unrelated) is None
    with db.connect(c) as conn:
        assert conn.execute("SELECT trace_id FROM prompt_retention_marks").fetchone()[0] == trace


def test_ordinary_delete_and_retention_are_distinct_and_never_lose_live_owner(tmp_path):
    a, b = database(tmp_path, "a"), database(tmp_path, "b")
    trace = prompt(a)
    transfer(a, b, tmp_path)
    owner(a, trace)
    evict(b, trace)
    with db.connect(b) as conn:
        conn.execute("INSERT INTO deleted_records VALUES ('prompt_runs', ?, '2099-01-01T00:00:00Z')",
                     (trace,))
    for source, dest in ((b, a), (a, b)):
        with pytest.raises(ValueError, match=trace):
            transfer(source, dest, tmp_path)
    assert db.get_prompt_run(a, trace)
    with db.connect(b) as conn:
        assert conn.execute("SELECT record_id FROM deleted_records").fetchone()[0] == trace
        assert conn.execute("SELECT count(*) FROM query_traces").fetchone()[0] == 0


def test_owner_that_lost_the_merge_cannot_restore_evicted_prompt(tmp_path):
    a, b = database(tmp_path, "a"), database(tmp_path, "b")
    obsolete, current = prompt(a), prompt(a)
    transfer(a, b, tmp_path)
    owner(a, obsolete)
    owner(b, current, created="2099-01-01T00:00:00Z")
    evict(b, obsolete)
    transfer(a, b, tmp_path)
    assert db.get_prompt_run(b, obsolete) is None
    assert db.get_prompt_run(b, current)


def test_unchanged_broken_owner_is_reported_but_new_revision_must_be_complete(tmp_path):
    a, b = database(tmp_path, "a"), database(tmp_path, "b")
    owner(a, "PTR-lost")
    assert transfer(b, a, tmp_path).missing_prompt_references == 1
    file = tmp_path / "broken.jsonl"
    file.write_text(json.dumps({"type": "header", "schema_version": db.SCHEMA_VERSION, "export_id": "test"})
                    + "\n" + json.dumps({"type": "row", "table": "query_traces", "row": {
                        "trace_id": "QTR-owner", "question_hash": "q", "route": "other",
                        "prompt_trace_ids": '["PTR-lost"]', "created_at": "2099-01-01T00:00:00Z",
                    }}) + "\n")
    for dry_run in (True, False):
        with pytest.raises(ValueError, match="PTR-lost"):
            import_knowledge(a, file, dry_run=dry_run)
    with db.connect(a) as conn:
        assert conn.execute("SELECT route FROM query_traces").fetchone()[0] == "direct"


def test_mark_respects_local_pins_but_never_transports_them(tmp_path):
    a, b = database(tmp_path, "a"), database(tmp_path, "b")
    trace = prompt(a)
    transfer(a, b, tmp_path)
    with db.connect(b) as conn:
        conn.execute("INSERT INTO prompt_run_owners VALUES ('live', ?, 'local')", (trace,))
    evict(a, trace)
    transfer(a, b, tmp_path)
    assert db.get_prompt_run(b, trace)
    transfer(b, a, tmp_path)
    assert db.get_prompt_run(a, trace) is None
    with db.connect(a) as conn:
        assert conn.execute("SELECT count(*) FROM prompt_run_owners").fetchone()[0] == 0


def test_partial_export_remaps_by_capture_even_without_source_rows(tmp_path):
    a, b = database(tmp_path, "a"), database(tmp_path, "b")
    for path, source_id in ((a, 9), (b, 3)):
        with db.connect(path) as conn:
            conn.execute(
                "INSERT INTO sources (id, relpath, content_hash, file_type, bytes, added_at, last_ingested)"
                " VALUES (?, 'paper.md', 'h', 'md', 2, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')",
                (source_id,),
            )
    trace = db.record_prompt_run(a, prompt_id="test", prompt_version="v1", family="test",
                                 input_hash="hash", source_ids=[9, 99, 9])
    owner(a, trace)
    stats = transfer(a, b, tmp_path, tables=["query_traces"])
    run = db.get_prompt_run(b, trace)
    assert run["source_ids"] == [3, 3]
    assert stats.provenance_dropped == 1
    assert run["provenance_json"] == db.get_prompt_run(a, trace)["provenance_json"]


@pytest.mark.parametrize("trace,stamp", [("", "2099-01-01T00:00:00Z"), ("PTR-any", "invalid")])
def test_malformed_retention_mark_cannot_trigger_deletion(tmp_path, trace, stamp):
    a = database(tmp_path, "a")
    file = tmp_path / "mark.jsonl"
    file.write_text(json.dumps({"type": "header", "schema_version": db.SCHEMA_VERSION, "export_id": "test"})
                    + "\n" + json.dumps({"type": "row", "table": "prompt_retention_marks", "row": {
                        "trace_id": trace, "evicted_at": stamp,
                    }}) + "\n")
    with pytest.raises(ValueError, match="retention"):
        import_knowledge(a, file)


def test_incoming_mark_aborts_if_witnessed_session_disappeared(tmp_path):
    a, b = database(tmp_path, "a"), database(tmp_path, "b")
    trace = prompt(a)
    transfer(a, b, tmp_path)
    with db.connect(b) as conn:
        conn.execute("INSERT INTO prompt_session_witnesses VALUES ('lost', '[1,1,\"a\"]', 0)")
    evict(a, trace)
    with pytest.raises(ValueError, match="Missing previously witnessed chat"):
        transfer(a, b, tmp_path)
    assert db.get_prompt_run(b, trace)


def test_completion_after_since_is_exported_and_advances_auto_export_clock(tmp_path):
    from curator.db_sync import _local_max_ts

    a, b = database(tmp_path, "a"), database(tmp_path, "b")
    trace = prompt(a)
    transfer(a, b, tmp_path)
    db.finish_prompt_run(a, trace, output_hash="done")
    with db.connect(a) as conn:
        conn.execute("UPDATE prompt_runs SET finished_at = '2099-01-01T00:00:00Z'")
    assert _local_max_ts(a) == "2099-01-01T00:00:00Z"
    transfer(a, b, tmp_path, since="2098-01-01T00:00:00Z")
    assert db.get_prompt_run(b, trace)["output_hash"] == "done"


def test_cli_reports_unchanged_historical_gaps(tmp_path, monkeypatch):
    from types import SimpleNamespace

    from curator.commands import db as commands

    a, b = database(tmp_path, "a"), database(tmp_path, "b")
    owner(a, "PTR-unresolved")
    file = tmp_path / "empty.jsonl"
    export_knowledge(b, file)
    result = {}
    monkeypatch.setattr(commands, "_resolve_root_or_die", lambda: SimpleNamespace(state_db=a))
    monkeypatch.setattr(commands, "_print_json", result.update)
    commands.db_import(file, dry_run=True, skip_reindex=True, json_output=True)
    assert result["missing_prompt_references"] == 1
