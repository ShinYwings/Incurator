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
