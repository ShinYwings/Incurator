"""Adopt the prior schema from an exact backup, including WAL and legacy links."""

import json
import sqlite3
from contextlib import closing

import pytest
from typer.testing import CliRunner

from curator import config, db
from curator.cli import app
from curator.prompt_migration import migrate


@pytest.fixture
def legacy(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(
        config, "get_global_config_dir", lambda: tmp_path / "cache/config"
    )
    paths = config.WikiPaths(tmp_path / "vault")
    monkeypatch.setenv("VAULT_ROOT", str(paths.root))
    paths.internal.mkdir(parents=True)
    paths.config_file.write_text("testbed: true\n")
    (paths.internal / "sessions.json").write_text(
        json.dumps(
            {
                "chatSessions": [
                    dict(
                        id="s",
                        messages=[
                            dict(
                                id="a",
                                role="assistant",
                                content="PTR-abcdefab PTR-bbaaeedd",
                            )
                        ],
                    )
                ]
            }
        )
    )
    # Reconstruct the preceding contract, omitting every new schema object.
    with db.connect(paths.state_db) as c:
        for table in (
            "prompt_run_owners",
            "prompt_retention_marks",
            "prompt_session_owners",
            "prompt_session_witnesses",
        ):
            c.execute(f"DROP TABLE {table}")
        c.execute("ALTER TABLE prompt_runs DROP COLUMN provenance_json")
        c.execute("UPDATE schema_version SET version=14")
        c.execute("""INSERT INTO prompt_runs(trace_id,prompt_id,prompt_version,family,input_hash,
                   created_at,source_ids,source_span_ids) VALUES
                   ('PTR-abcdefab','p','1','query','abc','2026-01-01','[7,7]','["missing","missing"]')""")
    return paths


def test_cli_rehearsal_keeps_snapshot_and_original_v14_then_applies(legacy, tmp_path):
    file = legacy.internal / "sessions.json"
    before = file.read_bytes()
    with closing(sqlite3.connect(legacy.state_db)) as writer:
        writer.execute("PRAGMA wal_autocheckpoint=0")
        writer.execute("UPDATE prompt_runs SET input_hash='wal'")
        writer.commit()
        for apply in (False, True):
            out = tmp_path / str(apply)
            result = CliRunner().invoke(
                app,
                ["db", "migrate", "--json", "--backup-dir", str(out)]
                + (["--apply"] if apply else []),
            )
            assert result.exit_code == 0, (result.output, result.exception)
            report = json.loads(result.stdout)
            assert report["applied"] is apply
            assert report["unresolved_chat_links"] == 1
            assert (out / "sessions.json").read_bytes() == before == file.read_bytes()
            with closing(sqlite3.connect(out / "state.sqlite")) as b:
                assert b.execute("SELECT version FROM schema_version").fetchone() == (
                    14,
                )
                assert b.execute("SELECT input_hash FROM prompt_runs").fetchone() == (
                    "wal",
                )
            assert writer.execute("SELECT version FROM schema_version").fetchone() == (
                15 if apply else 14,
            )
    with db.connect(legacy.state_db) as c:
        r = dict(c.execute("SELECT * FROM prompt_runs").fetchone())
        assert r["input_hash"] == "wal"
        capture = json.loads(r["provenance_json"])["observations"][0]
        assert capture["source_ids"] == [7, 7] and capture["source_span_ids"] == [
            "missing",
            "missing",
        ]
        assert capture["source_identities"] == [
            {"position": 0, "unresolved": True},
            {"position": 1, "unresolved": True},
        ]
        assert tuple(c.execute("SELECT * FROM prompt_session_owners").fetchone()) == (
            "s",
            "a",
            "PTR-abcdefab",
        )
    with pytest.raises(ValueError, match="14"):
        migrate(legacy, tmp_path / "again", apply=True)


@pytest.mark.parametrize(
    "problem",
    ["bad prompt", "missing table", "old stamp", "lost sessions", "custom trigger"],
)
def test_any_failure_preserves_schema_and_data(legacy, tmp_path, problem):
    with closing(sqlite3.connect(legacy.state_db)) as c:
        if problem == "bad prompt":
            c.execute("UPDATE prompt_runs SET source_ids='broken'")
        if problem == "missing table":
            c.execute("DROP TABLE claim_supports")
        if problem == "old stamp":
            c.execute("UPDATE schema_version SET version=13")
        if problem == "lost sessions":
            (legacy.internal / "sessions.json").write_text("{")
        if problem == "custom trigger":
            c.execute(
                "CREATE TRIGGER extra AFTER INSERT ON prompt_runs BEGIN SELECT 1; END"
            )
        c.commit()
        before = list(c.execute("SELECT name,sql FROM sqlite_master ORDER BY name"))
        with pytest.raises(ValueError):
            migrate(legacy, tmp_path / "snapshot", apply=True)
        assert (
            list(c.execute("SELECT name,sql FROM sqlite_master ORDER BY name"))
            == before
        )
        assert c.execute("SELECT count(*) FROM prompt_runs").fetchone() == (1,)
        assert c.execute("SELECT version FROM schema_version").fetchone() == (
            13 if problem == "old stamp" else 14,
        )


def test_failure_after_copy_rolls_back_and_backup_is_reusable(
    legacy, tmp_path, monkeypatch
):
    from curator.session_evidence import SessionGuard

    def fail(self, conn):
        assert conn.execute("SELECT provenance_json FROM prompt_runs").fetchone()[0]
        assert conn.execute("SELECT version FROM schema_version").fetchone()[0] == 14
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(SessionGuard, "reconcile", fail)
    with pytest.raises(RuntimeError):
        migrate(legacy, tmp_path / "saved", apply=True)
    for state in [legacy.state_db, tmp_path / "saved/state.sqlite"]:
        with closing(sqlite3.connect(state)) as c:
            assert c.execute("SELECT version FROM schema_version").fetchone() == (14,)
            assert not c.execute(
                "SELECT 1 FROM pragma_table_info('prompt_runs') WHERE name='provenance_json'"
            ).fetchall()


def test_no_overwrite_or_synced_backup(legacy, tmp_path):
    with pytest.raises(ValueError):
        migrate(legacy, legacy.internal / "backup", apply=True)
    with pytest.raises(FileExistsError):
        migrate(legacy, tmp_path, apply=True)


def test_do_not_retarget_views_or_cascade_external_data(legacy, tmp_path):
    with closing(sqlite3.connect(legacy.state_db)) as c:
        c.execute("CREATE VIEW external_view AS SELECT * FROM prompt_runs")
        c.execute(
            "CREATE TABLE notes(id REFERENCES prompt_runs(trace_id) ON DELETE CASCADE)"
        )
        c.execute("INSERT INTO notes VALUES ('PTR-abcdefab')")
        c.commit()
        with pytest.raises(ValueError, match="dependent"):
            migrate(legacy, tmp_path / "backup", apply=True)
        assert c.execute("SELECT id FROM notes").fetchone()[0] == "PTR-abcdefab"
        assert (
            c.execute("SELECT trace_id FROM external_view").fetchone()[0]
            == "PTR-abcdefab"
        )


def test_migration_preserves_feedback_but_detaches_non_prompt_id(legacy, tmp_path):
    with closing(sqlite3.connect(legacy.state_db)) as c:
        c.execute("""INSERT INTO insight_candidates
            (id,source_event_id,prompt_run_id,statement,classification,created_at,updated_at)
            VALUES ('I','FBK-001122aabbcc','FBK-001122aabbcc','s','derived_insight','d','d')""")
        c.commit()
    report = migrate(legacy, tmp_path / "backup", apply=True)
    assert report["feedback_links_repaired"] == 1
    with db.connect(legacy.state_db) as c:
        assert tuple(
            c.execute(
                "SELECT source_event_id,prompt_run_id FROM insight_candidates"
            ).fetchone()
        ) == ("FBK-001122aabbcc", None)


@pytest.mark.parametrize("ids", ["not-json", '["PTR-10000000"]'])
def test_broken_artifact_cannot_become_an_unexportable_upgrade(legacy, tmp_path, ids):
    with closing(sqlite3.connect(legacy.state_db)) as c:
        c.execute(
            "INSERT INTO query_traces(trace_id,question_hash,route,created_at,prompt_trace_ids) VALUES('q','h','r','d',?)",
            (ids,),
        )
        c.commit()
        with pytest.raises(ValueError, match="prompt"):
            migrate(legacy, tmp_path / "backup", apply=True)
        assert c.execute("SELECT version FROM schema_version").fetchone() == (14,)


def test_peer_replaces_store_during_adoption(legacy, tmp_path, monkeypatch):
    from curator import prompt_migration as m

    adopt = m._adopt

    def replace(*args):
        result = adopt(*args)
        (legacy.internal / "sessions.json").write_text('{"chatSessions":[]}')
        return result

    monkeypatch.setattr(m, "_adopt", replace)
    with pytest.raises(ValueError, match="changed"):
        migrate(legacy, tmp_path / "backup", apply=True)
    with closing(sqlite3.connect(legacy.state_db)) as c:
        assert c.execute("SELECT version FROM schema_version").fetchone() == (14,)


def test_no_canonical_session_with_conflicting_peer_file(legacy, tmp_path):
    (legacy.internal / "sessions.json").rename(
        legacy.internal / "sessions.sync-conflict-peer.json"
    )
    with pytest.raises(ValueError, match="canonical"):
        migrate(legacy, tmp_path / "backup", apply=True)


def _append_job_counters(conn, defect=None):
    # Replay the additive path from f8b40be3^ on the pre-counter schema.
    # ALTER preserves the three timestamps in their original positions.
    columns = [
        "retry_count INTEGER NOT NULL DEFAULT 0",
        "input_tokens INTEGER DEFAULT 0",
        "output_tokens INTEGER DEFAULT 0",
        "estimated_cost_usd REAL DEFAULT 0.0",
    ]
    for spec in columns:
        conn.execute(f"ALTER TABLE ingest_jobs DROP COLUMN {spec.split()[0]}")
    if defect == "order":
        columns[1], columns[2] = columns[2], columns[1]
    if defect == "default":
        columns[0] = "retry_count INTEGER NOT NULL DEFAULT 1"
    if defect == "foreign key":
        sql = conn.execute(
            "SELECT sql FROM sqlite_master WHERE name='ingest_jobs'"
        ).fetchone()[0]
        conn.execute("DROP TABLE ingest_jobs")
        conn.execute(
            sql.rsplit(")", 1)[0] + ", FOREIGN KEY(source_id) REFERENCES sources(id))"
        )
        assert conn.execute("PRAGMA foreign_key_list(ingest_jobs)").fetchone()
    for spec in columns:
        conn.execute(f"ALTER TABLE ingest_jobs ADD COLUMN {spec}")


def test_historical_job_counters_preserve_rows_events_and_layout(legacy, tmp_path):
    with closing(sqlite3.connect(legacy.state_db)) as c:
        _append_job_counters(c)
        c.execute("""INSERT INTO ingest_jobs
            (source_id,created_at,started_at,finished_at,retry_count,input_tokens,
             output_tokens,estimated_cost_usd) VALUES (0,'a','b','c',3,7,11,0.125)""")
        c.execute("INSERT INTO job_events VALUES(1,1,1,'done','{}','c')")
        c.commit()
        before = c.execute("PRAGMA table_xinfo(ingest_jobs)").fetchall()
        for apply in (False, True):
            migrate(legacy, tmp_path / str(apply), apply=apply)
            assert c.execute("PRAGMA table_xinfo(ingest_jobs)").fetchall() == before
            assert c.execute("SELECT * FROM ingest_jobs").fetchone()[-7:] == (
                "a",
                "b",
                "c",
                3,
                7,
                11,
                0.125,
            )
            assert c.execute("SELECT * FROM job_events").fetchone() == (
                1,
                1,
                1,
                "done",
                "{}",
                "c",
            )
            assert c.execute("SELECT version FROM schema_version").fetchone()[0] == (
                15 if apply else 14
            )


@pytest.mark.parametrize("defect", ["order", "default", "foreign key"])
def test_jobs_compatibility_rejects_unknown_layouts(legacy, tmp_path, defect):
    with closing(sqlite3.connect(legacy.state_db)) as c:
        _append_job_counters(c, defect)
        c.commit()
        with pytest.raises(ValueError, match="ingest_jobs"):
            migrate(legacy, tmp_path / "snapshot", apply=True)
        assert c.execute("SELECT version FROM schema_version").fetchone() == (14,)
