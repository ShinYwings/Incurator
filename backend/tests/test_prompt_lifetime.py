"""Private process schedules for prompt ownership; no elapsed-time expiry."""

from __future__ import annotations

import multiprocessing
import os
import shutil
import sqlite3
from pathlib import Path

import pytest

from curator.prompt_lifetime import PromptLifetime, PromptLifetimeError, reap_dead_owners


def _database(path: Path) -> None:
    with sqlite3.connect(path) as conn:
        conn.executescript(
            "CREATE TABLE prompt_runs(trace_id TEXT PRIMARY KEY);"
            "CREATE TABLE prompt_run_owners(owner_id TEXT, trace_id TEXT, db_binding TEXT,"
            "PRIMARY KEY(owner_id,trace_id));"
        )


def _reserve(owner: PromptLifetime, path: Path, trace: str = "PTR-test") -> None:
    with sqlite3.connect(path) as conn:
        conn.execute("INSERT INTO prompt_runs VALUES (?)", (trace,))
        owner.reserve(conn, trace)


def _reap(path: Path, tokens: Path):
    with sqlite3.connect(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        return reap_dead_owners(conn, path, token_root=tokens)


def _child_owner(path: str, tokens: str, pipe) -> None:
    with PromptLifetime(Path(path), token_root=Path(tokens)) as owner:
        _reserve(owner, Path(path))
        pipe.send(owner.owner_id)
        pipe.recv()


def _child_reaper(path: str, tokens: str, pipe) -> None:
    pipe.send(_reap(Path(path), Path(tokens)).reaped)


def test_reservation_rolls_back_with_run_and_scope_releases_all(tmp_path: Path) -> None:
    path, tokens = tmp_path / "state.sqlite", tmp_path / "tokens"
    _database(path)
    with PromptLifetime(path, token_root=tokens) as owner:
        with sqlite3.connect(path) as conn:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("INSERT INTO prompt_runs VALUES ('rollback')")
            owner.reserve(conn, "rollback")
            conn.rollback()
        _reserve(owner, path)
        _reserve(owner, path, "PTR-sibling")
        assert _reap(path, tokens).reaped == 0
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT COUNT(*) FROM prompt_run_owners").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM prompt_runs").fetchone()[0] == 2


def test_live_process_is_protected_and_real_death_reaps(tmp_path: Path) -> None:
    path, tokens = tmp_path / "state.sqlite", tmp_path / "tokens"
    _database(path)
    context = multiprocessing.get_context("spawn")
    parent, child = context.Pipe()
    process = context.Process(target=_child_owner, args=(str(path), str(tokens), child))
    process.start()
    try:
        assert parent.poll(15)
        parent.recv()
        assert _reap(path, tokens).reaped == 0
        process.kill()
        process.join(10)
        assert not process.is_alive()
        assert _reap(path, tokens).reaped == 1
        assert _reap(path, tokens).reaped == 0
    finally:
        if process.is_alive():
            process.kill()
            process.join(10)
        parent.close()
        child.close()


def test_cleanup_failure_retains_recoverable_token(tmp_path: Path) -> None:
    path, tokens = tmp_path / "state.sqlite", tmp_path / "tokens"
    _database(path)
    owner = PromptLifetime(path, token_root=tokens)
    _reserve(owner, path)
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TRIGGER deny_cleanup BEFORE DELETE ON prompt_run_owners "
                     "BEGIN SELECT RAISE(ABORT, 'private cleanup failure'); END")
    with pytest.raises(sqlite3.IntegrityError, match="private cleanup failure"):
        owner.close()
    assert owner.token_path.exists()
    with sqlite3.connect(path) as conn:
        conn.execute("DROP TRIGGER deny_cleanup")
    assert _reap(path, tokens).reaped == 1


def test_missing_token_and_relocated_database_fail_closed(tmp_path: Path) -> None:
    path, tokens = tmp_path / "state.sqlite", tmp_path / "tokens"
    _database(path)
    owner = PromptLifetime(path, token_root=tokens)
    _reserve(owner, path)
    copied = tmp_path / "copy.sqlite"
    shutil.copyfile(path, copied)
    result = _reap(copied, tokens)
    assert result.reaped == 0 and result.blocked
    # Removing the pathname never converts a live pin into proof of death.
    owner.token_path.unlink()
    result = _reap(path, tokens)
    assert result.reaped == 0 and result.blocked
    with pytest.raises(PromptLifetimeError):
        owner.validate()
    with pytest.raises(PromptLifetimeError):
        owner.close()


def test_foreign_connection_and_missing_trace_rejected(tmp_path: Path) -> None:
    path, other = tmp_path / "state.sqlite", tmp_path / "other.sqlite"
    _database(path)
    _database(other)
    with PromptLifetime(path, token_root=tmp_path / "tokens") as owner:
        with sqlite3.connect(other) as conn:
            conn.execute("BEGIN IMMEDIATE")
            with pytest.raises(PromptLifetimeError):
                owner.reserve(conn, "missing")
        with sqlite3.connect(path) as conn:
            with pytest.raises(PromptLifetimeError, match="transaction"):
                owner.reserve(conn, "missing")
            conn.execute("BEGIN IMMEDIATE")
            with pytest.raises(PromptLifetimeError, match="missing"):
                owner.reserve(conn, "missing")


def test_replacement_database_preserves_copied_pins(tmp_path: Path) -> None:
    path, tokens = tmp_path / "state.sqlite", tmp_path / "tokens"
    _database(path)
    owner = PromptLifetime(path, token_root=tokens)
    _reserve(owner, path)
    replacement = tmp_path / "replacement.sqlite"
    shutil.copyfile(path, replacement)
    os.replace(replacement, path)
    with pytest.raises(PromptLifetimeError, match="binding changed"):
        owner.close()
    result = _reap(path, tokens)
    assert result.reaped == 0 and result.blocked


def test_reaper_rollback_and_two_competing_processes(tmp_path: Path) -> None:
    path, tokens = tmp_path / "state.sqlite", tmp_path / "tokens"
    _database(path)
    context = multiprocessing.get_context("spawn")
    parent, child = context.Pipe()
    process = context.Process(target=_child_owner, args=(str(path), str(tokens), child))
    process.start()
    try:
        assert parent.poll(15)
        parent.recv()
    finally:
        process.kill()
        process.join(10)
        parent.close()
        child.close()
    with sqlite3.connect(path) as conn:
        conn.execute("BEGIN IMMEDIATE")
        assert reap_dead_owners(conn, path, token_root=tokens).reaped == 1
        conn.rollback()
    pairs = [context.Pipe(), context.Pipe()]
    reapers = [context.Process(target=_child_reaper, args=(str(path), str(tokens), pair[1]))
               for pair in pairs]
    try:
        for reaper in reapers:
            reaper.start()
        counts = []
        for receiver, _ in pairs:
            assert receiver.poll(15)
            counts.append(receiver.recv())
        assert sorted(counts) == [0, 1]
    finally:
        for reaper in reapers:
            reaper.join(10)
            if reaper.is_alive():
                reaper.kill()
                reaper.join(10)
        for receiver, sender in pairs:
            receiver.close()
            sender.close()


@pytest.mark.skipif(not hasattr(os, "fork"), reason="POSIX fork contract")
def test_fork_child_cannot_use_owner_or_unlock_parent(tmp_path: Path) -> None:
    path, tokens = tmp_path / "state.sqlite", tmp_path / "tokens"
    _database(path)
    with PromptLifetime(path, token_root=tokens) as owner:
        _reserve(owner, path)
        pid = os.fork()
        if pid == 0:
            try:
                owner.validate()
            except PromptLifetimeError:
                os._exit(0)
            os._exit(1)
        _, status = os.waitpid(pid, 0)
        assert os.waitstatus_to_exitcode(status) == 0
        assert _reap(path, tokens).reaped == 0


def test_replaced_regular_token_does_not_prove_owner_death(tmp_path: Path):
    path, tokens = tmp_path / "state.sqlite", tmp_path / "tokens"
    _database(path)
    with PromptLifetime(path, token_root=tokens) as owner:
        _reserve(owner, path)
        original = tmp_path / "original-token"
        # Windows may veto moving an open file. A veto protects the owner too.
        try:
            owner.token_path.rename(original)
        except PermissionError:
            assert os.name == "nt"
            return
        try:
            owner.token_path.write_bytes(b"1")
            result = _reap(path, tokens)
            assert result.reaped == 0 and result.blocked
        finally:
            original.replace(owner.token_path)


def test_first_standalone_prompt_uses_canonical_database_setup(tmp_path, monkeypatch):
    from curator import config, source_identity
    from curator.prompt_lifetime import operation_owner, prompt_operation

    path = tmp_path / "new.sqlite"
    monkeypatch.setattr(config, "get_global_config_dir", lambda: tmp_path / "config")
    seen = []
    original = source_identity.ensure_canonical_relpaths

    def canonicalize(db_path):
        seen.append(db_path)
        return original(db_path)

    monkeypatch.setattr(source_identity, "ensure_canonical_relpaths", canonicalize)
    with prompt_operation():
        assert operation_owner(path).db_path == path.resolve()
    with prompt_operation():
        operation_owner(path)
    assert seen == [path]


def test_refused_legacy_database_keeps_original_migration_error(tmp_path):
    from curator import db
    from curator.db.schema import MigrationRequired

    path = tmp_path / "v14.sqlite"
    with sqlite3.connect(path) as conn:
        conn.executescript("CREATE TABLE schema_version(version); INSERT INTO schema_version VALUES (14);")
    original = path.read_bytes()
    with pytest.raises(MigrationRequired, match="14"):
        with PromptLifetime(path, token_root=tmp_path / "tokens") as owner:
            db.record_prompt_run(
                path, prompt_id="fixture", prompt_version="v1", family="test",
                input_hash="test", owner=owner,
            )
    assert not owner.token_path.exists()
    assert path.read_bytes() == original
