"""Phase 2 (v0.3.2): SQLite schema v6 tables and accessors.

Covers the new curation-native records defined in
docs/specs/curator_schema/SCHEMA.md §11: source_spans, knowledge_units,
graph_entities, graph_relations, community_reports, memory_paths, prompt_runs,
curation_plans, insight_candidates, artifact_dependencies, and DB-native search
records.
"""

from __future__ import annotations

import tempfile
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from .prompt_support import saved_run
from curator import db


@pytest.fixture()
def db_path() -> Path:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "state.sqlite"
        db.init_db(path)
        # A source row (id=1) so the source_spans foreign key resolves.
        with db.connect(path) as conn:
            conn.execute(
                "INSERT INTO sources (relpath, content_hash, file_type, bytes, added_at) "
                "VALUES (?, ?, ?, ?, datetime('now'))",
                ("04_Resources/paper.md", "hash-1", "md", 10),
            )
        yield path


def test_schema_version_is_15() -> None:
    assert db.SCHEMA_VERSION == 15


def _open_for_schema_test(path: Path, entry: str) -> None:
    if entry == "init_db":
        db.init_db(path)
    else:
        with db.connect(path):
            pass


@pytest.mark.parametrize("entry", ["init_db", "connect"])
@pytest.mark.parametrize("failure", [
    (sqlite3.SQLITE_CREATE_TABLE, "sources"),
    (sqlite3.SQLITE_CREATE_TRIGGER, "sources_set_sync_key"),
    (sqlite3.SQLITE_INSERT, "schema_version"),
])
def test_interrupted_fresh_schema_is_retryable(
    tmp_path: Path, entry: str, failure: tuple[int, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Fail real SQLite statements at early, late and final installation steps.
    # A committed but empty version table would make a normal retry illegal.
    path = tmp_path / "state.sqlite"
    connection = sqlite3.connect(path)
    connection.set_authorizer(
        lambda op, name, *_: sqlite3.SQLITE_DENY if (op, name) == failure else sqlite3.SQLITE_OK
    )
    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", lambda _: connection)
        with pytest.raises(sqlite3.DatabaseError, match="not authorized"):
            _open_for_schema_test(path, entry)
    with closing(sqlite3.connect(path)) as reader:
        assert reader.execute("SELECT name FROM sqlite_master").fetchall() == []
    _open_for_schema_test(path, entry)
    with closing(sqlite3.connect(path)) as reader:
        assert reader.execute("SELECT version FROM schema_version").fetchall() == [(db.SCHEMA_VERSION,)]


@pytest.mark.parametrize("entry", ["init_db", "connect"])
@pytest.mark.parametrize("version", [db.SCHEMA_VERSION, db.SCHEMA_VERSION + 1])
def test_racing_creator_rechecks_version_before_setup(
    tmp_path: Path, entry: str, version: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    from curator.db import schema

    # Finish a different writer's initialization between the initial empty
    # observation and our first write. Recheck on the acquired writer lease.
    path = tmp_path / "race.sqlite"
    with closing(sqlite3.connect(path)) as peer:
        peer.execute("PRAGMA journal_mode=WAL")
        check = schema._check_schema_version

        def race(conn):
            result = check(conn)
            monkeypatch.setattr(schema, "_check_schema_version", check)
            peer.execute("CREATE TABLE schema_version(version INTEGER PRIMARY KEY)")
            peer.execute("INSERT INTO schema_version VALUES (?)", (version,))
            peer.commit()
            return result

        monkeypatch.setattr(schema, "_check_schema_version", race)
        if version == db.SCHEMA_VERSION:
            _open_for_schema_test(path, entry)
            assert peer.execute("SELECT 1 FROM sqlite_master WHERE name='sources_set_sync_key'").fetchone()
        else:
            with pytest.raises(ValueError, match="newer"):
                _open_for_schema_test(path, entry)
            assert peer.execute("SELECT name FROM sqlite_master").fetchall() == [("schema_version",)]
        assert peer.execute("SELECT version FROM schema_version").fetchall() == [(version,)]


def test_healthy_schema_read_does_not_reserve_writer(tmp_path: Path) -> None:
    path = tmp_path / "current.sqlite"
    with db.connect(path) as writer:
        writer.execute("BEGIN IMMEDIATE")
        with db.connect(path) as reader:
            assert not reader.in_transaction
            assert reader.execute("SELECT version FROM schema_version").fetchone()[0] == db.SCHEMA_VERSION


def _stored_schema_state(path: Path) -> tuple:
    # Use raw SQLite: the subject under test must not initialize our observations.
    conn = sqlite3.connect(path)
    try:
        return (
            conn.execute("SELECT type, name, sql FROM sqlite_master ORDER BY name").fetchall(),
            conn.execute("SELECT * FROM schema_version").fetchall(),
            conn.execute("SELECT * FROM retained_history").fetchall(),
            conn.execute("PRAGMA journal_mode").fetchone(),
        )
    finally:
        conn.close()


@pytest.mark.parametrize("entry", ["init_db", "connect"])
@pytest.mark.parametrize("journal_mode", ["delete", "wal"])
def test_future_schema_refused_before_setup(
    tmp_path: Path, entry: str, journal_mode: str
) -> None:
    path = tmp_path / "future.sqlite"
    writer = sqlite3.connect(path)
    try:
        writer.execute(f"PRAGMA journal_mode={journal_mode}")
        writer.executescript(
            "CREATE TABLE schema_version(version INTEGER NOT NULL);"
            "CREATE TABLE retained_history(id INTEGER PRIMARY KEY, value TEXT);"
            "CREATE TRIGGER preserve_history AFTER INSERT ON retained_history "
            "BEGIN UPDATE retained_history SET value = 'retained' WHERE id = NEW.id; END;"
        )
        # Keeping this writer open leaves the future stamp in committed WAL frames
        # in WAL mode. A check of only the main-file header would miss the version.
        writer.execute("INSERT INTO schema_version VALUES (?)", (db.SCHEMA_VERSION + 1,))
        writer.execute("INSERT INTO retained_history VALUES (1, 'original')")
        writer.commit()
        before = _stored_schema_state(path)
        with pytest.raises(ValueError, match=rf"schema.*{db.SCHEMA_VERSION + 1}.*{db.SCHEMA_VERSION}.*[Uu]pgrade"):
            _open_for_schema_test(path, entry)
        assert _stored_schema_state(path) == before
    finally:
        writer.close()


@pytest.mark.parametrize("entry", ["init_db", "connect"])
@pytest.mark.parametrize("versions", [[None], ["unknown"], [14.5], [0], [-1], [14, 15], [14, 14]])
def test_inconsistent_schema_stamp_is_not_repaired(
    tmp_path: Path, entry: str, versions: list
) -> None:
    path = tmp_path / "invalid.sqlite"
    conn = sqlite3.connect(path)
    try:
        conn.executescript(
            "CREATE TABLE schema_version(version);"
            "CREATE TABLE retained_history(value TEXT);"
            "INSERT INTO retained_history VALUES ('keep');"
        )
        conn.executemany("INSERT INTO schema_version VALUES (?)", [(v,) for v in versions])
        conn.commit()
    finally:
        conn.close()
    before = _stored_schema_state(path)
    with pytest.raises(ValueError, match="[Ii]nvalid schema_version"):
        _open_for_schema_test(path, entry)
    assert _stored_schema_state(path) == before


@pytest.mark.parametrize("entry", ["init_db", "connect"])
def test_schema_version_view_is_not_repaired(tmp_path: Path, entry: str) -> None:
    path = tmp_path / "view.sqlite"
    conn = sqlite3.connect(path)
    try:
        conn.executescript(
            "CREATE VIEW schema_version AS SELECT 14 AS version;"
            "CREATE TABLE retained_history(value TEXT);"
        )
    finally:
        conn.close()
    before = _stored_schema_state(path)
    with pytest.raises(ValueError, match="[Ii]nvalid schema_version"):
        _open_for_schema_test(path, entry)
    assert _stored_schema_state(path) == before


@pytest.mark.parametrize("entry", ["init_db", "connect"])
@pytest.mark.parametrize("version", [None, 13, 14])
def test_legacy_schema_requires_explicit_adoption(
    tmp_path: Path, entry: str, version: int | None
) -> None:
    path = tmp_path / "compatible.sqlite"
    conn = sqlite3.connect(path)
    try:
        conn.execute("CREATE TABLE schema_version(version INTEGER NOT NULL)")
        if version is not None:
            conn.execute("INSERT INTO schema_version VALUES (?)", (version,))
        conn.commit()
    finally:
        conn.close()
    before = path.read_bytes()
    with pytest.raises(ValueError, match="[Mm]igration required"):
        _open_for_schema_test(path, entry)
    assert path.read_bytes() == before


@pytest.mark.parametrize("entry", ["init_db", "connect"])
@pytest.mark.parametrize("table", ["retained_history", "sqliteHistory"])
def test_unstamped_application_database_requires_adoption(tmp_path: Path, entry: str, table: str) -> None:
    path = tmp_path / "unstamped.sqlite"
    with sqlite3.connect(path) as conn:
        # SQLite reserves the literal sqlite_ prefix. sqliteHistory is user data.
        conn.execute(f"CREATE TABLE {table}(value TEXT)")
        conn.execute(f"INSERT INTO {table} VALUES ('keep')")
    before = path.read_bytes()
    with pytest.raises(ValueError, match="[Mm]igration required"):
        _open_for_schema_test(path, entry)
    assert path.read_bytes() == before


@pytest.mark.parametrize("entry", ["init_db", "connect"])
@pytest.mark.parametrize("trigger_first", [True, False])
def test_version_table_is_not_shadowed_by_same_named_trigger(
    tmp_path: Path, entry: str, trigger_first: bool
) -> None:
    path = tmp_path / "shared-name.sqlite"
    table = "CREATE TABLE schema_version(version INTEGER PRIMARY KEY);"
    trigger = (
        "CREATE TRIGGER schema_version AFTER INSERT ON retained_history "
        "BEGIN UPDATE retained_history SET value = 'retained'; END;"
    )
    conn = sqlite3.connect(path)
    try:
        conn.execute("CREATE TABLE retained_history(value TEXT)")
        conn.executescript(trigger + table if trigger_first else table + trigger)
        conn.execute("INSERT INTO schema_version VALUES (?)", (db.SCHEMA_VERSION,))
        conn.commit()
    finally:
        conn.close()
    _open_for_schema_test(path, entry)
    conn = sqlite3.connect(path)
    try:
        assert conn.execute("SELECT version FROM schema_version").fetchall() == [(db.SCHEMA_VERSION,)]
        assert conn.execute(
            "SELECT type FROM sqlite_master WHERE name='schema_version' ORDER BY type"
        ).fetchall() == [("table",), ("trigger",)]
    finally:
        conn.close()


def test_connect_stamps_current_schema_version_on_self_healed_db(tmp_path: Path) -> None:
    path = tmp_path / "state.sqlite"
    with db.connect(path) as conn:
        version = conn.execute(
            "SELECT version FROM schema_version LIMIT 1"
        ).fetchone()[0]
    assert version == db.SCHEMA_VERSION


def test_connect_replaces_stale_trigger_bodies(tmp_path: Path) -> None:
    path = tmp_path / "state.sqlite"
    db.init_db(path)
    with sqlite3.connect(path) as conn:
        conn.executescript(
            """
            DROP TRIGGER sources_touch_updated_at;
            CREATE TRIGGER sources_touch_updated_at
            AFTER UPDATE ON sources
            FOR EACH ROW
            BEGIN
                UPDATE sources SET updated_at = OLD.updated_at WHERE id = NEW.id;
            END;
            """
        )

    with db.connect(path) as conn:
        sql = conn.execute(
            "SELECT sql FROM sqlite_master WHERE type='trigger' "
            "AND name='sources_touch_updated_at'"
        ).fetchone()[0]

    assert "julianday(OLD.updated_at)" in sql


def test_source_updated_at_advances_on_status_only_mutation(db_path: Path) -> None:
    with db.connect(db_path) as conn:
        conn.execute(
            "UPDATE sources SET updated_at = '2000-01-01T00:00:00.000Z' WHERE id = 1"
        )
        before = conn.execute(
            "SELECT updated_at FROM sources WHERE id = 1"
        ).fetchone()[0]
        conn.execute(
            "UPDATE sources SET l3_status = 'done' WHERE id = 1"
        )
        after = conn.execute(
            "SELECT updated_at FROM sources WHERE id = 1"
        ).fetchone()[0]
    assert before
    assert after > before


def test_source_updated_at_advances_past_future_revision(db_path: Path) -> None:
    with db.connect(db_path) as conn:
        conn.execute(
            "UPDATE sources SET updated_at = '2999-01-01T00:00:00.000Z' WHERE id = 1"
        )
        before = conn.execute(
            "SELECT updated_at FROM sources WHERE id = 1"
        ).fetchone()[0]
        conn.execute("UPDATE sources SET l3_status = 'done' WHERE id = 1")
        after = conn.execute(
            "SELECT updated_at FROM sources WHERE id = 1"
        ).fetchone()[0]
    assert after > before


def test_compiler_generation_updated_at_advances_past_future_revision(db_path: Path) -> None:
    gen_id = db.create_compiler_generation(
        db_path,
        prompt_contract_version="test",
        source_id=1,
    )
    with db.connect(db_path) as conn:
        conn.execute(
            "UPDATE compiler_generations "
            "SET updated_at = '2999-01-01T00:00:00.000Z' WHERE id = ?",
            (gen_id,),
        )
        before = conn.execute(
            "SELECT updated_at FROM compiler_generations WHERE id = ?",
            (gen_id,),
        ).fetchone()[0]
        conn.execute(
            "UPDATE compiler_generations SET audit_json = ? WHERE id = ?",
            ('{"changed": true}', gen_id),
        )
        after = conn.execute(
            "SELECT updated_at FROM compiler_generations WHERE id = ?",
            (gen_id,),
        ).fetchone()[0]
    assert after > before


def test_spec_declares_matching_schema_version() -> None:
    """Guard: the active SCHEMA spec must declare the same SCHEMA_VERSION as code."""
    spec = (
        Path(__file__).resolve().parents[2]
        / "docs/specs/curator_schema/SCHEMA.md"
    ).read_text(encoding="utf-8")
    assert f"`SCHEMA_VERSION = {db.SCHEMA_VERSION}`" in spec


def test_v031_tables_exist(db_path: Path) -> None:
    expected = {
        "source_spans",
        "knowledge_units",
        "graph_entities",
        "graph_relations",
        "community_reports",
        "memory_paths",
        "prompt_runs",
        "curation_plans",
        "insight_candidates",
        "artifact_dependencies",
        "synthesis_nodes",
        "search_documents",
        "search_chunks",
        "search_embeddings",
        "search_index_meta",
        "query_traces",
    }
    with db.connect(db_path) as conn:
        tables = {
            str(r[0])
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
    assert expected <= tables

    with db.connect(db_path) as conn:
        virtual_tables = {
            str(r[0])
            for r in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name IN "
                "('search_documents_fts', 'search_documents_fts_tri')"
            ).fetchall()
        }
    assert {"search_documents_fts", "search_documents_fts_tri"} <= virtual_tables


def test_source_span_roundtrip(db_path: Path) -> None:
    span_id = db.upsert_source_span(
        db_path,
        source_id=1,
        relpath="04_Resources/paper.md",
        span_type="paragraph",
        content_hash="span-hash-1",
        page_number=1,
        section_title="Introduction",
        toc_id="s1",
        start_char=0,
        end_char=120,
        text_preview="Residual learning ...",
    )
    assert span_id.startswith("SPAN-")
    spans = db.list_source_spans(db_path, source_id=1)
    assert len(spans) == 1
    assert spans[0]["id"] == span_id
    assert spans[0]["section_title"] == "Introduction"

    # Re-upserting the same (source_id, content_hash) is stable, not duplicated.
    again = db.upsert_source_span(
        db_path,
        source_id=1,
        relpath="04_Resources/paper.md",
        span_type="paragraph",
        content_hash="span-hash-1",
        text_preview="Residual learning ...",
    )
    assert again == span_id
    assert len(db.list_source_spans(db_path, source_id=1)) == 1


def test_knowledge_unit_roundtrip(db_path: Path) -> None:
    span_id = db.upsert_source_span(
        db_path,
        source_id=1,
        relpath="04_Resources/paper.md",
        span_type="paragraph",
        content_hash="span-hash-2",
    )
    ku_id = db.upsert_knowledge_unit(
        db_path,
        unit_type="claim",
        canonical_name="Residual learning eases optimization",
        statement="Residual connections make deep nets easier to optimize.",
        source_span_ids=[span_id],
        source_id=1,
        confidence=0.9,
        prompt_run_id=saved_run(db_path),
    )
    assert ku_id.startswith("KNU-")
    units = db.list_knowledge_units_for_source(db_path, source_id=1)
    assert len(units) == 1
    assert units[0]["truth_status"] == "source_supported"
    assert units[0]["source_span_ids"] == [span_id]


def test_graph_entity_dedup_and_relation(db_path: Path) -> None:
    e1 = db.upsert_graph_entity(
        db_path, canonical_name="ResNet", entity_type="method", description="d1"
    )
    e1_again = db.upsert_graph_entity(
        db_path, canonical_name="ResNet", entity_type="method", description="d2"
    )
    assert e1 == e1_again  # dedup by (canonical_name, entity_type)
    e2 = db.upsert_graph_entity(
        db_path, canonical_name="Neural ODE", entity_type="method"
    )
    rel_id = db.upsert_graph_relation(
        db_path,
        source_entity_id=e1,
        target_entity_id=e2,
        relation_type="reinterpreted_as",
        confidence=0.7,
        assertion_source="system_infers",
    )
    assert rel_id.startswith("REL-")
    neighborhood = db.relation_neighborhood(db_path, entity_ids=[e1])
    assert any(r["id"] == rel_id for r in neighborhood)


def test_prompt_run_lifecycle(db_path: Path) -> None:
    trace_id = db.record_prompt_run(
        db_path,
        prompt_id="curator.knowledge_unit_extract",
        prompt_version="v1",
        family="knowledge_units",
        role="extractor",
        model_provider="ollama",
        model_name="qwen",
        input_hash="in-1",
        source_ids=[1],
    )
    assert trace_id.startswith("PTR-")
    run = db.get_prompt_run(db_path, trace_id)
    assert run is not None
    assert run["validator_status"] == "pending"

    db.finish_prompt_run(
        db_path,
        trace_id,
        output_hash="out-1",
        validator_status="ok",
        validator_errors=[],
        latency_ms=42,
    )
    run2 = db.get_prompt_run(db_path, trace_id)
    assert run2["validator_status"] == "ok"
    assert run2["output_hash"] == "out-1"
    assert run2["finished_at"]


def test_curation_plan_roundtrip(db_path: Path) -> None:
    plan_id = db.record_curation_plan(
        db_path,
        workspace_id="resnet-lab",
        workspace_path="/v/01_Workspaces/resnet-lab",
        project="resnet",
        curate_spec_hash="spec-1",
        route="auto",
        source_policy={"include": ["03_Notes/**"], "exclude": []},
        retrieval_policy={"allowed_modes": ["local", "global"]},
        prompt_profile="technical-research",
    )
    assert plan_id.startswith("PLAN-")
    plan = db.get_curation_plan(db_path, workspace_id="resnet-lab")
    assert plan is not None
    assert plan["route"] == "auto"
    assert plan["source_policy"]["include"] == ["03_Notes/**"]


def test_insight_candidate_lifecycle(db_path: Path) -> None:
    ins_id = db.create_insight_candidate(
        db_path,
        workspace_id="resnet-lab",
        classification="derived_insight",
        statement="ResNet residual blocks ~ Euler discretization of an ODE.",
        evidence=[{"span": "SPAN-x"}],
        affected_node_ids=["CON-1"],
        confidence=0.6,
    )
    assert ins_id.startswith("INS-")
    pending = db.list_insight_candidates(db_path, workspace_id="resnet-lab")
    assert len(pending) == 1
    assert pending[0]["status"] == "pending"

    db.update_insight_candidate_status(db_path, ins_id, status="promoted")
    promoted = db.list_insight_candidates(
        db_path, workspace_id="resnet-lab", status="promoted"
    )
    assert len(promoted) == 1


def test_artifact_dependency_invalidation(db_path: Path) -> None:
    db.record_artifact_dependency(
        db_path,
        artifact_id="REP-1",
        artifact_type="community_report",
        depends_on_id="SPAN-1",
        depends_on_type="source_span",
        dependency_hash="h1",
    )
    db.record_artifact_dependency(
        db_path,
        artifact_id="SYN-1",
        artifact_type="synthesis_node",
        depends_on_id="SPAN-1",
        depends_on_type="source_span",
        dependency_hash="h1",
    )
    stale = db.dependents_of(db_path, depends_on_id="SPAN-1")
    stale_ids = {d["artifact_id"] for d in stale}
    assert stale_ids == {"REP-1", "SYN-1"}


def test_claim_next_job_works_on_a_never_initialised_db(tmp_path: Path) -> None:
    """A job claim may be the FIRST thing to ever touch a state DB (v0.61.2).

    `_stamp_schema_version` runs DML, which opens an implicit transaction under
    sqlite3's default isolation level. Leaving it open across `connect`'s yield
    made `claim_next_job`'s `BEGIN IMMEDIATE` raise "cannot start a transaction
    within a transaction". `connect` now commits the schema write before handing
    the connection over.
    """
    path = tmp_path / "state.sqlite"
    assert db.claim_next_job(path) is None


def test_failed_claim_cannot_leave_the_db_unstamped(tmp_path: Path) -> None:
    """The defect's distinguishing property was that it REPEATED.

    The raise skipped `connect`'s commit, so the `schema_version` INSERT rolled
    back and restored exactly the precondition that produced it — every later
    call failed identically. A fix that merely stopped the first raise without
    committing the stamp would leave that loop armed, so assert the row too.
    """
    path = tmp_path / "state.sqlite"
    assert db.claim_next_job(path) is None
    assert db.claim_next_job(path) is None
    with sqlite3.connect(path) as conn:
        rows = conn.execute("SELECT version FROM schema_version").fetchall()
    assert rows == [(db.SCHEMA_VERSION,)]


def test_claim_next_job_refuses_a_stale_schema_version_db(tmp_path: Path) -> None:
    """A job worker cannot silently adopt an older database as a side effect."""
    path = tmp_path / "state.sqlite"
    db.init_db(path)
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE schema_version SET version = ?", (db.SCHEMA_VERSION - 1,))

    with pytest.raises(db.MigrationRequired):
        db.claim_next_job(path)

    with sqlite3.connect(path) as conn:
        rows = conn.execute("SELECT version FROM schema_version").fetchall()
    assert rows == [(db.SCHEMA_VERSION - 1,)]


def test_queued_job_unchanged_until_explicit_adoption(tmp_path: Path) -> None:
    """Refusal preserves queued work for the explicitly adopted runtime."""
    path = tmp_path / "state.sqlite"
    job_id = db.enqueue_job(path, source_id=1, job_type="l2_atoms")
    with sqlite3.connect(path) as conn:
        conn.execute("UPDATE schema_version SET version = ?", (db.SCHEMA_VERSION - 1,))

    with pytest.raises(db.MigrationRequired):
        db.claim_next_job(path)
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT state FROM ingest_jobs WHERE id = ?", (job_id,)).fetchone() == ("queued",)


def test_lifetime_tables_and_required_evidence_column(db_path: Path) -> None:
    with db.connect(db_path) as conn:
        columns = {row[1]: row for row in conn.execute("PRAGMA table_info(prompt_runs)")}
        assert columns["provenance_json"][3] == 1
        assert columns["provenance_json"][4] is None
        expected = {
            "prompt_run_owners": ["owner_id", "trace_id", "db_binding"],
            "prompt_retention_marks": ["trace_id", "evicted_at"],
            "prompt_session_owners": ["session_id", "turn_id", "trace_id"],
            "prompt_session_witnesses": ["session_id", "revision_json", "deleted"],
        }
        for table, names in expected.items():
            assert [row[1] for row in conn.execute(f"PRAGMA table_info({table})")] == names


def test_init_db_closes_its_connection_and_leaves_no_wal_sidecars() -> None:
    """init_db must not leak its connection (v0.6.1 hotfix).

    Python's sqlite3 context manager only commits/rolls back; it does not
    close. A leaked connection keeps the -wal/-shm sidecars alive until GC,
    which is timing-dependent across platforms and made a later truncate +
    reopen fail with "database is locked" on Ubuntu.
    """
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "state.sqlite"
        db.init_db(path)

        sidecars = sorted(p.name for p in path.parent.iterdir() if p.name != path.name)
        assert sidecars == [], f"WAL sidecars persisted after init_db: {sidecars}"

        # Regression for the observed failure mode: truncating the main DB
        # file and reopening must self-heal, not raise "database is locked".
        path.write_bytes(b"")
        stats = db.get_stats(path)
        assert stats["sources_total"] == 0
