"""Local operation pins backed by unique, kernel-held process tokens."""

from __future__ import annotations

import errno
import hashlib
import importlib
import json
import os
import sqlite3
import stat
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from types import TracebackType

from curator import config


class PromptLifetimeError(RuntimeError):
    """Ownership cannot be proven; preserve evidence rather than expire it."""


_descriptors: set[int] = set()


def _after_fork() -> None:
    # flock's open-file description is shared with the parent. Close our copy;
    # explicitly unlocking it would also release the parent's protection.
    for descriptor in tuple(_descriptors):
        os.close(descriptor)
    _descriptors.clear()


if hasattr(os, "register_at_fork"):
    os.register_at_fork(after_in_child=_after_fork)


def _binding(path: Path, descriptor: int) -> str:
    info = path.stat()
    if not stat.S_ISREG(info.st_mode):
        raise PromptLifetimeError("prompt database is not a regular file")
    # Matching the current pathname to the opened descriptor alone would
    # accept a fresh unlocked file replacing a live producer's token.
    token = os.fstat(descriptor)
    return json.dumps(
        [str(path), info.st_dev, info.st_ino, token.st_dev, token.st_ino],
        separators=(",", ":"),
    )


def _token_directory(path: Path, token_root: Path | None) -> Path:
    root = token_root or config.get_global_config_dir().parent / "runtime" / "prompt-owners"
    return root / hashlib.sha256(str(path).encode()).hexdigest()


def _close(descriptor: int) -> None:
    _descriptors.discard(descriptor)
    os.close(descriptor)


def _lock(descriptor: int) -> bool:
    try:
        if os.name == "nt":
            locking = importlib.import_module("msvcrt")
            os.lseek(descriptor, 0, os.SEEK_SET)
            locking.locking(descriptor, locking.LK_NBLCK, 1)
        else:
            locking = importlib.import_module("fcntl")
            locking.flock(descriptor, locking.LOCK_EX | locking.LOCK_NB)
    except OSError as error:
        if error.errno in (errno.EACCES, errno.EAGAIN):
            return False
        raise
    return True


def _token_matches(descriptor: int, path: Path) -> bool:
    named, opened = path.lstat(), os.fstat(descriptor)
    return (
        stat.S_ISREG(named.st_mode)
        and named.st_size >= 1
        and (named.st_dev, named.st_ino) == (opened.st_dev, opened.st_ino)
    )


def _check_connection(conn: sqlite3.Connection, path: Path) -> None:
    main = next((row[2] for row in conn.execute("PRAGMA database_list") if row[1] == "main"), "")
    if not main or Path(main).resolve() != path:
        raise PromptLifetimeError("connection belongs to a different prompt database")


class PromptLifetime:
    """Hold through final caller publication; nested helpers borrow this object.

    Construct only after the database exists. ``reserve`` joins the caller's
    run-creation transaction and never commits it. ``close`` removes only this
    scope's pins, then releases the kernel handle even if database cleanup fails.
    """

    def __init__(self, db_path: Path, *, token_root: Path | None = None) -> None:
        self.db_path = db_path.expanduser().resolve(strict=True)
        self.owner_id = str(uuid.uuid4())
        self._pid = os.getpid()
        self._descriptor: int | None = None
        self._reserved = False
        directory = _token_directory(self.db_path, token_root)
        directory.mkdir(parents=True, exist_ok=True)
        self.token_path = directory / self.owner_id
        descriptor = os.open(self.token_path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600)
        _descriptors.add(descriptor)
        try:
            os.set_inheritable(descriptor, False)
            os.write(descriptor, b"1")
            os.fsync(descriptor)
            if not _lock(descriptor):
                raise PromptLifetimeError("new prompt token unexpectedly locked")
            self.db_binding = _binding(self.db_path, descriptor)
            self._descriptor = descriptor
        except BaseException:
            _close(descriptor)
            raise

    def validate(self, conn: sqlite3.Connection | None = None) -> None:
        if os.getpid() != self._pid:
            raise PromptLifetimeError("fork child cannot use inherited prompt lifetime")
        if self._descriptor is None:
            raise PromptLifetimeError("prompt lifetime is closed")
        try:
            matches = _binding(self.db_path, self._descriptor) == self.db_binding
            matches = matches and _token_matches(self._descriptor, self.token_path)
        except OSError as error:
            raise PromptLifetimeError("prompt ownership binding unavailable") from error
        if not matches:
            raise PromptLifetimeError("prompt database or token binding changed")
        if conn is not None:
            _check_connection(conn, self.db_path)

    def reserve(self, conn: sqlite3.Connection, trace_id: str) -> None:
        self.validate(conn)
        if not conn.in_transaction:
            raise PromptLifetimeError("prompt reservation requires run-creation transaction")
        if conn.execute("SELECT 1 FROM prompt_runs WHERE trace_id=?", (trace_id,)).fetchone() is None:
            raise PromptLifetimeError(f"cannot reserve missing prompt {trace_id}")
        conn.execute(
            "INSERT OR IGNORE INTO prompt_run_owners(owner_id,trace_id,db_binding) VALUES (?,?,?)",
            (self.owner_id, trace_id, self.db_binding),
        )
        self._reserved = True

    def _release_pins(self) -> None:
        # The receipt writer locks the session before opening its database
        # transaction. Keep every pin until the handoff has committed.
        from .session_evidence import publish_receipt

        publish_receipt(self.db_path, self.owner_id)
        # mode=rw never recreates a deleted DB or runs application schema setup.
        conn = sqlite3.connect(self.db_path.as_uri() + "?mode=rw", uri=True)
        try:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                self.validate(conn)
                bindings = conn.execute(
                    "SELECT DISTINCT db_binding FROM prompt_run_owners WHERE owner_id=?",
                    (self.owner_id,),
                ).fetchall()
                if any(row[0] != self.db_binding for row in bindings):
                    raise PromptLifetimeError("registered prompt binding changed")
                conn.execute("DELETE FROM prompt_run_owners WHERE owner_id=?", (self.owner_id,))
        finally:
            conn.close()

    def close(self) -> None:
        if os.getpid() != self._pid:
            raise PromptLifetimeError("fork child cannot close inherited prompt lifetime")
        if self._descriptor is None:
            return
        descriptor = self._descriptor
        try:
            self.validate()
            # A failed first reservation (e.g. an older schema) leaves no
            # cleanup work. Reopening it would mask the original refusal.
            if self._reserved:
                self._release_pins()
        finally:
            self._descriptor = None
            _close(descriptor)
        # Only success reaches this point. Recovery needs the file on failure.
        self.token_path.unlink(missing_ok=True)

    def __enter__(self) -> PromptLifetime:
        self.validate()
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()


@dataclass
class _Operation:
    # Open the kernel token only when there is actual inference. Cached
    # reports and no-op compiles must not perform a SQLite cleanup write.
    owner: PromptLifetime | None = None


_operation: ContextVar[_Operation | None] = ContextVar("prompt_operation", default=None)


@contextmanager
def prompt_operation() -> Iterator[None]:
    """Nested callers borrow the owner through the last publication or unwind."""
    if _operation.get() is not None:
        yield
        return
    operation = _Operation()
    token = _operation.set(operation)
    try:
        yield
    finally:
        _operation.reset(token)
        if operation.owner is not None:
            operation.owner.close()


def operation_owner(db_path: Path) -> PromptLifetime:
    """A run always starts with a pinned, single-database operation."""
    operation = _operation.get()
    if operation is None:
        raise PromptLifetimeError("prompt run requires an operation")
    if operation.owner is None:
        if not db_path.exists():
            from . import db, source_identity

            db.init_db(db_path)
            source_identity.ensure_canonical_relpaths(db_path)
        operation.owner = PromptLifetime(db_path)
    owner = operation.owner
    if owner.db_path != db_path.resolve():
        raise PromptLifetimeError("prompt operation cannot cross databases")
    owner.validate()
    return owner


def require_prompt_runs(conn: sqlite3.Connection, *ids: str | None) -> None:
    """Validate new links in the same SQLite transaction as their publication.

    BEGIN IMMEDIATE prevents a GC writer from slipping between the check and
    INSERT. An existing transaction already holds the writer lock or must
    successfully upgrade its unchanged read snapshot before it can publish.
    """
    if any(trace is not None and not isinstance(trace, str) for trace in ids):
        raise ValueError("Expected a prompt trace string")
    if not any(ids):
        return
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    operation = _operation.get()
    if operation is not None and operation.owner is not None:
        operation.owner.validate(conn)
    for trace in set(ids):
        if trace and conn.execute(
            "SELECT 1 FROM prompt_runs WHERE trace_id=?", (trace,),
        ).fetchone() is None:
            raise ValueError(f"Missing prompt run {trace} at publication")


@dataclass(frozen=True)
class ReapResult:
    reaped: int
    blocked: tuple[tuple[str, str], ...]


def reap_dead_owners(
    conn: sqlite3.Connection, db_path: Path, *, token_root: Path | None = None,
) -> ReapResult:
    """Recover dead owners inside the GC write transaction, without committing.

    A missing/unreadable/replaced token proves nothing. Leave orphan token files
    after deletion because our caller may roll back; future scans recheck rows.
    No new owner can adopt these UUIDs, so releasing a reaper handle before the
    caller commits cannot allow a producer to reuse the ownership proof.
    """
    path = db_path.expanduser().resolve(strict=True)
    _check_connection(conn, path)
    if not conn.in_transaction:
        raise PromptLifetimeError("owner recovery requires a write transaction")
    # Also promote a caller's deferred BEGIN before reading the reservation set.
    conn.execute("DELETE FROM prompt_run_owners WHERE 0")
    directory = _token_directory(path, token_root)
    owners = conn.execute("SELECT DISTINCT owner_id FROM prompt_run_owners").fetchall()
    reaped = 0
    blocked: list[tuple[str, str]] = []
    for (owner_id,) in owners:
        descriptor: int | None = None
        try:
            if not isinstance(owner_id, str) or str(uuid.UUID(owner_id)) != owner_id:
                raise PromptLifetimeError("invalid owner token identity")
            token = directory / owner_id
            # Never create a missing token; a symlink is not an ownership witness.
            if not stat.S_ISREG(token.lstat().st_mode):
                raise PromptLifetimeError("token is not a regular file")
            descriptor = os.open(token, os.O_RDWR | getattr(os, "O_NOFOLLOW", 0))
            _descriptors.add(descriptor)
            os.set_inheritable(descriptor, False)
            if not _token_matches(descriptor, token):
                raise PromptLifetimeError("token pathname changed")
            binding = _binding(path, descriptor)
            rows = conn.execute(
                "SELECT db_binding FROM prompt_run_owners WHERE owner_id=?", (owner_id,),
            ).fetchall()
            if any(row[0] != binding for row in rows):
                raise PromptLifetimeError("registered database binding differs")
            if not _lock(descriptor):
                continue
            if _binding(path, descriptor) != binding or not _token_matches(descriptor, token):
                raise PromptLifetimeError("ownership binding changed during recovery")
            # Recheck under both the kernel lock and SQLite writer transaction.
            current = conn.execute(
                "SELECT db_binding FROM prompt_run_owners WHERE owner_id=?", (owner_id,),
            ).fetchall()
            if any(row[0] != binding for row in current):
                raise PromptLifetimeError("registered database binding changed")
            conn.execute("DELETE FROM prompt_run_owners WHERE owner_id=?", (owner_id,))
            reaped += bool(current)
        except (OSError, ValueError, PromptLifetimeError) as error:
            blocked.append((str(owner_id), str(error)))
        finally:
            if descriptor is not None:
                _close(descriptor)
    return ReapResult(reaped, tuple(blocked))
