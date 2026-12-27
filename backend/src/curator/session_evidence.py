"""Reconstruct chat ownership from accepted sessions and immutable receipts.

The SQLite mirror is disposable. Every destructive retention decision holds
the desktop's session lock *before* it takes a SQLite writer lease. Receipts
are published before the producer pin goes away, including for hidden MCP
results where no text is returned to the plugin.
"""

from __future__ import annotations

import hashlib
import json
import math
import uuid
import os
import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Any

from . import durable_io
from .prompt_evidence import validate_evidence
from .session_lock import locked_session

_ENV = "INCURATOR_CHAT_DIAGNOSTIC_CONTEXT"
_SCOPE: ContextVar[dict | None] = ContextVar("chat_diagnostics", default=None)
_TOKEN = re.compile(r"[A-Za-z0-9_-]{1,128}")
_LINK = re.compile(r"\bPTR-[0-9a-fA-F]{8}\b")
_IDS = ("sessionId", "turnId", "assistantMessageId", "launchId")


def _id(value: Any) -> str:
    if not isinstance(value, str) or not _TOKEN.fullmatch(value):
        raise ValueError("Invalid chat diagnostic identity")
    return value


def _validated(ctx: Any) -> dict:
    if (
        not isinstance(ctx, dict)
        or type(ctx.get("contractVersion")) is not int
        or ctx["contractVersion"] != 1
        or not isinstance(ctx.get("vaultId"), str)
        or not Path(ctx["vaultId"]).is_absolute()
    ):
        raise ValueError("Invalid chat diagnostic context")
    return {
        **{k: _id(ctx.get(k)) for k in _IDS},
        "vaultId": ctx["vaultId"],
        "contractVersion": 1,
    }


@contextmanager
def diagnostic_context(context: dict | None) -> Iterator[None]:
    """Bind trusted MCP metadata to this task only, including exceptions."""
    token = _SCOPE.set(_validated(context) if context is not None else None)
    try:
        yield
    finally:
        _SCOPE.reset(token)


def chat_context() -> dict | None:
    scope = _SCOPE.get()
    if scope is not None:
        return scope
    raw = os.environ.get(_ENV)
    return _validated(json.loads(raw)) if raw else None


def _json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def revision(session: dict) -> tuple[float, int, str]:
    """Use the desktop's ordering, including pre-revisionId sessions."""
    messages = session.get("messages")
    if not isinstance(messages, list) or not all(isinstance(m, dict) for m in messages):
        raise ValueError("Invalid chat messages")
    # Validate before ranking. A corrupt newer transcript must never displace
    # the accepted revision and release the only owners of its diagnostics.
    for message in messages:
        if "turnId" in message:
            _id(message["turnId"])
        traces = message.get("promptTraceIds", [])
        if not isinstance(traces, list) or not all(
            isinstance(trace, str) and trace for trace in traces
        ):
            raise ValueError("Invalid chat trace links")
    stamp = session.get("updatedAt")
    if stamp is None:
        stamp = session.get("createdAt")
    if stamp is None:
        stamp = 0
    if "revisionId" in session:
        rev = _id(session["revisionId"])
    else:
        projection = [
            [
                *(m.get(k) or "" for k in ("id", "role", "content", "turnId")),
                m.get("promptTraceIds") or [],
            ]
            for m in messages
        ]
        text = _json([session.get("title") or "", projection])
        rev = hashlib.sha256(text.encode()).hexdigest()
    if (
        not isinstance(rev, str)
        or type(stamp) not in (float, int)
        or not math.isfinite(stamp)
    ):
        raise ValueError("Invalid session revision")
    return stamp, len(messages), rev


def _safe(path: Path) -> Path:
    if path.is_symlink():
        raise ValueError("Refusing linked session evidence")
    return path


def accepted_store(internal: Path, *, preserve_invalid: bool = False) -> dict:
    """Union terminal tombstones before choosing the newest complete session."""
    path = internal / "sessions.json"
    sessions: dict[str, dict] = {}
    deleted: dict[str, None] = {}
    canonical: dict = {}
    unknown: list[Any] = []
    for source in (path, *sorted(internal.glob("sessions.sync-conflict-*.json"))):
        data = json.loads(_safe(source).read_text(encoding="utf-8"))
        if not isinstance(data, dict) or not isinstance(data.get("chatSessions"), list):
            raise ValueError("Invalid chat session store")
        if source == path:
            canonical = data
        ids = data.get("deletedSessionIds", [])
        if not isinstance(ids, list):
            raise ValueError("Invalid terminal session list")
        for sid in ids:
            deleted[_id(sid)] = None
        for session in data["chatSessions"]:
            if not isinstance(session, dict):
                if preserve_invalid:
                    unknown.append(session)
                    continue
                raise ValueError("Invalid saved session")
            sid = _id(session.get("id"))
            order = revision(session)
            if sid not in sessions or order > revision(sessions[sid]):
                sessions[sid] = session
    canonical["chatSessions"] = [
        s for k, s in sessions.items() if k not in deleted
    ] + unknown
    canonical["deletedSessionIds"] = list(deleted)
    return canonical


@contextmanager
def vault_lock(root: Path) -> Iterator[None]:
    # Match Node realpath, not a temp directory that differs by launcher.
    digest = hashlib.sha256(str(root.resolve()).encode()).hexdigest()
    directory = Path.home() / ".incurator" / "session-locks"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with locked_session(_safe(directory) / (digest + ".lock")):
        yield


def _vault(state: Path) -> Path | None:
    from .config import get_vault_cache_dir

    marker = state.parent / "vault_root"
    if not marker.exists():
        return None
    root = Path(_safe(marker).read_text(encoding="utf-8").strip())
    if (
        not root.is_absolute()
        or get_vault_cache_dir(root).resolve() != state.parent.resolve()
    ):
        raise ValueError("Vault marker does not match the machine database")
    return root.resolve()


def _matches(message: dict, ctx: dict) -> bool:
    return (
        message.get("role") == "assistant"
        and message.get("id") == ctx["assistantMessageId"]
        and message.get("turnId") == ctx["turnId"]
    )


def _receipt(path: Path, sid: str) -> dict:
    """Validate the complete shape before trusting or reclaiming stored bytes."""
    receipt = json.loads(_safe(path).read_text(encoding="utf-8"))
    if (
        not isinstance(receipt, dict)
        or set(receipt) != {*_IDS, "contractVersion", "promptEvidence"}
        or type(receipt["contractVersion"]) is not int
        or receipt["contractVersion"] != 1
        or receipt["sessionId"] != sid
        or receipt["turnId"] != path.parent.name
        or not isinstance(receipt["promptEvidence"], dict)
        or not receipt["promptEvidence"]
    ):
        raise ValueError("Invalid session receipt")
    for key in _IDS:
        _id(receipt[key])
    for trace, row in receipt["promptEvidence"].items():
        if not isinstance(row, dict) or validate_evidence(row)["trace_id"] != trace:
            raise ValueError("Invalid session receipt evidence")
    return receipt


def _receipts(internal: Path, sid: str, message: dict) -> Iterator[dict]:
    if not message.get("turnId") or message.get("role") != "assistant":
        return
    tid = _id(message["turnId"])
    root = _safe(_safe(_safe(internal / "session-evidence") / sid) / tid)
    for path in sorted(root.glob("*.json")):
        receipt = _receipt(path, sid)
        if receipt.get("assistantMessageId") == message.get("id"):
            yield receipt["promptEvidence"]


def _references(
    conn: sqlite3.Connection, internal: Path, session: dict
) -> Iterator[tuple[str, str]]:
    """A capsule supplies bytes. Only a surviving message can claim them."""
    sid = session["id"]
    capsules = session.get("promptEvidence", {})
    if not isinstance(capsules, dict):
        raise ValueError("Invalid session evidence")
    for index, message in enumerate(session.get("messages", [])):
        tid = message.get("turnId") or message.get("id") or f"legacy-{index}"
        links = message.get("promptTraceIds", [])
        if not isinstance(links, list) or not all(
            isinstance(i, str) and i for i in links
        ):
            raise ValueError("Invalid prompt link")
        ids = set(links)
        if isinstance(message.get("content"), str):
            ids.update(_LINK.findall(message["content"]))
        # Include independent receipts even if a crash preceded the next plugin save.
        records = [
            {key: capsules[key] for key in ids if key in capsules},
            *_receipts(internal, sid, message),
        ]
        for bundle in records:
            for key, record in bundle.items():
                if not isinstance(record, dict) or record.get("trace_id") != key:
                    raise ValueError("Diagnostic receipt key mismatch")
                from .db_sync import merge_prompt_evidence

                merge_prompt_evidence(conn, record)
                ids.add(key)
        for key in sorted(ids):
            yield _id(tid), key


class SessionGuard:
    def __init__(self, root: Path | None):
        self.root = root
        self.sessions: dict[str, dict] = {}
        self.deleted: set[str] = set()
        self.unresolved = 0
        self.unresolved_links: set[tuple[str, str, str]] = set()
        if root is not None:
            internal = _safe(root / ".curator")
            if _safe(internal / "sessions.json").exists():
                store = accepted_store(internal)
                self.sessions = {s["id"]: s for s in store["chatSessions"]}
                self.deleted = set(store["deletedSessionIds"])
            elif any(internal.glob("sessions.sync-conflict-*.json")) or any(
                (internal / "session-evidence").glob("*/*/*.json")
            ):
                raise ValueError(
                    "Missing canonical chat store with surviving peer evidence"
                )

    def reconcile(self, conn: sqlite3.Connection) -> None:
        if not conn.in_transaction:
            raise ValueError("Session reconciliation requires a transaction")
        # Absence, an old revision and a terminal deletion are distinct states.
        # A missing file can never prove that a saved chat was deleted.
        witnesses = {
            sid: (tuple(json.loads(rev)), bool(dead))
            for sid, rev, dead in conn.execute(
                "SELECT session_id,revision_json,deleted FROM prompt_session_witnesses"
            )
        }
        live = {sid for sid, (_, dead) in witnesses.items() if not dead}
        live.update(
            sid
            for (sid,) in conn.execute(
                "SELECT DISTINCT session_id FROM prompt_session_owners"
            )
        )
        if live - self.sessions.keys() - self.deleted:
            raise ValueError("Missing previously witnessed chat session")
        self.deleted.update(sid for sid, (_, dead) in witnesses.items() if dead)
        for sid in self.deleted:
            self.sessions.pop(sid, None)
            if sid not in witnesses or not witnesses[sid][1]:
                conn.execute(
                    "DELETE FROM prompt_session_owners WHERE session_id=?", (sid,)
                )
                conn.execute(
                    "INSERT OR REPLACE INTO prompt_session_witnesses VALUES (?, '[]', 1)",
                    (sid,),
                )
        if self.root is None:
            return
        for sid, session in list(self.sessions.items()):
            order = revision(session)
            if sid in witnesses and order < witnesses[sid][0]:
                # Preserve newer mirror ownership until its session bytes return.
                del self.sessions[sid]
                continue
            refs = set(_references(conn, self.root / ".curator", session))
            if sid not in witnesses or order != witnesses[sid][0]:
                conn.execute(
                    "DELETE FROM prompt_session_owners WHERE session_id=?", (sid,)
                )
                conn.execute(
                    "INSERT OR REPLACE INTO prompt_session_witnesses VALUES (?, ?, 0)",
                    (sid, _json(order)),
                )
            for tid, trace in refs:
                if conn.execute(
                    "SELECT 1 FROM prompt_runs WHERE trace_id=?", (trace,)
                ).fetchone():
                    conn.execute(
                        "INSERT OR IGNORE INTO prompt_session_owners VALUES (?,?,?)",
                        (sid, tid, trace),
                    )
                else:
                    self.unresolved_links.add((sid, tid, trace))
                    self.unresolved = len(self.unresolved_links)


@contextmanager
def session_guard(state: Path) -> Iterator[SessionGuard]:
    root = _vault(state)
    if root is None:
        yield SessionGuard(None)
        return
    with vault_lock(root):
        yield SessionGuard(root)


def publish_receipt(state: Path, owner_id: str) -> None:
    ctx = chat_context()
    if ctx is None:
        return
    from .db import connect

    with session_guard(state) as guard:
        if guard.root is None or Path(ctx["vaultId"]).resolve() != guard.root:
            raise ValueError("Chat diagnostic context belongs to another vault")
        with connect(state) as conn:
            conn.execute("BEGIN IMMEDIATE")
            guard.reconcile(conn)
            sid, tid = ctx["sessionId"], ctx["turnId"]
            session = guard.sessions.get(sid)
            if sid in guard.deleted:
                return
            if session is None or not any(
                _matches(m, ctx) for m in session.get("messages", [])
            ):
                raise ValueError("Saved assistant turn is not current")
            rows = conn.execute(
                "SELECT p.* FROM prompt_runs p JOIN prompt_run_owners o ON o.trace_id=p.trace_id "
                "WHERE o.owner_id=?",
                (owner_id,),
            )
            bundle = {r["trace_id"]: validate_evidence(dict(r)) for r in rows}
            if not bundle:
                return
            # The file must survive rollback of this transaction. A later guard
            # reconstructs the DB mirror solely from accepted turns and bytes.
            directory = _safe(guard.root / ".curator" / "session-evidence")
            target = _safe(_safe(directory / sid) / tid) / (_id(owner_id) + ".json")
            receipt = {k: ctx[k] for k in (*_IDS, "contractVersion")}
            receipt["promptEvidence"] = bundle
            if _safe(target).exists():
                if json.loads(target.read_text(encoding="utf-8")) != receipt:
                    raise ValueError("Cannot replace a different diagnostic receipt")
            else:
                durable_io.atomic_write_text(target, _json(receipt), mode=0o600)
            conn.executemany(
                "INSERT OR IGNORE INTO prompt_session_owners VALUES (?,?,?)",
                [(sid, tid, trace) for trace in bundle],
            )


def collect_deleted_receipts(
    internal: Path, deleted: set[str], *, apply: bool = True
) -> int:
    """Only reclaim a complete, recognized receipt after terminal deletion."""
    reclaimed = 0
    root = _safe(internal / "session-evidence")
    for sid in deleted:
        for item in _safe(root / _id(sid)).glob("*/*.json"):
            try:
                _safe(item.parent)
                if str(uuid.UUID(item.stem)) != item.stem:
                    continue
                _receipt(item, sid)
            except (ValueError, OSError):
                # Unknown or corrupt bytes do not qualify for reclamation.
                continue
            size = item.stat().st_size
            if apply:
                item.unlink()
            reclaimed += size
    return reclaimed


def terminal_receipt_bytes(root: Path, *, apply: bool = False) -> int:
    """A manual deletion is independent of the optional age limit."""
    internal = _safe(root / ".curator")
    if not (internal / "session-evidence").exists():
        return 0
    with vault_lock(root):
        try:
            deleted = set(accepted_store(internal)["deletedSessionIds"])
        except (ValueError, OSError):
            return 0
        return collect_deleted_receipts(internal, deleted, apply=apply)


def current_witnesses(root: Path) -> dict[str, tuple]:
    """Read the committed witness without initializing or migrating a DB."""
    from contextlib import closing
    from .config import get_vault_cache_dir

    state = get_vault_cache_dir(root) / "state.sqlite"
    if not state.exists():
        return {}
    with closing(
        sqlite3.connect(state.resolve().as_uri() + "?mode=ro", uri=True)
    ) as conn:
        return {
            sid: tuple(json.loads(rev))
            for sid, rev in conn.execute(
                "SELECT session_id,revision_json FROM prompt_session_witnesses WHERE deleted=0"
            )
        }
