"""Prompt closure is strict, and local execution state is not fleet authority."""

import json
import sqlite3

import pytest

from curator.prompt_references import PROMPT_RUN_REFERENCES, referenced_prompt_runs


def _connection():
    conn = sqlite3.connect(":memory:")
    for table, column in PROMPT_RUN_REFERENCES:
        conn.execute(f"CREATE TABLE {table} ({column} TEXT)")
    conn.execute("CREATE TABLE query_traces(prompt_trace_ids TEXT)")
    conn.execute("CREATE TABLE prompt_run_owners(trace_id TEXT)")
    conn.execute("CREATE TABLE prompt_session_owners(trace_id TEXT)")
    return conn


def test_every_scalar_owner_and_query_list_is_retained():
    with _connection() as conn:
        for index, (table, column) in enumerate(PROMPT_RUN_REFERENCES):
            conn.execute(f"INSERT INTO {table}({column}) VALUES (?)", (f"PTR-{index}",))
        conn.execute("INSERT INTO query_traces VALUES (?)", (json.dumps(["PTR-query"]),))
        assert referenced_prompt_runs(conn) == {f"PTR-{i}" for i in range(9)} | {"PTR-query"}


def test_export_excludes_local_execution_staging_and_chat_mirrors():
    with _connection() as conn:
        for table in ("graph_batch_results", "prompt_run_owners", "prompt_session_owners"):
            conn.execute(f"INSERT INTO {table} VALUES (?)", (f"PTR-{table}",))
        assert len(referenced_prompt_runs(conn)) == 3
        assert referenced_prompt_runs(conn, include_local=False) == set()


@pytest.mark.parametrize("payload", ["{", "{}", "null", '[1]', '[""]', '[null]'])
def test_malformed_query_references_refuse_destructive_decisions(payload):
    with _connection() as conn:
        conn.execute("INSERT INTO query_traces VALUES (?)", (payload,))
        with pytest.raises(ValueError, match="prompt_trace_ids"):
            referenced_prompt_runs(conn)


def test_missing_reference_table_is_not_treated_as_empty():
    with _connection() as conn:
        conn.execute("DROP TABLE claim_supports")
        with pytest.raises(sqlite3.OperationalError):
            referenced_prompt_runs(conn)


def test_adoption_repairs_only_exact_non_model_feedback_in_caller_transaction(tmp_path):
    from curator import db
    from curator.prompt_references import repair_legacy_feedback
    from .prompt_support import saved_run

    path = tmp_path / "state.db"
    db.init_db(path)
    trace = saved_run(path)
    known = "FBK-cafeba5e0101"
    valid = "FBK-000000000001"
    fixtures = [
        (known, known, "derived_insight"),
        (valid, valid, "derived_insight"),
        (known, known, "contradiction"),
        (known, valid, "derived_insight"),
        ("PTR-cafeba5e0101", "PTR-cafeba5e0101", "derived_insight"),
        ("FBK-cafeba5e01GG", "FBK-cafeba5e01GG", "derived_insight"),
        ("FBK-1", "FBK-1", "derived_insight"),
    ]
    with db.connect(path) as conn:
        # Reproduce legacy rows outside the guarded publication interface.
        conn.execute("UPDATE prompt_runs SET trace_id=? WHERE trace_id=?", (valid, trace))
        conn.executemany(
            "INSERT INTO insight_candidates (id,source_event_id,prompt_run_id,classification,"
            "statement,created_at,updated_at) VALUES (?,?,?,?, 'user note','created','updated')",
            [(str(i), *item) for i, item in enumerate(fixtures)],
        )
        conn.commit()
        with pytest.raises(ValueError, match="transaction"):
            repair_legacy_feedback(conn)
        conn.execute("BEGIN IMMEDIATE")
        assert repair_legacy_feedback(conn) == 1
        assert repair_legacy_feedback(conn) == 0
        repaired = conn.execute("SELECT * FROM insight_candidates WHERE id='0'").fetchone()
        assert repaired["source_event_id"] == known
        assert repaired["prompt_run_id"] is None
        assert repaired["statement"] == "user note"
        assert repaired["updated_at"] == "updated"
        conn.rollback()
        restored = conn.execute("SELECT prompt_run_id FROM insight_candidates WHERE id='0'")
        assert restored.fetchone()[0] == known
