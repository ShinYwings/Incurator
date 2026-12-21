"""Source size should not determine the number of connections per span or claim."""

import json
import re
import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest

from curator import config as cfg
from curator import db
from curator.pipeline import compile as compiler
from curator.pipeline import source_spans as ss


@pytest.fixture()
def paths(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> cfg.WikiPaths:
    monkeypatch.setattr(cfg, "get_vault_cache_dir", lambda _: tmp_path / "cache")
    vault = cfg.WikiPaths(tmp_path)
    (tmp_path / "paper.md").write_text("The camera projection maps coordinates.", encoding="utf-8")
    with db.connect(vault.state_db) as conn:
        conn.executemany(
            "INSERT INTO sources (relpath, content_hash, file_type, bytes, added_at) "
            "VALUES (?, 'hash', ?, 1, datetime('now'))",
            [("paper.md", "md"), ("paper.pdf", "pdf")],
        )
    return vault


def test_registration_preserves_first_location_and_document_order(paths: cfg.WikiPaths) -> None:
    path = paths.state_db
    sections = [
        {"id": f"s{i}", "page": i, "title": f"Section {i}", "text": f"Page {i}\n\n$$x=y$$"}
        for i in range(1, 25)
    ]
    spans = ss.spans_from_sections(sections)
    spans[0].loss = {"kind": "image_only"}
    with patch.object(sqlite3, "connect", wraps=sqlite3.connect) as opened:
        ids = ss.store_source_spans(path, 2, "paper.pdf", spans)
        assert opened.call_count == 1
    assert len(set(ids[1::2])) == 1 and len(set(ids[::2])) == len(sections)
    assert ss.store_source_spans(path, 2, "paper.pdf", spans[::-1]) == ids[::-1]
    other, = ss.store_source_spans(path, 1, "paper.md", [spans[1]])
    assert other != ids[1]
    rows = {row["id"]: row for row in db.list_source_spans(path, 2)}
    assert rows[ids[1]]["page_number"] == 1 and rows[ids[1]]["toc_id"] == "s1"
    assert rows[ids[1]]["text_preview"] == "$$x=y$$"
    assert rows[ids[0]]["metadata"] == spans[0].metadata


def test_late_insert_failure_rolls_back_the_source(paths: cfg.WikiPaths) -> None:
    path = paths.state_db
    with db.connect(path) as conn:
        conn.execute(
            "CREATE TRIGGER reject_last BEFORE INSERT ON source_spans "
            "WHEN NEW.text_preview='Last' BEGIN SELECT RAISE(ABORT, 'late failure'); END"
        )
    spans = ss.spans_from_sections([{"text": "First\n\nLast"}])
    with pytest.raises(sqlite3.IntegrityError, match="late failure"):
        ss.store_source_spans(path, 1, "paper.md", spans)
    assert not db.list_source_spans(path, 1)


def test_failed_validation_group_is_resumable_without_holding_the_writer(
    paths: cfg.WikiPaths, monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Replay:
        model = "fake"
        calls = 0

        def chat(self, messages, **kwargs):
            self.calls += 1
            sid = re.findall(r"SPAN-[0-9a-f]{8}", messages[-1].content)[0]
            return json.dumps({"units": [
                {"canonical_name": f"Projection {i}", "unit_type": "claim",
                 "statement": "The camera projection maps coordinates.",
                 "source_span_ids": [sid], "confidence": 0.9}
                for i in range(257)
            ]})

    client = Replay()
    validate = compiler.validate_claim_support
    connections = []

    def interrupt(*args, **kwargs):
        connections.append(kwargs.get("conn"))
        validate(*args, **kwargs)
        if len(connections) == 257:
            raise RuntimeError("interrupted validation")

    with patch.object(compiler, "validate_claim_support", interrupt):
        failed = compiler.compile_source_l2(paths, client, 1)
    assert failed.error and "interrupted validation" in failed.error
    units = db.list_knowledge_units_for_source(paths.state_db, 1)
    assert len(units) == 257 and all(u["generation_id"] is None for u in units)
    assert sum(u["support_status"] == "verified" for u in units) == 256
    assert len(set(connections)) == 2 and None not in connections

    def check_graph_writer(db_path, client, *, units, **kwargs):
        assert len(units) == 257
        with db.connect(db_path) as conn:
            conn.execute("BEGIN IMMEDIATE")
        raise RuntimeError("reached graph with writer available")

    monkeypatch.setattr(compiler.graph_index, "extract_graph_data", check_graph_writer)
    resumed = compiler.compile_source_l2(paths, client, 1)
    assert resumed.error and "reached graph with writer available" in resumed.error
    assert client.calls == 1
    assert db.get_authoritative_generation(paths.state_db, 1) is None
