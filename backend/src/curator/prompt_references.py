"""One strict registry for diagnostic ownership, publication, GC and transport."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from typing import Any

# Column names alone are insufficient: graph staging and claim validation use
# different names for the same trace contract. Staging remains machine-local.
PROMPT_RUN_REFERENCES: tuple[tuple[str, str], ...] = (
    ("knowledge_units", "prompt_run_id"),
    ("graph_entities", "prompt_run_id"),
    ("graph_relations", "prompt_run_id"),
    ("community_reports", "prompt_run_id"),
    ("curation_plans", "prompt_run_id"),
    ("insight_candidates", "prompt_run_id"),
    ("synthesis_nodes", "prompt_run_id"),
    ("graph_batch_results", "trace_id"),
    ("claim_supports", "validator_trace_id"),
)
_COLUMNS = dict(PROMPT_RUN_REFERENCES) | {
    "prompt_run_owners": "trace_id", "prompt_session_owners": "trace_id",
}


def row_reference_ids(table: str, row: Mapping[str, Any]) -> set[str]:
    """Decode one canonical owner's references without forgiving malformed data."""
    if table == "query_traces":
        value = row.get("prompt_trace_ids", "[]")
        try:
            ids = json.loads(value) if isinstance(value, str) else value
        except ValueError as exc:
            raise ValueError("Invalid query_traces.prompt_trace_ids JSON") from exc
        if not isinstance(ids, list) or any(not isinstance(item, str) or not item for item in ids):
            raise ValueError("query_traces.prompt_trace_ids must be an array of nonempty strings")
        return set(ids)
    column = _COLUMNS.get(table)
    if column is None:
        return set()
    value = row.get(column)
    if value is None or value == "":
        return set()
    if not isinstance(value, str):
        raise ValueError(f"Invalid {table}.{column}: expected a prompt trace string")
    return {value}


def referenced_prompt_runs(conn: sqlite3.Connection, *, include_local: bool = True) -> set[str]:
    """Read accepted owners; schema/JSON errors abort destructive decisions."""
    columns = dict(PROMPT_RUN_REFERENCES)
    if include_local:
        columns.update(prompt_run_owners="trace_id", prompt_session_owners="trace_id")
    else:
        columns.pop("graph_batch_results")
    columns["query_traces"] = "prompt_trace_ids"
    referenced: set[str] = set()
    for table, column in columns.items():
        for row in conn.execute(f"SELECT DISTINCT {column} FROM {table}"):
            referenced.update(row_reference_ids(table, {column: row[0]}))
    return referenced
