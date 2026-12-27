"""Full materialization must remove stale terms as well as replace rows."""

import sqlite3
from pathlib import Path

import pytest

from curator import db
from curator.retrieval.materializer import _sync_docs


@pytest.mark.parametrize("table", ["search_documents_fts", "search_documents_fts_tri"])
def test_rebuild_clears_stale_postings(tmp_path: Path, table: str) -> None:
    path = tmp_path / "state.sqlite"
    db.init_db(path)
    check = f"INSERT INTO {table}({table}) VALUES('integrity-check')"
    with db.connect(path) as conn:
        # Simulate a divergent posting list while keeping the visible row count
        # and ID correct. Only the fixture writes to an FTS shadow table.
        conn.execute(f"INSERT INTO {table}(doc_id, body) VALUES('same', '오래된기록')")
        conn.execute(f"UPDATE {table}_content SET c1='바뀐기록'")
    with db.connect(path) as conn, pytest.raises(sqlite3.DatabaseError):
        conn.execute(check)

    doc = dict(doc_id="same", record_type="source_span", record_id="record",
               source_id=None, projection_path="", title="", body="현재의기록",
               language="ko", content_hash="h", dependency_hash="d", provenance_json="{}")
    _sync_docs(path, [doc])
    with db.connect(path) as conn:
        conn.execute(check)
        query = f"SELECT count(*) FROM {table} WHERE {table} MATCH ?"
        assert conn.execute(query, ("오래된기록",)).fetchone()[0] == 0
        assert conn.execute(query, ("현재의기록",)).fetchone()[0] == 1
