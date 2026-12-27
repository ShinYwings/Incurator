"""Explicit, transactional adoption of the schema 14 diagnostic history."""

from __future__ import annotations

import hashlib
import os
import shutil
import sqlite3
import uuid
from contextlib import closing
from pathlib import Path

from .config import WikiPaths
from .db.schema import SCHEMA_SQL, SCHEMA_VERSION
from .prompt_evidence import capture_provenance, validate_evidence
from .session_evidence import SessionGuard, vault_lock
from .prompt_references import referenced_prompt_runs, repair_legacy_feedback

_NEW_TABLES = (
    "prompt_run_owners",
    "prompt_retention_marks",
    "prompt_session_owners",
    "prompt_session_witnesses",
)


def _check_source(conn: sqlite3.Connection, model: sqlite3.Connection) -> None:
    # Never trust just a stamp. Verify the entire previous table layout, while
    # leaving unrelated historical tables (e.g. l2_checkpoints) intact.
    if (
        SCHEMA_VERSION != 15
        or not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schema_version'"
        ).fetchone()
        or [
            tuple(r)
            for r in conn.execute("SELECT version,typeof(version) FROM schema_version")
        ]
        != [(14, "integer")]
    ):
        raise ValueError("This command requires a schema 14 database")

    for (name,) in model.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
    ):
        # Table names come only from the application's in-memory reference schema.
        query = f'PRAGMA table_xinfo("{name}")'
        old = [tuple(r)[1:] for r in conn.execute(query)]
        expected = [
            tuple(r)[1:]
            for r in model.execute(query)
            if name not in _NEW_TABLES
            and not (name == "prompt_runs" and r[1] == "provenance_json")
        ]
        if name == "ingest_jobs":
            # Historical ADD COLUMN installs appended these counters after
            # finished_at. Preserve every descriptor and all other ordinals,
            # especially those of position-sensitive FTS shadow tables.
            counters = (
                "retry_count",
                "input_tokens",
                "output_tokens",
                "estimated_cost_usd",
            )
            appended = [r for r in expected if r[0] not in counters] + [
                r for r in expected if r[0] in counters
            ]
            # A global job uses source_id=0. A legacy source FK would forbid it.
            if (
                not conn.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='ingest_jobs' AND type='table'"
                ).fetchone()
                or conn.execute("PRAGMA foreign_key_list(ingest_jobs)").fetchone()
            ):
                raise ValueError("Unexpected schema 14 layout for ingest_jobs")
            if old == appended:
                continue
        if old != expected:
            raise ValueError(f"Unexpected schema 14 layout for {name}")
    # ALTER TABLE rewrites view and FK targets. DROP TABLE also executes
    # cascading deletes, which a final foreign_key_check cannot detect.
    if conn.execute("""
        SELECT 1 FROM sqlite_master AS s
        WHERE (type IN ('view','trigger') AND instr(lower(sql),'prompt_runs') > 0)
           OR (type='index' AND tbl_name='prompt_runs' AND sql IS NOT NULL
               AND name NOT IN ('idx_prompt_runs_prompt','idx_prompt_runs_query'))
           OR (type='table' AND EXISTS (
               SELECT 1 FROM pragma_foreign_key_list(s.name) fk
               WHERE lower(fk."table")='prompt_runs'))
        LIMIT 1
    """).fetchone():
        raise ValueError("Unexpected dependent object on prompt_runs")
    _verify(conn)


def _verify(conn: sqlite3.Connection) -> None:
    if conn.execute("PRAGMA quick_check").fetchone()[0] != "ok":
        raise ValueError("Database integrity check failed")
    if conn.execute("PRAGMA foreign_key_check").fetchone():
        raise ValueError("Database contains unresolved foreign keys")


def _snapshot(state: Path, internal: Path, backup: Path) -> None:
    # A second reader observes the last committed WAL snapshot while our
    # BEGIN IMMEDIATE reservation excludes any further database writes.
    backup.mkdir(parents=True, exist_ok=False, mode=0o700)
    dest = backup / "state.sqlite"
    with (
        closing(sqlite3.connect(state.as_uri() + "?mode=ro", uri=True)) as reader,
        closing(sqlite3.connect(dest)) as target,
    ):
        reader.backup(target)
        _verify(target)
    os.chmod(dest, 0o600)
    for src in [
        internal / "sessions.json",
        *internal.glob("sessions.sync-conflict-*.json"),
        internal / "session-evidence",
    ]:
        if src.is_symlink():
            raise ValueError("Backup refuses symlinked session state")
        if src.is_dir():
            if any(f.is_symlink() for f in src.rglob("*")):
                raise ValueError("Backup refuses linked receipts")
            shutil.copytree(src, backup / src.name)
        elif src.exists():
            shutil.copy2(src, backup / src.name)


def _adopt(conn: sqlite3.Connection, model: sqlite3.Connection, root: Path) -> dict:
    # Use identical DDL to a fresh installation. executescript on the target
    # would implicitly COMMIT before the last validation and version stamp.
    names = ("prompt_runs", *_NEW_TABLES)
    ddl = list(
        model.execute(
            "SELECT type,sql FROM sqlite_master WHERE tbl_name IN (?,?,?,?,?) "
            "AND sql IS NOT NULL ORDER BY type DESC",
            names,
        )
    )
    conn.execute("ALTER TABLE prompt_runs RENAME TO prompt_runs_v14")
    for kind, sql in ddl:
        if kind == "table":
            conn.execute(sql)
    namespace = "legacy-observation:" + uuid.uuid4().hex
    count = 0
    for row in conn.execute("SELECT * FROM prompt_runs_v14"):
        # Preserve original ordered arrays, duplicates and missing identities.
        # All observations share the capture namespace, never a claimed origin.
        record = dict(row)
        record["provenance_json"] = capture_provenance(
            conn,
            record["source_ids"],
            record["source_span_ids"],
            namespace,
            namespace + ":" + record["trace_id"],
        )
        validate_evidence(record)
        fields = list(record)
        conn.execute(
            "INSERT INTO prompt_runs ("
            + ",".join(fields)
            + ") VALUES ("
            + ",".join("?" for _ in fields)
            + ")",
            tuple(record.values()),
        )
        count += 1
    if conn.execute("SELECT count(*) FROM prompt_runs").fetchone()[0] != count:
        raise ValueError("Incomplete prompt migration")
    conn.execute("DROP TABLE prompt_runs_v14")
    for kind, sql in ddl:
        if kind == "index":
            conn.execute(sql)
    repaired = repair_legacy_feedback(conn)
    guard = SessionGuard(root)
    guard.reconcile(conn)
    # An upgrade that immediately fails the next export is not a valid
    # handoff. Malformed owner arrays and incomplete closure both abort.
    missing = referenced_prompt_runs(conn) - {
        row[0] for row in conn.execute("SELECT trace_id FROM prompt_runs")
    }
    if missing:
        raise ValueError(
            f"Missing prompt evidence for {len(missing)} references: {sorted(missing)[:5]}"
        )
    _verify(conn)
    if (
        conn.execute("UPDATE schema_version SET version=15 WHERE version=14").rowcount
        != 1
    ):
        raise ValueError("Schema changed during adoption")
    return dict(
        prompt_runs=count,
        feedback_links_repaired=repaired,
        sessions=len(guard.sessions),
        unresolved_chat_links=guard.unresolved,
        chat_owners=conn.execute(
            "SELECT count(*) FROM prompt_session_owners"
        ).fetchone()[0],
    )


def _session_inventory(directory: Path) -> dict[Path, bytes]:
    # Cooperating writers hold the lock. A file sync tool can still replace
    # the canonical file or deliver new receipts while adoption is running.
    files = [
        *directory.glob("sessions.json"),
        *directory.glob("sessions.sync-conflict-*.json"),
        *(directory / "session-evidence").glob("*/*/*.json"),
    ]
    return {
        item.relative_to(directory): hashlib.sha256(item.read_bytes()).digest()
        for item in files
    }


def migrate(paths: WikiPaths, backup_dir: Path, *, apply: bool = False) -> dict:
    """Rehearse on a clone by default. Keep the pre-change backup in both modes."""
    root = paths.root.resolve(strict=True)
    state = paths.machine_cache / "state.sqlite"
    backup = backup_dir.expanduser().resolve()
    if backup.is_relative_to(root):
        raise ValueError("Keep private migration backups outside the vault")
    if state.is_symlink() or not state.is_file():
        raise ValueError("Expected an existing local database")
    with (
        vault_lock(root),
        closing(sqlite3.connect(":memory:")) as model,
        closing(sqlite3.connect(state.as_uri() + "?mode=rw", uri=True)) as conn,
    ):
        model.executescript(SCHEMA_SQL)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("BEGIN IMMEDIATE")
        _check_source(conn, model)
        _snapshot(state, paths.internal, backup)
        inventory = _session_inventory(backup)
        if apply:
            summary = _adopt(conn, model, root)
            if _session_inventory(paths.internal) != inventory:
                raise ValueError("Session files changed during schema adoption")
            conn.commit()
        else:
            # The untouched backup remains a usable recovery point. Use a
            # different file for the trial to avoid holding a vault-sized RAM DB.
            conn.rollback()
            trial = backup / "trial.sqlite"
            shutil.copyfile(backup / "state.sqlite", trial)
            try:
                with closing(sqlite3.connect(trial)) as clone:
                    clone.row_factory = sqlite3.Row
                    clone.execute("PRAGMA foreign_keys=ON")
                    clone.execute("BEGIN IMMEDIATE")
                    summary = _adopt(clone, model, root)
                    if _session_inventory(paths.internal) != inventory:
                        raise ValueError(
                            "Session files changed during schema rehearsal"
                        )
                    clone.commit()
            finally:
                trial.unlink(missing_ok=True)
    return dict(applied=apply, backup=str(backup), **summary)
